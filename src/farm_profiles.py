"""Portable, validated scenario profiles. No account or server-side storage required."""
from datetime import date
import json
from math import isfinite

from .query_input import FIELDS, _validate

PROFILE_FIELDS = (*FIELDS, 'sale_strategy', 'cash_deadline', 'minimum_cash_usd')
MAX_BYTES = 4096


def _normalize(inputs: dict) -> dict:
    if not isinstance(inputs, dict) or inputs.keys() != set(PROFILE_FIELDS):
        raise ValueError('Profile must contain exactly the supported scenario fields.')
    normalized = dict(inputs)
    _validate({k: normalized[k] for k in FIELDS})
    if normalized['sale_strategy'] not in ('Single sale', 'Compare split sale'):
        raise ValueError('Invalid sale strategy.')
    deadline = normalized['cash_deadline']
    try:
        deadline = date.fromisoformat(deadline) if isinstance(deadline, str) else deadline
    except ValueError:
        raise ValueError('Use an ISO date for the cash deadline.') from None
    if type(deadline) is not date or not 2020 <= deadline.year <= 2031:
        raise ValueError('Cash deadline is outside the supported year range.')
    normalized['cash_deadline'] = deadline
    cash = normalized['minimum_cash_usd']
    if type(cash) not in (int, float) or not isfinite(cash) or cash < 0:
        raise ValueError('Minimum net cash must be a finite nonnegative value.')
    return normalized


def export_profile(inputs: dict) -> str:
    normalized = _normalize(inputs)
    normalized['cash_deadline'] = normalized['cash_deadline'].isoformat()
    return json.dumps({'version': 1, 'inputs': normalized}, indent=2, allow_nan=False) + '\n'


def import_profile(payload: bytes) -> dict:
    if len(payload) > MAX_BYTES:
        raise ValueError('Profile is larger than 4 KB.')
    try:
        data = json.loads(payload)
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError('Profile is not valid JSON.') from None
    if not isinstance(data, dict) or data.keys() != {'version', 'inputs'} or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('Unsupported profile format.')
    return _normalize(data['inputs'])
