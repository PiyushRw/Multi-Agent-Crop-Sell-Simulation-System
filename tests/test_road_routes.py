import unittest
from src.agents.models import Country, CropType, MarketRegion
from src.simulation.orchestrator import CropSellSimulation, SimulationConfig
from test_sell_plans import Data


class RoadRouteTest(unittest.TestCase):
    def test_osrm_road_profile_does_not_become_a_rail_quote(self):
        from src.data.road_routes import RoadRoute
        route = RoadRoute('india', 'Model road corridor', 334.3, 14400, 'OSRM / OpenStreetMap')
        config = SimulationConfig(CropType.WHEAT, Country.INDIA, 2026,
                                  target_markets=[MarketRegion.DOMESTIC], road_route=route)
        rec = CropSellSimulation(Data(), config).run()
        self.assertEqual(rec.recommended_market, MarketRegion.DOMESTIC)
        self.assertEqual(rec.transport_mode, 'truck')
        self.assertEqual(rec.distance_km, 334.3)
        self.assertIn('OSRM', rec.route_basis)
        self.assertIn('Model road corridor', rec.route_basis)

    def test_cross_country_profile_is_rejected(self):
        from src.data.road_routes import RoadRoute
        with self.assertRaisesRegex(ValueError, 'country'):
            SimulationConfig(CropType.WHEAT, Country.USA, 2026,
                             road_route=RoadRoute('india', 'Local road', 334.3, 14400, 'OSRM'))
