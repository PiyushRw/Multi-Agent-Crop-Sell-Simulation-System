import unittest
from datetime import date


class FarmProfileTest(unittest.TestCase):
    def test_profile_round_trip_and_credentials_are_not_accepted(self):
        from src.farm_profiles import export_profile, import_profile
        expected = dict(crop='wheat', country='india', year=2026, area_hectares=20.,
                        risk_tolerance='moderate', sale_strategy='Compare split sale',
                        cash_deadline=date(2026, 6, 1), minimum_cash_usd=4000)
        loaded = import_profile(export_profile(expected).encode())
        self.assertEqual(loaded, expected)
        with self.assertRaises(ValueError):
            import_profile(b'{"version": 1, "inputs": {"GEMINI_API_KEY": "example"}}')
        with self.assertRaises(ValueError):
            export_profile({**expected, 'area_hectares': False})
