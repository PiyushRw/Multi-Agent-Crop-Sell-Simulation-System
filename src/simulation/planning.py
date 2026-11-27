"""Deterministic risk sensitivity and optional two-tranche planning."""
from datetime import date, timedelta
from functools import lru_cache
from itertools import combinations
from math import isfinite

import numpy as np

RISK_WEIGHTS = {'low': 1.0, 'moderate': 0.15, 'high': 0.0}
# Common, antithetic shocks make comparisons reproducible and avoid noise-induced rankings.
_z = np.random.default_rng(341).standard_normal(2048)
_Z = np.concatenate((_z, -_z))
_Z.setflags(write=False)


def simulate_price_risk(price, cost, lower, upper, preference):
    """Illustrative price-only stress test; forecast bounds are not calibrated intervals."""
    spread = (upper - lower) if isfinite(upper) and isfinite(lower) and upper >= lower else price * .2
    sigma = spread / (2 * 1.6448536269514722)
    net = np.maximum(0, price + _Z * sigma) - cost
    p05, p95 = np.quantile(net, [.05, .95])
    standard_deviation = float(net.std())
    return {'p05_usd_per_tonne': float(p05), 'p95_usd_per_tonne': float(p95),
            'std_usd_per_tonne': standard_deviation,
            'utility_usd_per_tonne': price - cost - RISK_WEIGHTS[preference] * standard_deviation,
            'sample_count': len(_Z), 'risk_weight': RISK_WEIGHTS[preference]}


def optimize_two_sales(candidates, tonnes, deadline, minimum_cash_usd, quote):
    """Rank <=2 distinct sale dates on a 1%-of-volume grid; each load gets its own quote.

    Cash is assumed available on estimated arrival; first day of the forecast sale
    month is the assumed dispatch date. This is scenario planning, not a cash guarantee.
    """
    @lru_cache(maxsize=None)
    def build(index, pct):
        sale = candidates[index]
        volume = tonnes * pct / 100
        costs = quote(sale['market'], volume, sale['storage_months'])
        if not costs:
            return None
        date_key = (sale['year'], sale['sell_month'])
        arrival = date(*date_key, 1) + timedelta(days=costs.get('transit_time_days', 0))
        net = (sale['price_usd_per_tonne'] - costs['total_cost_usd_per_tonne']) * volume
        return {**sale, 'tonnes': volume, 'net_usd': net, 'arrival_date': arrival.isoformat(),
                'on_time': (arrival.year, arrival.month) <= deadline,
                'logistics_usd_per_tonne': costs['total_cost_usd_per_tonne']}

    best = None
    dates = [(item['year'], item['sell_month']) for item in candidates]
    for i, j in combinations(range(len(candidates)), 2):
        if dates[i] == dates[j] or min(dates[i], dates[j]) > deadline:
            continue
        for pct in range(1, 100):
            a, b = build(i, pct), build(j, 100-pct)
            if a is None or b is None:
                continue
            cash = sum(item['net_usd'] for item in (a, b) if item['on_time'])
            total = a['net_usd'] + b['net_usd']
            if cash + 1e-8 >= minimum_cash_usd and (best is None or total > best['total_net_usd'] + 1e-8):
                best = {'sales': sorted((a, b), key=lambda x: (x['year'], x['sell_month'])),
                        'cash_by_deadline_usd': cash, 'total_net_usd': total,
                        'deadline': '-'.join(map(str, deadline)), 'minimum_cash_usd': minimum_cash_usd}
    return best
