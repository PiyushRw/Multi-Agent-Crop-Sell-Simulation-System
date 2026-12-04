"""
Simulation Orchestrator - Coordinates the three agents and produces sell recommendations.
"""

from __future__ import annotations

from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
from datetime import date, timedelta
import json
import logging
from math import isfinite
from typing import TYPE_CHECKING

from ..agents.base import BaseAgent, AgentCoordinator
from ..agents.farmer import FarmerAgent
from ..agents.market import MarketAgent
from ..agents.logistics import LogisticsAgent
from ..agents.models import (
    CropType, Country, MarketRegion, SellRecommendation, 
    LogisticsCost, AgentMessage, INDIA_MSP_2026_27, MSP_SEASON, USD_TO_INR
)
from ..data.faostat_loader import FAOSTATLoader
from .planning import RISK_WEIGHTS, optimize_two_sales, simulate_price_risk
from .workflow import WORKFLOW

if TYPE_CHECKING:
    from ..agents.llm_advisor import LLMConfig
    from ..data.road_routes import RoadRoute

logger = logging.getLogger(__name__)
PROCUREMENT_MONTHS = {CropType.WHEAT: (4, 5, 6), CropType.RICE: (10, 11, 12),
                      CropType.MAIZE: (10, 11, 12), CropType.SOYBEANS: (10, 11, 12)}


@dataclass
class SimulationConfig:
    """Configuration for a simulation run."""
    crop: CropType
    country: Country
    production_year: int
    farm_size_ha: float = 1000.0
    target_markets: List[MarketRegion] = None
    risk_tolerance: str = "moderate"
    production_cost_usd: Optional[float] = None
    cash_deadline: Optional[tuple[int, int]] = None
    minimum_cash_usd: float = 0.0
    road_route: Optional[RoadRoute] = None
    procurement_eligible: bool = False

    def __post_init__(self):
        if type(self.production_year) is not int:
            raise ValueError("Harvest year must be an integer.")
        if type(self.farm_size_ha) not in (int, float) or not isfinite(self.farm_size_ha) or self.farm_size_ha <= 0:
            raise ValueError("Area must be greater than zero.")
        if type(self.procurement_eligible) is not bool:
            raise ValueError("Procurement eligibility must be explicitly confirmed or left off.")
        cost = self.production_cost_usd
        if cost is not None and (type(cost) not in (float, int) or not isfinite(cost) or cost < 0):
            raise ValueError("Production cost must be a finite, nonnegative total in USD.")
        if self.road_route is not None and self.road_route.country != self.country.value:
            raise ValueError("The road profile must match the selected country.")
        if self.risk_tolerance not in RISK_WEIGHTS:
            raise ValueError("Risk preference must be low, moderate, or high.")
        if type(self.minimum_cash_usd) not in (int, float) or not isfinite(self.minimum_cash_usd) or self.minimum_cash_usd < 0:
            raise ValueError("Cash target must be a finite nonnegative amount in USD.")
        if self.cash_deadline is not None:
            if (not isinstance(self.cash_deadline, tuple) or len(self.cash_deadline) != 2
                    or any(type(v) is not int for v in self.cash_deadline)
                    or not self.production_year <= self.cash_deadline[0] <= self.production_year + 1
                    or not 1 <= self.cash_deadline[1] <= 12):
                raise ValueError("Cash deadline must specify a month in the harvest year or the following year.")
        elif self.minimum_cash_usd:
            raise ValueError("A positive cash target requires a deadline.")
        if self.target_markets is None:
            self.target_markets = [MarketRegion.DOMESTIC, MarketRegion.EXPORT_ASIA]


