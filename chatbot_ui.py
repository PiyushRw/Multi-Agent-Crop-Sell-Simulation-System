"""Offline Streamlit workspace for the crop selling simulator."""
from calendar import month_abbr, month_name
from datetime import date, datetime
import re
import logging
import os
from pathlib import Path

import streamlit as st

from src.agents.models import Country, CropType, INDIA_MSP_2026_27, MSP_SEASON, USD_TO_INR
from src.language_service import configured_completion
from src.farm_profiles import MAX_BYTES, PROFILE_FIELDS, export_profile, import_profile
from src.data.road_routes import load_road_route
from src.query_guard import detect_unsupported_commodity
from src.query_input import indian_locality, needs_simulation, parse_query
from src.simulation.orchestrator import SimulationConfig, run_simulation

ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger(__name__)
CROP_LABELS = {crop.value: crop.value.replace('_', ' ').title() for crop in CropType}
COUNTRY_LABELS = {country.value: country.value.title() for country in Country}
COUNTRY_LABELS['usa'] = 'United States'
DEFAULTS = dict(crop='wheat', country='india', year=2026, area_hectares=1000.0,
                risk_tolerance='moderate', sale_strategy='Single sale',
                cash_deadline=date(2026, 6, 30), minimum_cash_usd=0.0, procurement_eligible=False)
FIELDS = tuple(DEFAULTS)


def money(value, india):
    return f"{'₹' if india else '$'}{value:,.0f}"


def market_name(value):
    return value.replace('_', ' ').title()


def init_session():
    state = st.session_state
    for key, value in dict(messages=[], recommendation=None, recommendation_inputs=None,
                           history=[], error=None).items():
        if key not in state:
            state[key] = value
    for field, value in DEFAULTS.items():
        if f'input_{field}' not in state:
            state[f'input_{field}'] = value


def reset_workspace():
    state = st.session_state
    if state.recommendation or state.messages:
        inputs = state.recommendation_inputs or DEFAULTS
        label = f"{CROP_LABELS[inputs['crop']]} / {COUNTRY_LABELS[inputs['country']]} / {inputs['year']}"
        snapshot = dict(label=label, saved_at=datetime.now().strftime('%H:%M'),
                        messages=state.messages.copy(), recommendation=state.recommendation,
                        recommendation_inputs=state.recommendation_inputs)
        state.history = [snapshot, *state.history][:10]
    restore_workspace(None)


def restore_workspace(index):
    state = st.session_state
    snapshot = state.history[index] if index is not None else {}
    state.messages = snapshot.get('messages', []).copy()
    state.recommendation = snapshot.get('recommendation')
    state.recommendation_inputs = snapshot.get('recommendation_inputs')
    state.error = None
    state.last_form_inputs = None
    for field, value in {**DEFAULTS, **(state.recommendation_inputs or {})}.items():
        state[f'input_{field}'] = value


def scenario_options(inputs):
    split = inputs['sale_strategy'] == 'Compare split sale'
    deadline = inputs['cash_deadline']
    if split and type(deadline) is not date:
        raise ValueError('Choose a cash deadline month for the split sale.')
    extra = dict(procurement_eligible=inputs['procurement_eligible'])
    if split:
        extra.update(cash_deadline=(deadline.year, deadline.month), minimum_cash_usd=inputs['minimum_cash_usd'])
    SimulationConfig(CropType(inputs['crop']), Country(inputs['country']), inputs['year'],
                     inputs['area_hectares'], risk_tolerance=inputs['risk_tolerance'], **extra)
    return extra


def run_scenario(inputs):
    state = st.session_state
    try:
        extra = scenario_options(inputs)
        if path := os.getenv('CROP_ROAD_ROUTE_FILE'):
            route = load_road_route(Path(path))
            if route.country == inputs['country']:
                extra['road_route'] = route
        with st.spinner('Evaluating sale options…'):
            rec = run_simulation(inputs['crop'], inputs['country'], inputs['year'], inputs['area_hectares'],
                                 str(ROOT / 'data'), risk_tolerance=inputs['risk_tolerance'], **extra)
    except ValueError as exc:
        state.error = str(exc)
    except Exception:
        LOG.exception('Simulation failed')
        state.error = 'The scenario could not run. Check that the FAOSTAT data is available and try again.'
    else:
        state.recommendation = rec
        state.recommendation_inputs = inputs.copy()
        state.error = None
        return rec
    state.recommendation = None
    state.recommendation_inputs = None
    return None


