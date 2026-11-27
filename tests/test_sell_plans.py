import unittest
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from src.agents.logistics import LogisticsAgent
from src.agents.models import Country, CropType, MarketRegion
from src.simulation.orchestrator import CropSellSimulation, SimulationConfig


class Data:
    def get_production_data(self, **kwargs):
        return pd.DataFrame([{'Element Code': 5412, 'Year': 2024, 'Value': 4000, 'Unit': 'kg/ha'}])

    def get_price_data(self, **kwargs):
        return pd.DataFrame([{'Year': 2024, 'Value': 200}])


def simulation(markets=(MarketRegion.DOMESTIC,), crop=CropType.RICE):
    return CropSellSimulation(Data(), SimulationConfig(crop, Country.INDIA, 2026, target_markets=list(markets)))


class SellPlansTest(unittest.TestCase):
    def test_gross_price_can_lose_and_trace_matches_net_winner(self):
        sim = simulation((MarketRegion.EXPORT_ASIA, MarketRegion.DOMESTIC))
        prices = [{'month': m, 'year': 2026, 'price_usd_per_tonne': p,
                   'lower_bound': p - 10, 'upper_bound': p + 10, 'trend': 'flat'}
                  for m, p in [(1, 250), (4, 252), (5, 249)]]
        with patch.object(sim.market, '_forecast_prices', return_value=prices), \
                patch.object(sim.logistics, '_calculate_full_logistics_cost',
                             wraps=sim.logistics._calculate_full_logistics_cost) as quote:
            rec = sim.run()
        self.assertEqual(rec.recommended_sell_month, 1)
        self.assertEqual(rec.recommended_market, MarketRegion.DOMESTIC)
        self.assertEqual(rec.expected_price_usd_per_tonne, 250)
        self.assertEqual(rec.net_profit_usd, rec.net_price_usd_per_tonne * rec.available_volume_tonnes)
        self.assertEqual(rec.alternatives[0]['month'], 4)
        self.assertEqual(rec.alternatives[0]['price_usd'], 252)
        self.assertGreater(rec.net_price_usd_per_tonne, rec.alternatives[0]['net_price_usd'])
        self.assertTrue(all(n == 1 for n in Counter(call.args for call in quote.call_args_list).values()))
        selected, = [r for r in rec.negotiation_rounds if r['selected']]
        proposal = selected['proposal']
        self.assertEqual((proposal['sell_month'], proposal['market'], proposal['price_usd_per_tonne']),
                         (rec.recommended_sell_month, rec.recommended_market.value, rec.expected_price_usd_per_tonne))
        self.assertEqual(selected['evaluations']['logistics']['cost']['total_cost_usd_per_tonne'],
                         rec.logistics_cost_per_tonne)
        self.assertLessEqual(len(rec.negotiation_rounds), 3)
        self.assertIn('shared', rec.price_basis.lower())

    def test_blocks_unavailable_routes_and_storage_over_capacity(self):
        sim = simulation((MarketRegion.DOMESTIC, MarketRegion.EXPORT_NORTH_AMERICA))
        rec = sim.run()
        self.assertEqual(rec.recommended_market, MarketRegion.DOMESTIC)
        self.assertLessEqual(rec.storage_months, 6)
        self.assertTrue(all(a['market'] == 'domestic' and a['storage_months'] <= 6 for a in rec.alternatives))
        reasons = {r['reason'] for r in rec.rejected_candidates}
        self.assertEqual(reasons, {'No modeled route available', 'Storage duration exceeds capacity'})
        self.assertTrue(all(r['status'] == 'infeasible' for r in rec.rejected_candidates))

    def test_explicit_error_if_all_routes_blocked_or_none_configured(self):
        for markets in [(MarketRegion.EXPORT_NORTH_AMERICA,), ()]:
            with self.subTest(markets=markets), self.assertRaisesRegex(ValueError, 'No feasible sell plan'):
                simulation(markets).run()

    def test_no_suitable_mode_means_no_route(self):
        sim = simulation()
        with patch.object(LogisticsAgent, '_is_mode_suitable', return_value=False):
            with self.assertRaisesRegex(ValueError, 'No feasible sell plan'):
                sim.run()

    def test_no_votes_is_evaluated_feasible_fallback_not_consensus(self):
        sim = simulation()
        no_vote = {'score': 0, 'reasoning': 'Rejected'}
        with patch.object(sim.farmer, '_evaluate_sell_proposal', return_value=no_vote), \
                patch.object(sim.market, '_evaluate_market_proposal', return_value=no_vote), \
                patch.object(sim.logistics, '_evaluate_logistics_proposal', return_value=no_vote):
            rec = sim.run()
        self.assertFalse(rec.consensus_reached)
        self.assertEqual(rec.selected_plan_status, 'feasible_fallback')
        self.assertEqual(len(rec.negotiation_rounds), 3)
        self.assertTrue(all(r['status'] == 'not_unanimous' for r in rec.negotiation_rounds))
        self.assertFalse(any(v['accept'] for r in rec.negotiation_rounds for v in r['evaluations'].values()))

    def test_unanimous_vote_on_best_plan(self):
        sim = simulation()
        vote = {'score': 1, 'reasoning': 'Accepted'}
        with patch.object(sim.farmer, '_evaluate_sell_proposal', return_value=vote), \
                patch.object(sim.market, '_evaluate_market_proposal', return_value=vote), \
                patch.object(sim.logistics, '_evaluate_logistics_proposal', return_value=vote):
            rec = sim.run()
        self.assertTrue(rec.consensus_reached)
        self.assertEqual(rec.selected_plan_status, 'consensus')
        self.assertEqual(len(rec.negotiation_rounds), 1)

    def test_modular_storage_and_default_calendar(self):
        sim = simulation()
        self.assertEqual([sim._calculate_storage_months(m) for m in (10, 12, 1, 2, 9)], [0, 0, 0, 1, 8])
        self.assertEqual(simulation(crop=CropType.WHEAT)._calculate_storage_months(1), 8)
        self.assertEqual(simulation(crop=CropType.BARLEY).run().storage_months, 0)

    def test_legacy_llm_config_does_not_initialize_llm_agents(self):
        with patch('src.agents.llm_agents.create_llm_agents', side_effect=AssertionError('LLM on decision path')):
            sim = CropSellSimulation(Data(), llm_config=SimpleNamespace(enabled=True))
        self.assertIs(type(sim.logistics), LogisticsAgent)