class CropSellSimulation:
    """
    Main simulation class that orchestrates the three agents
    and produces a unified sell recommendation.
    Financial decisions use deterministic agents.
    """

    def __init__(self, data_loader: FAOSTATLoader, config: Optional[SimulationConfig] = None,
                 llm_config: Optional["LLMConfig"] = None):
        self.data_loader = data_loader
        self.config = config or SimulationConfig(
            crop=CropType.WHEAT,
            country=Country.INDIA,
            production_year=2026,
        )
        self.llm_config = llm_config
        
        # Keep the legacy argument for callers; LLMs are not decision agents.
        self.farmer = FarmerAgent("farmer_001", data_loader)
        self.market = MarketAgent("market_001", data_loader)
        self.logistics = LogisticsAgent("logistics_001")
        self.logistics.road_route = self.config.road_route
        self.coordinator = AgentCoordinator()
        for agent in (self.farmer, self.market, self.logistics):
            self.coordinator.register(agent)

        # Results
        self.farmer_result: Dict[str, Any] = {}
        self.market_result: Dict[str, Any] = {}
        self.logistics_result: Dict[str, Any] = {}
        self.final_recommendation: Optional[SellRecommendation] = None

    def run(self) -> SellRecommendation:
        """Execute the graph, then attach the actual node trace to the result."""
        result = WORKFLOW.invoke({"trace": []}, context={"simulation": self})
        assert self.final_recommendation is not None
        self.final_recommendation.workflow_trace = result["trace"]
        return self.final_recommendation

    def _agent_context(self):
        return {"crop": self.config.crop.value, "country": self.config.country.value,
                "production_year": self.config.production_year, "farm_size_ha": self.config.farm_size_ha,
                "risk_tolerance": self.config.risk_tolerance,
                "target_markets": [m.value for m in self.config.target_markets]}

    def _run_farmer(self):
        self.farmer_result = self.farmer.act(self._agent_context())

    def _run_market(self):
        self.market_result = self.market.act(self._agent_context())

    def _run_logistics(self):
        context = self._agent_context()
        preferences = self.farmer_result["sell_timing_preferences"]
        context.update(volume_tonnes=self.farmer_result["production_estimate"]["volume"],
                       available_months=preferences["preferred_months"],
                       storage_capacity_months=preferences["storage_capacity_months"])
        self.logistics_result = self.logistics.act(context)

    def _finish_recommendation(self):
        self.final_recommendation = self._synthesize_recommendation()

    def _run_split(self):
        if self.final_recommendation is not None and self.config.cash_deadline is not None:
            self.final_recommendation.split_requested = True
            self.final_recommendation.split_plan = optimize_two_sales(
                [candidate["proposal"] for candidate in self._ranked_candidates],
                self.final_recommendation.available_volume_tonnes, self.config.cash_deadline,
                self.config.minimum_cash_usd, self.logistics._calculate_full_logistics_cost)

    def _rank_candidates(self) -> List[Dict]:
        volume = self.farmer_result["production_estimate"]["volume"]
        cap = self.farmer_result["sell_timing_preferences"]["storage_capacity_months"]
        initial_quotes = self.logistics_result["market_costs"]
        quotes = {(market, 0): initial_quotes.get(market)
                  for market in dict.fromkeys(m.value for m in self.config.target_markets)}
        candidates, rejected = [], []
        for forecast in self.market_result["price_forecast"]:
            month = forecast["month"]
            price = forecast["price_usd_per_tonne"]
            storage = self._calculate_storage_months(month)
            for market in dict.fromkeys(m.value for m in self.config.target_markets):
                proposal = {"sell_month": month, "year": forecast["year"], "market": market,
                            "price_usd_per_tonne": price, "volume_tonnes": volume,
                            "storage_months": storage}
                reason = None
                if storage > cap:
                    reason = "Storage duration exceeds capacity"
                elif not isfinite(price) or price <= 0:
                    reason = "No usable forecast price"
                else:
                    key = (market, storage)
                    if key not in quotes:
                        quotes[key] = (self.logistics._calculate_full_logistics_cost(market, volume, storage)
                                       if quotes[(market, 0)] else None)
                    cost = quotes[key]
                    if cost is None:
                        reason = "No modeled route available"
                if reason:
                    rejected.append({**proposal, "status": "infeasible", "reason": reason})
                else:
                    risk = simulate_price_risk(price, cost["total_cost_usd_per_tonne"],
                                               forecast.get("lower_bound", float('nan')),
                                               forecast.get("upper_bound", float('nan')),
                                               self.config.risk_tolerance)
                    candidates.append({"proposal": proposal, "cost": cost, "risk": risk,
                                       "net": price - cost["total_cost_usd_per_tonne"]})
                    if rate := self._procurement_rate(proposal, cost):
                        msp_usd = rate * 10 / USD_TO_INR
                        msp_proposal = {**proposal, "price_usd_per_tonne": msp_usd, "procurement": True}
                        # Keep illustrative forecast spread; a policy rate does not eliminate execution risk.
                        msp_risk = simulate_price_risk(msp_usd, cost["total_cost_usd_per_tonne"],
                                                       forecast.get("lower_bound", float('nan')),
                                                       forecast.get("upper_bound", float('nan')),
                                                       self.config.risk_tolerance)
                        candidates.append({"proposal": msp_proposal, "cost": cost, "risk": msp_risk,
                                           "net": msp_usd - cost["total_cost_usd_per_tonne"]})
        self._rejected_candidates = rejected
        return sorted(candidates, key=lambda c: (-c["risk"]["utility_usd_per_tonne"], c["proposal"]["storage_months"],
                       c["proposal"]["year"], c["proposal"]["sell_month"], c["proposal"]["market"]))

    def _procurement_rate(self, proposal, cost):
        if (not self.config.procurement_eligible or self.config.country != Country.INDIA
                or proposal["market"] != MarketRegion.DOMESTIC.value
                or self.config.production_year != int(MSP_SEASON.split('-')[0])):
            return 0.0
        months = PROCUREMENT_MONTHS.get(self.config.crop, ())
        dispatch = date(proposal["year"], proposal["sell_month"], 1)
        delivery = dispatch + timedelta(days=cost["transit_time_days"])
        if delivery.year != self.config.production_year or delivery.month not in months:
            return 0.0
        return INDIA_MSP_2026_27.get(self.config.crop, 0.0)

    def _run_negotiation(self):
        """Audit up to three ranked proposals without changing their inputs."""
        self._ranked_candidates = self._rank_candidates()
        if not self._ranked_candidates:
            raise ValueError("No feasible sell plan for the configured markets and storage limits.")
        self._negotiation_history = []
        for index, candidate in enumerate(self._ranked_candidates[:3]):
            proposal = candidate["proposal"]
            raw_votes = {
                "farmer": self.farmer._evaluate_sell_proposal(proposal),
                "market": self.market._evaluate_market_proposal(proposal),
                "logistics": self.logistics._evaluate_logistics_proposal(proposal, candidate["cost"]),
            }
            evaluations = {name: {**vote, "accept": vote["score"] > threshold}
                           for (name, vote), threshold in zip(raw_votes.items(), (0.6, 0.6, 0.5))}
            unanimous = all(vote["accept"] for vote in evaluations.values())
            self._negotiation_history.append({"round": index + 1, "proposal": proposal.copy(),
                                             "evaluations": evaluations, "selected": index == 0,
                                             "status": "unanimous" if unanimous else "not_unanimous"})
            if index == 0 and unanimous:
                break
        selected = self._negotiation_history[0]
        self._final_proposal = selected["proposal"]
        self._evaluations = selected["evaluations"]
        self._consensus_reached = selected["status"] == "unanimous"

    def _synthesize_recommendation(self) -> SellRecommendation:
        """Synthesize final sell recommendation from all agent outputs."""
        final_proposal = getattr(self, '_final_proposal', {})
        evaluations = getattr(self, '_evaluations', {})
        
        # Get key data
        prod_est = self.farmer_result["production_estimate"]
        farmer_prefs = self.farmer_result["sell_timing_preferences"]
        sell_month = final_proposal["sell_month"]
        market = final_proposal["market"]
        price_usd = final_proposal["price_usd_per_tonne"]
        volume = final_proposal["volume_tonnes"]
        storage_months = final_proposal["storage_months"]
        logistics_cost_data = self._ranked_candidates[0]["cost"]
        logistics_cost = LogisticsCost(
            origin_country=self.config.country,
            destination_region=MarketRegion(market),
            transport_mode=logistics_cost_data["mode"],
            distance_km=logistics_cost_data["distance_km"],
            transport_cost_usd_per_tonne=logistics_cost_data["transport_cost_usd_per_tonne"],
            storage_cost_usd_per_tonne_per_month=logistics_cost_data["storage_cost_usd_per_tonne"] / max(1, storage_months),
            handling_cost_usd_per_tonne=logistics_cost_data["handling_cost_usd_per_tonne"],
            insurance_cost_usd_per_tonne=logistics_cost_data["insurance_cost_usd_per_tonne"],
            transit_time_days=logistics_cost_data["transit_time_days"],
            total_cost_usd_per_tonne=logistics_cost_data["total_cost_usd_per_tonne"],
        )

        # Calculate financials (USD)
        net_price_usd = price_usd - logistics_cost.total_cost_usd_per_tonne
        total_revenue_usd = price_usd * volume
        total_cost_usd = logistics_cost.total_cost_usd_per_tonne * volume
        net_profit_usd = net_price_usd * volume
        
        # INR conversion (approximate, Nov 2026)
        from ..agents.models import USD_TO_INR
        usd_to_inr = USD_TO_INR if self.config.country == Country.INDIA else 1.0
        price_inr = price_usd * usd_to_inr
        logistics_cost_inr = logistics_cost.total_cost_usd_per_tonne * usd_to_inr
        net_price_inr = net_price_usd * usd_to_inr
        total_revenue_inr = total_revenue_usd * usd_to_inr
        total_cost_inr = total_cost_usd * usd_to_inr
        net_profit_inr = net_profit_usd * usd_to_inr
        production_cost = self.config.production_cost_usd
        after_production = None if production_cost is None else net_profit_usd - production_cost
        
        # Logistics breakdown in INR
        logistics_breakdown = {
            "transport_inr": logistics_cost_data.get("transport_cost_usd_per_tonne", 0) * usd_to_inr if logistics_cost_data else 0,
            "storage_inr": logistics_cost_data.get("storage_cost_usd_per_tonne", 0) * usd_to_inr if logistics_cost_data else 0,
            "handling_inr": logistics_cost_data.get("handling_cost_usd_per_tonne", 0) * usd_to_inr if logistics_cost_data else 0,
            "insurance_inr": logistics_cost_data.get("insurance_cost_usd_per_tonne", 0) * usd_to_inr if logistics_cost_data else 0,
        }
        
        # Confidence score
        farmer_conf = prod_est["confidence"]
        market_conf = evaluations.get("market", {}).get("score", 0.7)
        logistics_conf = evaluations.get("logistics", {}).get("score", 0.7)
        confidence = (farmer_conf + market_conf + logistics_conf) / 3.0
        
        # Risk factors
        risk_factors = []
        risk_factors.extend(self.farmer_result["risk_assessment"].get("factors", []))
        if self.market_result["market_analysis"].get("volatility", 0) > 0.2:
            risk_factors.append("High price volatility")
        if logistics_cost.total_cost_usd_per_tonne > 100:
            risk_factors.append("High logistics costs")
        if storage_months > farmer_prefs["storage_capacity_months"]:
            risk_factors.append("Storage duration exceeds capacity")
        
        alternatives = []
        for candidate in self._ranked_candidates[1:3]:
            plan = candidate["proposal"]
            price, net = plan["price_usd_per_tonne"], candidate["net"]
            cost = candidate["cost"]["total_cost_usd_per_tonne"]
            alternatives.append({"month": plan["sell_month"], "year": plan["year"],
                                 "market": plan["market"], "storage_months": plan["storage_months"],
                                 "price_usd": price, "price_inr": price * usd_to_inr,
                                 "net_price_usd": net, "net_price_inr": net * usd_to_inr,
                                 "logistics_cost_usd": cost, "logistics_cost_inr": cost * usd_to_inr,
                                 "procurement": plan.get("procurement", False),
                                 "reason": "Next-highest risk-adjusted score"})

        # Negotiation rounds for UI
        negotiation_rounds = []
        if hasattr(self, '_negotiation_history'):
            for round_data in self._negotiation_history:
                negotiation_rounds.append(round_data)
        
        msp_price = INDIA_MSP_2026_27[self.config.crop] if final_proposal.get("procurement") else 0.0
        msp_months = list(PROCUREMENT_MONTHS[self.config.crop]) if msp_price else []
        
        # Price forecast and optimal windows for UI
        price_forecast = self.market_result.get("price_forecast", [])
        optimal_windows = self.market_result.get("optimal_sell_windows", [])
        
        # Build recommendation with all fields
        recommendation = SellRecommendation(
            crop=self.config.crop,
            country=self.config.country,
            production_year=self.config.production_year,
            available_volume_tonnes=volume,
            recommended_sell_month=sell_month,
            recommended_sell_year=final_proposal["year"],
            recommended_market=MarketRegion(market),
            expected_price_usd_per_tonne=price_usd,
            expected_price_inr_per_tonne=price_inr,
            logistics_cost=logistics_cost,
            logistics_cost_per_tonne=logistics_cost.total_cost_usd_per_tonne,
            logistics_cost_inr_per_tonne=logistics_cost_inr,
            logistics_breakdown=logistics_breakdown,
            net_price_usd_per_tonne=net_price_usd,
            net_price_inr_per_tonne=net_price_inr,
            total_revenue_usd=total_revenue_usd,
            total_revenue_inr=total_revenue_inr,
            total_cost_usd=total_cost_usd,
            total_cost_inr=total_cost_inr,
            net_profit_usd=net_profit_usd,
            production_cost_usd=production_cost,
            net_after_production_usd=after_production,
            net_after_production_inr=(after_production * usd_to_inr
                                      if self.config.country == Country.INDIA and after_production is not None else None),
            net_profit_inr=net_profit_inr,
            msp_price_inr_per_quintal=msp_price,
            msp_procurement_months=msp_months,
            estimated_production_tonnes=prod_est["volume"],
            yield_kg_per_ha=prod_est.get("yield", 0),
            harvest_peak_month=self.farmer_result["harvest_calendar"]["harvest_peak"][0] if self.farmer_result.get("harvest_calendar", {}).get("harvest_peak") else 1,
            storage_capacity_months=farmer_prefs.get("storage_capacity_months", 0),
            risk_level=self.farmer_result["risk_assessment"].get("level", "moderate"),
            transport_mode=logistics_cost_data.get("mode", "rail") if logistics_cost_data else "rail",
            transit_days=logistics_cost_data.get("transit_time_days", 0) if logistics_cost_data else 0,
            distance_km=logistics_cost_data.get("distance_km", 0) if logistics_cost_data else 0,
            storage_months=storage_months,
            farmer_reasoning=self.farmer_result.get("reasoning", ""),
            market_reasoning=self.market_result.get("reasoning", ""),
            logistics_reasoning=self.logistics_result.get("reasoning", ""),
            consensus_reasoning=self._generate_consensus_reasoning(evaluations),
            reasoning_trace={
                "farmer": self.farmer_result.get("reasoning", ""),
                "market": self.market_result.get("reasoning", ""),
                "logistics": self.logistics_result.get("reasoning", ""),
            },
            negotiation_rounds=negotiation_rounds,
            confidence_score=confidence,
            risk_factors=risk_factors,
            alternatives=alternatives,
            price_forecast=price_forecast,
            optimal_windows=optimal_windows,
            consensus_reached=self._consensus_reached,
            selected_plan_status="consensus" if self._consensus_reached else "feasible_fallback",
            rejected_candidates=self._rejected_candidates,
            price_risk=self._ranked_candidates[0]["risk"],
            route_basis=self._route_basis(market),
            price_basis=(f"Conditional India MSP procurement ({MSP_SEASON}); acceptance and payment are not guaranteed."
                         if msp_price else
                         f"Shared origin-country forecast across destinations ({self.market_result['price_source']}); not destination quotes."),
        )
        
        return recommendation

    def _route_basis(self, market):
        route = self.config.road_route
        if route is not None and market == MarketRegion.DOMESTIC.value:
            return f"{route.source} ({route.label}); truck cost modeled, not a vehicle-restriction check."
        return "Modeled distance matrix; not a carrier quote."

    def _calculate_storage_months(self, sell_month: int) -> int:
        from ..agents.models import get_harvest_calendar
        return get_harvest_calendar(self.config.crop, self.config.country).storage_months(sell_month)

    def _generate_consensus_reasoning(self, evaluations: Dict) -> str:
        """Generate consensus reasoning from all evaluations."""
        parts = []
        for agent_name, eval_data in evaluations.items():
            if isinstance(eval_data, dict) and "reasoning" in eval_data:
                parts.append(f"{agent_name.title()}: {eval_data['reasoning']}")
        return " | ".join(parts)

    def to_dict(self) -> Dict[str, Any]:
        """Convert simulation results to dictionary for serialization."""
        return {
            "config": {
                "crop": self.config.crop.value,
                "country": self.config.country.value,
                "production_year": self.config.production_year,
                "farm_size_ha": self.config.farm_size_ha,
                "production_cost_usd": self.config.production_cost_usd,
                "cash_deadline": self.config.cash_deadline,
                "minimum_cash_usd": self.config.minimum_cash_usd,
                "risk_tolerance": self.config.risk_tolerance,
                "target_markets": [m.value for m in self.config.target_markets]
            },
            "farmer_analysis": self.farmer_result,
            "market_analysis": self.market_result,
            "logistics_analysis": self.logistics_result,
            "recommendation": asdict(self.final_recommendation) if self.final_recommendation else None,
            "message_log": [
                {
                    "sender": m.sender,
                    "recipient": m.recipient,
                    "type": m.message_type,
                    "payload": m.payload,
                    "timestamp": m.timestamp.isoformat()
                }
                for m in self.coordinator.get_message_log()
            ]
        }

    def save_results(self, filepath: str):
        """Save simulation results to JSON file."""
        with open(filepath, 'w') as f:
            json.dump(self.to_dict(), f, indent=2, default=str)
        logger.info(f"Results saved to {filepath}")


