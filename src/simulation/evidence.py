"""Final evidence graph. Only public scope and observed evidence enter checkpoints."""
import json
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.checkpoint.sqlite import SqliteSaver
import requests

from ..data.current_evidence import (MARKET_COMMODITIES, MARKET_SOURCE, POLICY_SOURCE, WEATHER_SOURCE,
                                     market_evidence, policy_evidence, weather_evidence)

NOTES = {
    'market': 'The dated mandi quote is a local reference for its stated grade and variety, not a forecast validation.',
    'policy': 'Compare the modeled MSP with the same marketing season; a newer season is not a correction to the older rate.',
    'weather': 'The current weather is local model context. It does not confirm crop yield or future prices.',
    'missing': 'There is no usable current mandi quote for this check. Do not treat the simulation as a live quote.',
}


class EvidenceState(TypedDict, total=False):
    run_id: str
    crop: str
    checked_at: str
    trace: list[str]
    weather: dict
    market: dict
    policy: dict
    forecast_status: str
    allowed: list[str]
    focus: str
    review_mode: str


class EvidenceTools(TypedDict):
    weather: Callable | None
    market: Callable | None
    policy: Callable | None
    complete: Callable | None


def _record(state, step, **values):
    return {'trace': [*state['trace'], step], **values}


def _fetch(fetcher, source, evaluate, *args):
    if fetcher is None:
        return {'status': 'not_configured', 'source': source}
    try:
        return evaluate(fetcher(*args), *args)
    except (requests.RequestException, OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError):
        return {'status': 'unavailable', 'source': source}


def weather_node(state: EvidenceState, runtime: Runtime[EvidenceTools]):
    now = datetime.fromisoformat(state['checked_at'])
    result = _fetch(runtime.context['weather'], WEATHER_SOURCE, lambda data: weather_evidence(data, now))
    return _record(state, 'weather', weather=result)


def market_node(state: EvidenceState, runtime: Runtime[EvidenceTools]):
    commodity = MARKET_COMMODITIES.get(state['crop'])
    now = datetime.fromisoformat(state['checked_at'])
    result = (_fetch(runtime.context['market'], MARKET_SOURCE,
                     lambda data, name: market_evidence(data, name, now), commodity) if commodity else
              {'status': 'unsupported', 'source': MARKET_SOURCE})
    return _record(state, 'market', market=result)


def policy_node(state: EvidenceState, runtime: Runtime[EvidenceTools]):
    crop = state['crop']
    result = (_fetch(runtime.context['policy'], POLICY_SOURCE, lambda page: policy_evidence(page, crop))
              if crop in ('wheat', 'barley') else {'status': 'unsupported', 'source': POLICY_SOURCE})
    return _record(state, 'policy', policy=result)


def reconcile(state: EvidenceState):
    allowed = ['market' if state['market']['status'] == 'recent_reference' else 'missing']
    if state['policy'].get('rates_inr_per_quintal'):
        allowed.append('policy')
    if state['weather']['status'] == 'current_context':
        allowed.append('weather')
    return _record(state, 'reconcile', allowed=allowed, focus=allowed[0], forecast_status='not_verified',
                   review_mode='Deterministic')


def review_route(state: EvidenceState, runtime: Runtime[EvidenceTools]):
    return 'review' if runtime.context['complete'] is not None and len(state['allowed']) > 1 else END


def review(state: EvidenceState, runtime: Runtime[EvidenceTools]):
    complete = runtime.context['complete']
    try:
        options = {key: NOTES[key] for key in state['allowed']}
        raw = complete('Choose one evidence caveat to highlight. Prefer a missing market quote, otherwise '
                       'highlight the matched seasonal policy reference if present. Output only JSON with one '
                       'key focus whose value is one of the following option identifiers: ' + json.dumps(options))
        obj = json.loads(raw)
        if isinstance(obj, dict) and obj.keys() == {'focus'} and obj['focus'] in options:
            return _record(state, 'review', focus=obj['focus'], review_mode='Gemini')
    except (RuntimeError, TypeError, ValueError, OSError):
        pass
    return _record(state, 'review')


def build_graph(saver=None):
    builder = StateGraph(EvidenceState, context_schema=EvidenceTools)
    stages = [('weather', weather_node), ('market', market_node), ('policy', policy_node), ('reconcile', reconcile)]
    previous = START
    for name, function in stages:
        builder.add_node(name, function)
        builder.add_edge(previous, name)
        previous = name
    builder.add_node('review', review)
    builder.add_conditional_edges('reconcile', review_route, ['review', END])
    builder.add_edge('review', END)
    return builder.compile(checkpointer=saver)


def check_current_sources(crop: str, *, weather=None, market=None, policy=None, complete=None,
                          now: datetime | None = None, checkpoint_db: Path | None = None) -> EvidenceState:
    now = now or datetime.now(timezone.utc)
    if now.utcoffset() is None:
        raise ValueError('Evidence check needs a timezone-aware timestamp.')
    state: EvidenceState = {'run_id': uuid4().hex, 'crop': crop,
                            'checked_at': now.astimezone(timezone.utc).isoformat(), 'trace': []}
    context: EvidenceTools = dict(weather=weather, market=market, policy=policy, complete=complete)
    if checkpoint_db is None:
        return build_graph().invoke(state, context=context)
    with SqliteSaver.from_conn_string(str(checkpoint_db)) as saver:
        return build_graph(saver).invoke(state, {'configurable': {'thread_id': state['run_id']}}, context=context)


def read_checkpoint(path: Path, run_id: str) -> dict:
    with SqliteSaver.from_conn_string(str(path)) as saver:
        return dict(build_graph(saver).get_state({'configurable': {'thread_id': run_id}}).values)
