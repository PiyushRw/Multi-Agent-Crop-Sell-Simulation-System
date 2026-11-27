import unittest

import pandas as pd

from src.agents.farmer import FarmerAgent


class YieldDataTest(unittest.TestCase):
    def test_latest_five_supported_units_only_and_no_target_year(self):
        class Data:
            def get_production_data(self, **kwargs):
                rows = [(2020, 300000, 'hg/ha'), (2025, 8000, 'lb/acre'),
                        (2024, 5, 't/ha'), (2023, 60000, 'hg/ha'),
                        (2022, 7000, 'kg/ha'), (2021, 8, 't/ha'),
                        (2019, 90000, 'hg/ha'), (2026, 90000, 'kg/ha'),
                        (2025, float('nan'), 'kg/ha')]
                return pd.DataFrame([{'Element Code': 5412, 'Year': y, 'Value': v, 'Unit': u} for y, v, u in rows])
        result = FarmerAgent('test', Data()).act(dict(crop='wheat', country='india',
                                                       production_year=2026, farm_size_ha=100))
        self.assertEqual(result['production_estimate']['yield'], 11200)
        self.assertEqual(result['production_estimate']['volume'], 1120)
