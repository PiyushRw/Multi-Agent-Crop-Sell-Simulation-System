import unittest
from unittest.mock import patch
from types import SimpleNamespace
from test_sell_plans import simulation


class RoadmapTest(unittest.TestCase):
    def test_live_path_is_configured_on_server_only(self):
        from src.language_service import configured_completion
        with patch.dict('os.environ', {}, clear=True):
            self.assertIsNone(configured_completion())
        with patch.dict('os.environ', {'CROP_LLM_ENABLED':'1','GEMINI_API_KEY':'example-test-key'}, clear=True):
            complete = configured_completion()
            self.assertTrue(callable(complete))

    def test_transient_error_uses_one_retry(self):
        import io
        import os
        from urllib.error import HTTPError
        from src.language_service import configured_completion
        response = io.BytesIO(b'{"candidates":[{"content":{"parts":[{"text":"{\\"area_hectares\\": 15}"}]}}]}')
        temporary = HTTPError('https://example.invalid', 503, 'temporary', {}, None)
        with patch.dict(os.environ, {'CROP_LLM_ENABLED':'1','GEMINI_API_KEY':'example-test-key'}, clear=True), \
                patch('src.language_service.urlopen', side_effect=[temporary, response]) as transport:
            result = configured_completion()('Extract acreage')
        self.assertEqual(result, '{"area_hectares": 15}')
        self.assertEqual(transport.call_count, 2)

    def test_graph_emits_agent_steps_in_order(self):
        rec = simulation().run()
        self.assertEqual(rec.workflow_trace, ['farmer', 'market', 'logistics', 'evaluate', 'recommend'])

    def test_graph_conditionally_routes_split_cash_plan(self):
        sim = simulation()
        sim.config.cash_deadline = (2027, 1)
        sim.config.minimum_cash_usd = 1000
        rec = sim.run()
        self.assertEqual(rec.workflow_trace[-1], 'split_sale')
        self.assertTrue(rec.split_requested)
        self.assertIsNotNone(rec.split_plan)

    def test_risk_preference_changes_a_risky_choice_and_is_reproducible(self):
        from src.simulation.planning import simulate_price_risk
        stable = simulate_price_risk(210, 40, 206, 214, 'low')
        volatile = simulate_price_risk(230, 40, 130, 330, 'low')
        self.assertGreater(stable['utility_usd_per_tonne'], volatile['utility_usd_per_tonne'])
        aggressive = simulate_price_risk(230, 40, 130, 330, 'high')
        self.assertGreater(aggressive['utility_usd_per_tonne'], stable['utility_usd_per_tonne'])
        self.assertEqual(stable, simulate_price_risk(210, 40, 206, 214, 'low'))

    def test_split_reprices_each_load_meets_deadline_and_conserves_volume(self):
        from src.simulation.planning import optimize_two_sales
        candidates = [dict(year=2026, sell_month=m, market='domestic', storage_months=0, price_usd_per_tonne=p)
                      for m,p in [(5, 110),(7,160)]]
        def quote(market, volume, storage):
            return {'total_cost_usd_per_tonne': 10 + 100 / volume}
        plan = optimize_two_sales(candidates, 100, (2026,6), 2100, quote)
        self.assertEqual(len(plan['sales']), 2)
        self.assertAlmostEqual(sum(x['tonnes'] for x in plan['sales']), 100)
        self.assertGreaterEqual(plan['cash_by_deadline_usd'], 2100)
        self.assertEqual(plan['sales'][0]['tonnes'], 22)
        self.assertEqual(plan['sales'][0]['sell_month'], 5)
        self.assertIsNone(optimize_two_sales(candidates, 100, (2026,6), 20000, quote))
