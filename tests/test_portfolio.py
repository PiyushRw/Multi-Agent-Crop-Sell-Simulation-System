import pytest

from src.agents.models import Country, CropType, MarketRegion, INDIA_MSP_2026_27, USD_TO_INR
from src.query_input import parse_query
from src.simulation.orchestrator import CropSellSimulation, SimulationConfig
from test_sell_plans import Data
import test_workspace_ui


@pytest.mark.parametrize('text', [
    'Sell wheat by 2026-06-30', 'Need to sell before 30/06/2026',
    'Sell no later than 30 June 2026', 'Can I sell by end of June?',
    'Wheat needs to be sold before June 30', 'Sell wheat by 06-30',
])
def test_offline_chat_does_not_drop_deadlines(text):
    _, warning = parse_query(text, {})
    assert warning and 'not modeled' in warning


def test_harvest_year_is_not_a_deadline():
    assert parse_query('When to sell wheat in 2026?', {}) == ({'crop': 'wheat', 'year': 2026}, None)


def test_general_market_is_not_rebased_or_floored_to_msp():
    sim = CropSellSimulation(Data(), SimulationConfig(CropType.WHEAT, Country.INDIA, 2026))
    rec = sim.run()
    assert sim.market.price_history[-1].price_usd_per_tonne == 200
    assert all(row['price_usd_per_tonne'] < 240 for row in rec.price_forecast)
    assert rec.msp_price_inr_per_quintal == 0


def test_msp_requires_matching_explicit_procurement():
    config = SimulationConfig(CropType.WHEAT, Country.INDIA, 2026,
                              procurement_eligible=True)
    sim = CropSellSimulation(Data(), config)
    rec = sim.run()
    eligible = [c['proposal'] for c in sim._ranked_candidates if c['proposal'].get('procurement')]
    assert eligible
    rate = INDIA_MSP_2026_27[CropType.WHEAT] * 10 / USD_TO_INR
    for candidate in eligible:
        assert candidate['market'] == MarketRegion.DOMESTIC.value
        assert candidate['year'] == 2026
        assert candidate['sell_month'] in (4, 5, 6)
        assert candidate['price_usd_per_tonne'] == pytest.approx(rate)
    config.production_year = 2027
    sim = CropSellSimulation(Data(), config)
    sim.run()
    assert not any(c['proposal'].get('procurement') for c in sim._ranked_candidates)


@pytest.mark.parametrize('entry', ['form', 'chat'])
def test_out_of_season_split_deadline_never_reaches_engine(entry):
    case = test_workspace_ui.WorkspaceUITest()
    try:
        app, engine = case.app()
        next(w for w in app.selectbox if w.label == 'Sale strategy').select('Compare split sale')
        next(w for w in app.number_input if w.label == 'Harvest year').set_value(2028)
        if entry == 'form':
            next(w for w in app.button if w.label == 'Run scenario').click().run()
        else:
            app.chat_input[0].set_value('When should I sell wheat?').run()
        assert not app.exception
        assert engine.call_count == 0
    finally:
        case.doCleanups()
