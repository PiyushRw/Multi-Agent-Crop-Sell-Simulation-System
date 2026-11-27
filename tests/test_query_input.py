import unittest

from src.query_input import parse_query, needs_simulation

BASE = dict(crop='wheat', country='india', year=2026, area_hectares=1000.0, risk_tolerance='moderate')


class QueryInputTest(unittest.TestCase):
    def test_area_year_and_risk_each_invalidate_same_crop_country(self):
        for query in ('20 acres', '2027', 'low risk'):
            params, warning = parse_query(query, BASE)
            self.assertIsNone(warning)
            self.assertTrue(needs_simulation(BASE, params))
        self.assertFalse(needs_simulation(BASE, BASE.copy()))

    def test_invalid_online_answers_and_failure_fall_back(self):
        for raw in ('not JSON', '{"area_hectares": -1}', '{"crop": "tea"}', '{"year": true}'):
            params, warning = parse_query('wheat, 20 acres', BASE, lambda _: raw)
            self.assertAlmostEqual(params['area_hectares'], 8.0937128448)
            self.assertIn('offline', warning)
        def unavailable(_):
            raise RuntimeError('private error')
        self.assertIn('offline', parse_query('20 acres', BASE, unavailable)[1])

    def test_valid_online_fields_and_offline_precedence(self):
        params, warning = parse_query('wheat 20 acres by Toronto', BASE,
                                      lambda _: '{"country": "canada", "area_hectares": 900}')
        self.assertIsNone(warning)
        self.assertEqual(params['country'], 'canada')
        self.assertAlmostEqual(params['area_hectares'], 8.0937128448)

    def test_unsupported_constraints_are_flagged(self):
        for query in ('I can store half for three months', 'need to repay my loan by June', '3 बीघा'):
            self.assertIn('not modeled', parse_query(query, BASE)[1])

    def test_invalid_explicit_area_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Area'):
            parse_query('-20 acres', BASE)