def run_simulation(crop: str, country: str, year: int = 2026, 
                   farm_size: float = 1000.0, 
                   data_dir: str = "data",
                   llm_config: Optional["LLMConfig"] = None, *,
                   risk_tolerance: str = "moderate",
                   production_cost_usd: Optional[float] = None,
                   cash_deadline: Optional[tuple[int, int]] = None,
                   minimum_cash_usd: float = 0.0,
                   road_route: Optional[RoadRoute] = None,
                   procurement_eligible: bool = False) -> SellRecommendation:
    """Convenience function to run a simulation.
    
    Args:
        crop: Crop type (e.g., 'wheat', 'rice_paddy', 'maize')
        country: Country (e.g., 'india', 'usa', 'brazil')
        year: Production year
        farm_size: Farm size in hectares
        data_dir: Directory containing FAOSTAT ZIP files
        llm_config: Legacy argument (not used in decisions)
        risk_tolerance: Risk sensitivity (low is most conservative)
        production_cost_usd: Optional total growing expenses for the entire farm, in USD
        cash_deadline: Optional (year, month) to compare a two-tranche sale
        minimum_cash_usd: Modeled cash required by the deadline, in USD
        road_route: Optional saved domestic road profile; applies to trucks only
        procurement_eligible: User confirmed eligibility for the matching India procurement program
    """
    config = SimulationConfig(
        crop=CropType(crop),
        country=Country(country),
        production_year=year,
        farm_size_ha=farm_size,
        risk_tolerance=risk_tolerance,
        production_cost_usd=production_cost_usd,
        cash_deadline=cash_deadline,
        minimum_cash_usd=minimum_cash_usd,
        road_route=road_route,
        procurement_eligible=procurement_eligible,
    )
    sim = CropSellSimulation(FAOSTATLoader(data_dir), config, llm_config)
    return sim.run()