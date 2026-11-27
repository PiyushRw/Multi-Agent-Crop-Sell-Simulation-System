import unittest
import numpy as np
import pandas as pd


class MandiBacktestTest(unittest.TestCase):
    def test_training_never_contains_held_out_quotes_and_costs_affect_strategy(self):
        from src.data.mandi_backtest import evaluate
        observed = pd.Series(np.arange(40, 52) * 100., index=pd.date_range('2024-01-01', periods=12))
        seen = []
        def shadow(train, steps):
            seen.append(list(train))
            return np.array([3000, 3100, 3200])
        report = evaluate(observed, {'shadow': shadow}, min_train=6, horizon=3, holding_cost=150)
        self.assertEqual(len(seen), 2)
        self.assertEqual(max(seen[0]), 4500)
        self.assertEqual(max(seen[1]), 4800)
        self.assertEqual(report['models']['shadow']['net_policy_lift_per_tonne_inr'], 0)
        self.assertLess(report['models']['shadow']['gross_policy_lift_per_tonne_inr'], 0)

    def test_missing_holdout_is_not_filled(self):
        from src.data.mandi_backtest import evaluate
        observed = pd.Series([400.] * 12, index=pd.date_range('2024-01-01', periods=12))
        observed.iloc[7] = np.nan
        report = evaluate(observed, {'flat': lambda values, steps: np.repeat(values[-1], steps)}, min_train=6, horizon=3)
        self.assertEqual(report['skipped_folds'], 1)
        self.assertEqual(report['fold_count'], 1)
