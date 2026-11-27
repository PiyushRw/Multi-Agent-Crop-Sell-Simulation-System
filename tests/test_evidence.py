import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

NOW = datetime(2026, 11, 27, 19, 23, tzinfo=timezone.utc)


def weather_at(stamp):
    return {'latitude':30.9,'longitude':75.85,'utc_offset_seconds':0,
            'current_units':{'temperature_2m':'°C', 'precipitation':'mm'},
            'current':{'time':stamp,'interval':900,'temperature_2m':15.2,'precipitation':0}}


def row(date='27/11/2026', market='Ludhiana', grade='FAQ'):
    return dict(state='Punjab', district='Ludhiana', market=market, commodity='Wheat',
                variety='Other', grade=grade, arrival_date=date, modal_price='2300')


class EvidenceTest(unittest.TestCase):
    def test_exact_scope_and_freshness_and_no_forecast_certification(self):
        from src.simulation.evidence import check_current_sources
        result = check_current_sources('wheat', weather=lambda: weather_at('2026-11-27T19:15'),
                                       market=lambda _: [row(market='Sirhind'), row(), row()],
                                       now=NOW, complete=lambda _: '{"focus":"market"}')
        self.assertEqual(result['weather']['status'], 'current_context')
        self.assertEqual(result['market']['status'], 'recent_reference')
        self.assertEqual(result['market']['value_inr_per_quintal'], 2300)
        self.assertEqual(result['review_mode'], 'Gemini')
        self.assertEqual(result['trace'], ['weather', 'market', 'policy', 'reconcile', 'review'])
        self.assertEqual(result['forecast_status'], 'not_verified')

    def test_policy_compares_only_the_same_season(self):
        from src.simulation.evidence import check_current_sources
        page = '<table><tr><th>Crops</th><th>MSP RMS 2027-28</th><th>MSP RMS 2026-27</th></tr><tr><td>Wheat</td><td>2610</td><td>2585</td></tr></table>'
        result = check_current_sources('wheat', weather=lambda: {}, now=NOW, policy=lambda: page)
        self.assertEqual(result['policy']['status'], 'matches_model_reference')
        self.assertEqual(result['policy']['rates_inr_per_quintal'], {'2026-27': 2585, '2027-28': 2610})
        self.assertEqual(result['forecast_status'], 'not_verified')

    def test_stale_data_and_unsupported_review_never_turn_into_verified(self):
        from src.simulation.evidence import check_current_sources
        result = check_current_sources('wheat', weather=lambda: weather_at('2026-11-27T14:15'),
                                       market=lambda _: [row('20/11/2026')], now=NOW,
                                       complete=lambda _: json.dumps({'focus':'weather','price':1}))
        self.assertEqual(result['weather']['status'], 'stale')
        self.assertEqual(result['market']['status'], 'stale')
        self.assertEqual(result['review_mode'], 'Deterministic')
        self.assertNotEqual(result['focus'], 'market')

    def test_conflicting_local_quotes_and_checkpoint_after_reopen(self):
        from src.simulation.evidence import check_current_sources, read_checkpoint
        from pathlib import Path
        import os
        parent = os.environ.get('HERMES_HOME')
        with tempfile.TemporaryDirectory(dir=parent if parent and Path(parent).is_dir() else '.') as scratch:
            db = Path(scratch) / 'evidence.sqlite'
            result = check_current_sources('wheat', weather=lambda: weather_at('2026-11-27T19:15'),
                                           market=lambda _: [row(), {**row(), 'modal_price': '2400'}],
                                           now=NOW, checkpoint_db=db)
            self.assertEqual(result['market']['status'], 'ambiguous')
            restored = read_checkpoint(db, result['run_id'])
            self.assertEqual(restored['trace'], result['trace'])
            self.assertEqual(restored['market']['status'], 'ambiguous')
            self.assertNotIn('chat', restored)

    def test_market_without_rows_and_no_network_for_unsupported_commodity(self):
        from unittest.mock import Mock
        from src.simulation.evidence import check_current_sources
        market = Mock(return_value=[])
        result = check_current_sources('barley', weather=lambda: weather_at('2026-11-27T19:15'),
                                       market=market, now=NOW)
        self.assertEqual(result['market']['status'], 'unsupported')
        self.assertNotIn('review', result['trace'])
        market.assert_not_called()
