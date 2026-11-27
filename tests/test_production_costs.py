import unittest
from test_sell_plans import Data
from src.agents.models import Country, CropType, USD_TO_INR
from src.simulation.orchestrator import CropSellSimulation, SimulationConfig


class ProductionCostsTest(unittest.TestCase):
    def test_explicit_cost_does_not_change_ranking_or_legacy_net(self):
        base = CropSellSimulation(Data(), SimulationConfig(CropType.WHEAT, Country.INDIA, 2026)).run()
        cost = CropSellSimulation(Data(), SimulationConfig(CropType.WHEAT, Country.INDIA, 2026,
                                                           production_cost_usd=2000)).run()
        self.assertIsNone(base.net_after_production_usd)
        self.assertEqual(base.net_profit_usd, cost.net_profit_usd)
        self.assertEqual(base.recommended_sell_month, cost.recommended_sell_month)
        self.assertAlmostEqual(cost.net_after_production_usd, base.net_profit_usd - 2000)
        self.assertAlmostEqual(cost.net_after_production_inr, cost.net_after_production_usd * USD_TO_INR)

    def test_invalid_production_cost_rejected(self):
        for value in (-1, float('nan'), float('inf'), True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                SimulationConfig(CropType.WHEAT, Country.INDIA, 2026, production_cost_usd=value)
