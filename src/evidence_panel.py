"""Streamlit rendering for final evidence; credentials never enter the UI."""
import os
from pathlib import Path
import sqlite3

import streamlit as st

from src.data.current_evidence import fetch_policy, fetch_weather, market_fetcher
from src.language_service import configured_completion
from src.simulation import evidence


def show_current_evidence(rec, root: Path):
    if rec is None or rec.country.value != 'india':
        return
    state = st.session_state
    with st.expander('Current evidence and fact-check'):
        st.caption('Local checks use Ludhiana, Punjab, as a reference location, not your farm. '
                   'Official MSP is reported by marketing season. Nothing here changes the simulation.')
        if st.button('Check current sources'):
            checkpoint_path = os.getenv('CROP_EVIDENCE_DB')
            key = os.getenv('CROP_MANDI_API_KEY')
            try:
                with st.spinner('Checking dated sources…'):
                    report = evidence.check_current_sources(
                        rec.crop.value, weather=fetch_weather, market=market_fetcher(key), policy=fetch_policy,
                        complete=configured_completion(root / '.env'),
                        checkpoint_db=Path(checkpoint_path) if checkpoint_path else None)
                state.evidence_result = (rec, report, bool(checkpoint_path))
            except (OSError, sqlite3.Error, ValueError):
                st.error('Could not complete the evidence check. Check server configuration and try again.')
                return
        stored = state.get('evidence_result')
        if not stored or stored[0] is not rec:
            return
        _, report, checkpointed = stored
        st.warning('Forecast not verified. Dated sources provide context or confirm reference facts, not future selling price or proceeds.')
        st.write(evidence.NOTES[report['focus']])
        weather, market, policy = (report[field] for field in ('weather', 'market', 'policy'))
        if 'temperature_c' in weather:
            st.write(f"**Weather model context:** {weather['temperature_c']:g} °C; "
                     f"{weather['precipitation_mm']:g} mm over {weather['interval_minutes']:g} min. "
                     f"Model time: {weather['at']} ({weather['status'].replace('_', ' ')}).")
        else:
            st.write('**Weather:** no usable reading.')
        st.link_button('Open-Meteo weather source', weather['source'])
        if 'value_inr_per_quintal' in market:
            st.write(f"**Ludhiana mandi:** ₹{market['value_inr_per_quintal']:,.0f}/quintal for "
                     f"{market['commodity']}, {market['variety']} ({market['grade']}); {market['at']}. "
                     f"Status: {market['status'].replace('_', ' ')}.")
        else:
            st.write(f"**Mandi price:** {market['status'].replace('_', ' ')}. No price verified.")
        st.link_button('AGMARKNET data source', market['source'])
        if rates := policy.get('rates_inr_per_quintal'):
            st.write('**Official MSP:** ' + '; '.join(f'{season}: ₹{amount:,}/quintal' for season, amount in rates.items()))
            st.caption('Policy check: ' + policy['status'].replace('_', ' ') + '. MSP is not a mandi quote.')
        else:
            st.write('**MSP:** no scoped policy value verified for this crop.')
        st.link_button('PIB policy release', policy['source'])
        st.caption(f"Checked at {report['checked_at']} | Review: {report['review_mode']} | "
                   f"Trace: {' → '.join(report['trace'])}")
        if checkpointed:
            st.caption(f"Evidence checkpoint: {report['run_id']}")