def apply_profile(upload):
    state = st.session_state
    try:
        if upload.size > MAX_BYTES:
            raise ValueError('Profile is larger than 4 KB.')
        profile = import_profile(upload.getvalue())
    except (ValueError, TypeError) as exc:
        state.profile_error = str(exc)
        return
    restore_workspace(None)
    for field, value in profile.items():
        state[f'input_{field}'] = value
    state.profile_error = None


def clear_procurement_confirmation():
    st.session_state.input_procurement_eligible = False


def scenario_panel():
    with st.container(border=True):
        st.subheader('Scenario', anchor=False)
        st.caption('Choose a crop, country, area and harvest year, then run a scenario. Compare the modeled returns after logistics.')
        st.selectbox('Crop', list(CROP_LABELS), format_func=CROP_LABELS.get, key='input_crop', on_change=clear_procurement_confirmation)
        st.selectbox('Country', list(COUNTRY_LABELS), format_func=COUNTRY_LABELS.get, key='input_country', on_change=clear_procurement_confirmation)
        st.number_input('Farm area (ha)', min_value=0.0, max_value=10000.0, step=1.0,
                        format='%.2f', key='input_area_hectares')
        st.number_input('Harvest year', min_value=2020, max_value=2030, step=1, key='input_year', on_change=clear_procurement_confirmation)
        with st.expander('Advanced'):
            st.selectbox('Risk preference', ['low', 'moderate', 'high'], format_func=str.capitalize,
                         key='input_risk_tolerance')
            st.selectbox('Sale strategy', ['Single sale', 'Compare split sale'], key='input_sale_strategy')
            st.selectbox('India procurement eligibility', [False, True],
                         format_func=lambda value: 'Confirmed for this crop and season' if value else 'Not confirmed (market forecast only)',
                         help='Confirm only if an applicable buyer, location, registration and crop grade are verified. The rate is conditional, not a guaranteed sale price.',
                         key='input_procurement_eligible')
            st.date_input('Cash deadline month', min_value=date(2020, 1, 1), max_value=date(2031, 12, 31),
                          key='input_cash_deadline', help='If comparing split sales, proceeds are due by the end of this month.')
            st.number_input('Minimum net cash (USD)', min_value=0.0, step=100.0, key='input_minimum_cash_usd',
                            help='Used only for split-sale comparison; set zero for no minimum.')
        submitted = st.button('Run scenario', type='primary', width='stretch')
    st.button('New analysis', on_click=reset_workspace, width='stretch')
    if st.session_state.history:
        with st.expander('Recent analyses'):
            for i, item in enumerate(st.session_state.history):
                st.button(f"{item['label']} — {item['saved_at']}", key=f'history_{i}',
                          on_click=restore_workspace, args=(i,), width='stretch')
    form_inputs = {field: st.session_state[f'input_{field}'] for field in FIELDS}
    with st.expander('Farm profile'):
        st.caption('Save or reload scenario inputs as a local file. Chat and credentials are not included.')
        profile_inputs = st.session_state.recommendation_inputs or form_inputs
        if profile_inputs['area_hectares'] > 0:
            st.download_button('Download profile', export_profile({key: profile_inputs[key] for key in PROFILE_FIELDS}), 'crop-farm-profile.json',
                               'application/json', on_click='ignore', width='stretch')
        upload = st.file_uploader('Open profile', type=['json'])
        if upload is not None:
            st.button('Apply profile', on_click=apply_profile, args=(upload,), width='stretch')
        if profile_error := st.session_state.get('profile_error'):
            st.warning(profile_error)
    return form_inputs, submitted


