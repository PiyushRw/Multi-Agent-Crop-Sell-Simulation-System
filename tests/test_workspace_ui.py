"""Offline Streamlit smoke tests; no credentials or FAOSTAT files required."""
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from src.simulation.orchestrator import CropSellSimulation, SimulationConfig
from src.agents.models import Country, CropType
from test_sell_plans import Data


def simulate(crop, country, year, farm_size, data_dir='data', **kwargs):
    return CropSellSimulation(Data(), SimulationConfig(CropType(crop), Country(country), year, farm_size)).run()


class WorkspaceUITest(unittest.TestCase):
    def app(self):
        patcher = patch('src.simulation.orchestrator.run_simulation', side_effect=simulate)
        self.addCleanup(patcher.stop)
        engine = patcher.start()
        return AppTest.from_file('../chatbot_ui.py').run(), engine

    def test_workspace_has_no_provider_or_key_controls(self):
        app, _ = self.app()
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, 'Crop Sell Advisor')
        self.assertFalse(list(app.text_input))
        self.assertFalse(list(app.checkbox))
        labels = [widget.label.lower() for widget in app.selectbox]
        self.assertFalse({'provider', 'model'}.intersection(labels))
        self.assertIn('Run scenario', [button.label for button in app.button])

    def test_server_extractor_changes_effective_inputs_without_key_controls(self):
        app, engine = self.app()
        with patch('src.language_service.configured_completion', return_value=lambda _: '{"area_hectares": 123}'):
            app.chat_input[0].set_value('update the farm area').run()
        self.assertFalse(app.exception)
        self.assertEqual(engine.call_count, 1)
        self.assertEqual(app.session_state['recommendation_inputs']['area_hectares'], 123)
        self.assertEqual(app.session_state['language_mode'], 'Server LLM')
        self.assertFalse(list(app.text_input))

    def test_current_evidence_runs_only_on_click_and_leaves_recommendation_intact(self):
        app, engine = self.app()
        next(b for b in app.button if b.label == 'Run scenario').click().run()
        rec = app.session_state['recommendation']
        from test_evidence import NOW, weather_at
        stub = dict(weather=lambda: weather_at('2026-11-27T19:15'), now=NOW)
        from src.simulation.evidence import check_current_sources
        with patch('src.simulation.evidence.check_current_sources', return_value=check_current_sources('wheat', **stub)) as check:
            next(b for b in app.button if b.label == 'Check current sources').click().run()
            check.assert_called_once()
        self.assertFalse(app.exception)
        self.assertEqual(engine.call_count, 1)
        self.assertEqual(app.session_state['recommendation'], rec)
        self.assertTrue(any('not verified' in item.value for item in app.warning))

    def test_gemini_does_not_block_first_turn_for_a_known_indian_state(self):
        app, engine = self.app()
        from unittest.mock import Mock
        model = Mock(return_value='{"crop":"rice_paddy","unsupported_constraint":true,"constraint_text":"from kerala"}')
        with patch('src.language_service.configured_completion', return_value=model):
            app.chat_input[0].set_value('when to sell rice from kerala of a 200 acre land?').run()
        model.assert_called_once()
        self.assertEqual(engine.call_count, 1)
        self.assertEqual(app.session_state['language_mode'], 'Server LLM')
        params = app.session_state['recommendation_inputs']
        self.assertEqual((params['crop'], params['country']), ('rice_paddy', 'india'))
        self.assertAlmostEqual(params['area_hectares'], 80.937128448)
        self.assertIn('not Kerala-specific', app.session_state['messages'][-1]['content'])

    def test_zero_area_is_a_clear_form_error(self):
        app, engine = self.app()
        next(widget for widget in app.number_input if widget.label == 'Farm area (ha)').set_value(0.0)
        next(b for b in app.button if b.label == 'Run scenario').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(engine.call_count, 0)
        self.assertIn('Area must be greater than zero.', [message.value for message in app.error])

    def test_form_run_follow_up_and_unsupported_constraint(self):
        app, engine = self.app()
        next(b for b in app.button if b.label == 'Run scenario').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(engine.call_count, 1)
        self.assertIn('Net after logistics / t', [metric.label for metric in app.metric])
        app.chat_input[0].set_value('20 acres').run()
        first = app.session_state['recommendation']
        app.chat_input[0].set_value('40 acres').run()
        second = app.session_state['recommendation']
        self.assertAlmostEqual(second.available_volume_tonnes, first.available_volume_tonnes * 2)
        app.chat_input[0].set_value('I need to repay my loan by June').run()
        self.assertFalse(app.exception)
        self.assertEqual(engine.call_count, 3)
        self.assertIn('not modeled', app.session_state['messages'][-1]['content'])
