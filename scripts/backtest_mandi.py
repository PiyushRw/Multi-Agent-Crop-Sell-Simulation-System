"""Backtest daily mandi prices on an AGMARKNET-derived CSV or single-CSV ZIP."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.data.mandi_backtest import MODELS, evaluate, load_observed


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive', type=Path)
    cli.add_argument('--state', default='West Bengal')
    cli.add_argument('--market', default='Bishnupur(Bankura)')
    cli.add_argument('--crop', default='Wheat')
    cli.add_argument('--variety', default='Sonalika')
    cli.add_argument('--grade', default='FAQ')
    cli.add_argument('--models', choices=list(MODELS), nargs='+', default=list(MODELS))
    cli.add_argument('--horizon', type=int, default=14)
    cli.add_argument('--min-train', type=int, default=120)
    cli.add_argument('--holding', type=float, default=20)
    cli.add_argument('--freight', type=float, default=500)
    cli.add_argument('--output', type=Path, required=True)
    args = cli.parse_args()
    if min(args.min_train, args.horizon) < 1 or args.min_train < 28 and {'xgboost','sarima'}.intersection(args.models):
        cli.error('Use at least 28 training days for SARIMA and XGBoost.')
    try:
        labels = {k: getattr(args, k) for k in ('state', 'market', 'crop', 'variety', 'grade')}
        series = load_observed(args.archive, **labels)
        report = evaluate(series, {name: MODELS[name] for name in args.models},
                          min_train=args.min_train, horizon=args.horizon,
                          holding_cost=args.holding, freight=args.freight)
        with args.archive.open('rb') as file:
            digest = hashlib.file_digest(file, 'sha256').hexdigest()
        report['observations'] = {**labels, 'first_day': series.index[0].date().isoformat(),
                                  'last_day': series.index[-1].date().isoformat(),
                                  'observed_days': int(series.notna().sum()), 'source_sha256': digest}
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    except (ValueError, OSError, ImportError) as exc:
        cli.exit(1, f'{exc}\n')
    print(json.dumps({key: value for key, value in report.items() if key != 'holdouts'}, indent=2))


if __name__ == '__main__':
    main()
