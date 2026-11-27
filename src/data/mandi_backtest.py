"""Rolling-origin evaluation on a single observed mandi product series."""
from collections import defaultdict
from collections.abc import Callable, Mapping
from math import isfinite
from pathlib import Path

import numpy as np
import pandas as pd


COLUMNS = ['STATE', 'Market Name', 'Commodity', 'Variety', 'Grade', 'Modal_Price', 'Price Date']


def load_observed(source: Path, state: str, market: str, crop: str, variety: str, grade: str) -> pd.Series:
    """Return one market/variety/grade's daily median modal price in INR/tonne."""
    df = pd.read_csv(source, usecols=COLUMNS)
    for column, value in zip(COLUMNS[:5], (state, market, crop, variety, grade)):
        df = df[df[column].astype('string').str.strip().str.casefold().eq(value.strip().casefold())]
    df = df.assign(day=pd.to_datetime(df['Price Date'], format='mixed', errors='coerce'),
                   inr_per_tonne=pd.to_numeric(df['Modal_Price'], errors='coerce') * 10)
    df = df[df['day'].notna() & np.isfinite(df['inr_per_tonne']) & df['inr_per_tonne'].gt(0)]
    if df.empty:
        raise ValueError('No valid quotes for this state, market, crop, variety, and grade.')
    return df.groupby('day')['inr_per_tonne'].median().sort_index().asfreq('D')


def last_price(train, steps):
    return np.repeat(train[-1], steps)


def seasonal_naive(train, steps):
    return np.resize(train[-7:], steps)


def sarima(train, steps):
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    model = SARIMAX(np.log(train), order=(1, 1, 0), seasonal_order=(1, 0, 0, 7),
                    enforce_stationarity=False, enforce_invertibility=False)
    result = model.fit(disp=False, maxiter=150)
    if not result.mle_retvals.get('converged', False):
        raise ValueError('SARIMA did not converge on a training fold.')
    return np.exp(result.forecast(steps))


def gradient_boosted(train, steps):
    from xgboost import XGBRegressor
    lags = (1, 2, 7, 14)
    def features(y):
        return [*(y[-lag] for lag in lags), np.mean(y[-7:])]
    model = XGBRegressor(n_estimators=120, max_depth=3, learning_rate=.05, n_jobs=1,
                         random_state=42, objective='reg:squarederror')
    model.fit(np.array([features(train[:i]) for i in range(max(lags), len(train))]), train[max(lags):])
    values = list(train)
    for _ in range(steps):
        values.append(float(model.predict(np.asarray([features(values)]))[0]))
    return np.array(values[-steps:])


MODELS = {'last_price': last_price, 'weekly_naive': seasonal_naive,
          'sarima': sarima, 'xgboost': gradient_boosted}


def evaluate(series: pd.Series, models: Mapping[str, Callable], *, min_train=120, horizon=14,
             holding_cost=20.0, freight=500.0) -> dict:
    """Use non-overlapping holdouts; charge fixed freight and daily holding in INR/t."""
    if len(series) < min_train + horizon or min_train < 2 or horizon < 1:
        raise ValueError('Not enough daily data for the requested training and holdout lengths.')
    if any(not isfinite(x) or x < 0 for x in (holding_cost, freight)):
        raise ValueError('Modeled costs must be finite and nonnegative.')
    totals = {name: defaultdict(list) for name in models}
    costs = freight + holding_cost * np.arange(horizon)
    skipped = 0
    forecasts = []
    for cutoff in range(min_train, len(series) - horizon + 1, horizon):
        train = series.iloc[:cutoff].ffill().dropna().to_numpy(dtype=float)
        actual = series.iloc[cutoff:cutoff+horizon].to_numpy(dtype=float)
        if len(train) < min_train or not np.isfinite(actual).all():
            skipped += 1
            continue
        row = {'holdout_starts': series.index[cutoff].date().isoformat(),
               'holdout_ends': series.index[cutoff + horizon - 1].date().isoformat(),
               'immediate_sale_net_inr_per_tonne': float(actual[0] - freight), 'models': {}}
        for name, fit in models.items():
            predicted = np.asarray(fit(train.copy(), horizon), dtype=float)
            if predicted.shape != actual.shape or not np.isfinite(predicted).all() or (predicted <= 0).any():
                raise ValueError(f'{name} did not produce valid positive forecasts.')
            total = totals[name]
            errors = predicted - actual
            total['absolute'].extend(abs(errors))
            total['squared'].extend(errors**2)
            gross = int(np.argmax(predicted))
            net = int(np.argmax(predicted - costs))
            baseline = actual[0] - costs[0]
            total['gross_lift'].append(actual[gross] - costs[gross] - baseline)
            total['net_lift'].append(actual[net] - costs[net] - baseline)
            row['models'][name] = {'gross_sale_day_offset': gross, 'net_sale_day_offset': net,
                                   'net_policy_outcome_inr_per_tonne': float(actual[net] - costs[net])}
        forecasts.append(row)
    if not forecasts:
        raise ValueError('No complete observed holdouts; adjust the market or the horizon.')
    summary = {name: {'mae_inr_per_tonne': float(np.mean(v['absolute'])),
                      'rmse_inr_per_tonne': float(np.sqrt(np.mean(v['squared']))),
                      'gross_policy_lift_per_tonne_inr': float(np.mean(v['gross_lift'])),
                      'net_policy_lift_per_tonne_inr': float(np.mean(v['net_lift'])),
                      'worst_net_lift_per_tonne_inr': float(min(v['net_lift']))} for name, v in totals.items()}
    return {'fold_count': len(forecasts), 'skipped_folds': skipped, 'models': summary, 'holdouts': forecasts,
            'assumptions': {'freight_inr_per_tonne': freight, 'holding_inr_per_tonne_per_day': holding_cost,
                            'horizon_days': horizon, 'minimum_training_days': min_train}}