def show_recommendation(rec):
    st.subheader('Recommendation', anchor=False)
    if not rec:
        with st.container(border=True):
            st.markdown('**Start with a scenario**')
            st.write('Run the scenario to compare selling windows, or describe your farm below.')
            st.caption('Example: When should I sell wheat in India from 20 acres in 2026?')
        return

    india = rec.country == Country.INDIA
    window = f'{month_name[rec.recommended_sell_month]} {rec.recommended_sell_year}'
    status = 'All three agents agreed' if rec.consensus_reached else 'Feasible plan; agents did not all agree'
    with st.container(border=True):
        st.caption(f'{CROP_LABELS[rec.crop.value]} / {COUNTRY_LABELS[rec.country.value]}')
        st.subheader(window, anchor=False)
        channel = 'Conditional India MSP procurement' if rec.msp_price_inr_per_quintal else f'{market_name(rec.recommended_market.value)} market'
        st.write(f'{channel}. {status}.')
        if rec.msp_price_inr_per_quintal:
            st.warning('Confirm local buyer acceptance and payment terms; procurement is not guaranteed.')
        first, second, third = st.columns(3, gap='small')
        first.metric('Net after logistics / t', money(rec.net_price_inr_per_tonne if india else rec.net_price_usd_per_tonne, india))
        second.metric('Total after logistics', money(rec.net_profit_inr if india else rec.net_profit_usd, india))
        third.metric('Estimated harvest', f'{rec.available_volume_tonnes:,.1f} t')
        st.caption('Modeled estimates, not live quotes. Growing costs are excluded.')

    if rec.split_requested:
        with st.expander('Split-sale comparison', expanded=True):
            if rec.split_plan is None:
                st.warning('No two-sale plan on the modeled grid met the requested cash target and deadline.')
            else:
                factor = USD_TO_INR if india else 1
                split = rec.split_plan
                for sale in split['sales']:
                    channel = 'Conditional MSP procurement' if sale.get('procurement') else market_name(sale['market'])
                    st.write(f"{month_name[sale['sell_month']]} {sale['year']} / {channel}: "
                             f"{sale['tonnes']:,.1f} t, {money(sale['net_usd'] * factor, india)} net.")
                st.write(f"Total net: {money(split['total_net_usd'] * factor, india)}. "
                         f"Cash by {split['deadline']}: {money(split['cash_by_deadline_usd'] * factor, india)}.")
                st.caption('Two separate months; each shipment is repriced. Cash is assumed available at modeled arrival.')
    with st.expander('Compare alternatives and review agent votes'):
        price = rec.expected_price_inr_per_tonne if india else rec.expected_price_usd_per_tonne
        costs = rec.logistics_cost_inr_per_tonne if india else rec.logistics_cost.total_cost_usd_per_tonne
        st.write(f'**Gross price:** {money(price, india)}/t. **Logistics:** {money(costs, india)}/t.')
        st.write(f'{rec.transport_mode.replace("_", " ").title()}, {rec.distance_km:,.0f} km, '
                 f'{rec.transit_days} days in transit, {rec.storage_months} months of storage.')
        st.caption(rec.price_basis)
        st.caption(rec.route_basis)
        if rec.alternatives:
            st.markdown('**Alternatives, ranked by risk-adjusted score**')
            for item in rec.alternatives:
                net = item['net_price_inr'] if india else item['net_price_usd']
                channel = 'Conditional MSP procurement' if item.get('procurement') else market_name(item['market'])
                st.write(f"{month_abbr[item['month']]} {item['year']} / {channel}: {money(net, india)}/t")
        risk = rec.price_risk
        if risk:
            factor = USD_TO_INR if india else 1
            st.write('**Price sensitivity (P05 to P95):** '
                     f"{money(risk['p05_usd_per_tonne'] * factor, india)} to "
                     f"{money(risk['p95_usd_per_tonne'] * factor, india)} per tonne after logistics.")
            st.caption(f"{risk['sample_count']:,} simulated price scenarios. Illustrative, not calibrated probabilities.")
        if rec.workflow_trace:
            st.caption('Workflow: ' + ' → '.join(rec.workflow_trace))
        st.markdown('**Agent votes**')
        for entry in rec.negotiation_rounds:
            plan = entry['proposal']
            votes = ', '.join(f"{name.title()}: {'accept' if vote['accept'] else 'reject'}"
                              for name, vote in entry['evaluations'].items())
            suffix = ' (selected)' if entry['selected'] else ''
            st.write(f"{month_abbr[plan['sell_month']]} {plan['year']} / {market_name(plan['market'])}{suffix}: {votes}")
        if rec.risk_factors:
            st.caption('Risks: ' + '; '.join(rec.risk_factors))


def respond(query, form_inputs):
    state = st.session_state
    unsupported = detect_unsupported_commodity(query)
    if unsupported:
        return 'This tool covers wheat, rice paddy, maize, soybeans, barley, and sorghum.'
    last_inputs = state.recommendation_inputs
    base = last_inputs if last_inputs and form_inputs == state.get('last_form_inputs') else form_inputs
    is_msp = bool(re.search(r'\bmsp\b|minimum support price', query, re.IGNORECASE))
    complete = None if is_msp else configured_completion(ROOT / '.env')
    state.language_mode = 'Local parser'
    attempted = False

    def extract(prompt):
        nonlocal attempted
        attempted = True
        return complete(prompt)

    try:
        params, warning = parse_query(query, base, extract if complete else None)
    except ValueError as exc:
        return str(exc)
    if warning and 'not modeled' in warning:
        if not re.search(r'\bbigha|बीघा', query, re.IGNORECASE):
            return warning + ' To compare two sales with a cash deadline, use Scenario → Advanced.'
        return warning
    if attempted:
        state.language_mode = 'Local fallback' if warning else 'Server LLM'
    if is_msp:
        msp = INDIA_MSP_2026_27.get(CropType(params['crop'])) if params['country'] == 'india' else None
        if msp is None:
            return 'No configured India MSP reference is available for this selection.'
        return f"{CROP_LABELS[params['crop']]} MSP reference ({MSP_SEASON}): ₹{msp:,.0f}/quintal. This is not a guaranteed local sale price."
    if any(params[key] != base[key] for key in ('crop', 'country', 'year')):
        params['procurement_eligible'] = False
    try:
        scenario_options(params)
    except ValueError as exc:
        return str(exc)
    state.last_form_inputs = form_inputs.copy()
    rec = state.recommendation
    options_changed = last_inputs is None or any(last_inputs.get(k) != params.get(k) for k in FIELDS[5:])
    if rec is None or needs_simulation(last_inputs, params) or options_changed:
        rec = run_scenario(params)
    if not rec:
        return 'No recommendation was produced. See the scenario message above.'
    india = rec.country == Country.INDIA
    net = rec.net_price_inr_per_tonne if india else rec.net_price_usd_per_tonne
    reply = (f"For {params['area_hectares']:,.2f} ha of {CROP_LABELS[rec.crop.value].lower()}, "
            f"the best modeled option is **{month_name[rec.recommended_sell_month]} {rec.recommended_sell_year}** "
            f"via **{market_name(rec.recommended_market.value)}**, at **{money(net, india)}/t** after logistics.")
    if rec.msp_price_inr_per_quintal:
        reply += "\n\nThis assumes eligible procurement; acceptance and payment are not guaranteed."
    locality = indian_locality(query)
    if locality and india:
        reply += f"\n\nThis is an India-wide estimate, not {locality.title()}-specific advice."
    return reply + (f"\n\n{warning}" if warning else "")


def main():
    st.set_page_config(page_title='Crop Sell Advisor', layout='wide', initial_sidebar_state='collapsed')
    st.markdown(f"<style>{(ROOT / 'ui' / 'workspace.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
    init_session()
    st.title('Crop Sell Advisor', anchor=False)
    st.write('Compare when and where to sell a harvest, after logistics costs.')
    st.divider()
    controls, results = st.columns([1, 2.15], gap='large')
    with controls:
        form_inputs, submitted = scenario_panel()
    if submitted:
        st.session_state.last_form_inputs = form_inputs.copy()
        run_scenario(form_inputs)
    with results:
        if st.session_state.error:
            st.error(st.session_state.error)
        elif st.session_state.recommendation and form_inputs != st.session_state.get('last_form_inputs'):
            st.info('Inputs changed. Run the scenario to update the recommendation.')
        show_recommendation(st.session_state.recommendation)
        from src.evidence_panel import show_current_evidence
        show_current_evidence(st.session_state.recommendation, ROOT)
        st.subheader('Ask about this scenario', anchor=False)
        st.caption('Try “When should I sell wheat?” or “20 acres”. For a cash deadline, use the Scenario’s Advanced options.')
        for message in st.session_state.messages:
            avatar = ':material/person:' if message['role'] == 'user' else ':material/analytics:'
            with st.chat_message(message['role'], avatar=avatar):
                st.markdown(message['content'])
        if configured_completion(ROOT / '.env') is not None:
            st.caption('If enabled on this server, natural-language queries are sent to Gemini for input extraction.')
        query = st.chat_input('Ask a question or update the farm area', max_chars=600)
        if query and query.strip():
            st.session_state.messages += [{'role': 'user', 'content': query}]
            reply = respond(query, form_inputs)
            st.session_state.messages += [{'role': 'assistant', 'content': reply}]
            st.rerun()
    st.divider()
    st.caption('Based on historical FAOSTAT data and modeled routes. Check local prices before making a sale.')


if __name__ == '__main__':
    main()
