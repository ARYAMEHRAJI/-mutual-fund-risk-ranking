import unittest

import numpy as np
import pandas as pd

from backtest_validation import forward_return, metrics_at_date


class BacktestValidationTests(unittest.TestCase):
    def test_forward_return_uses_only_nav_on_or_before_target(self):
        dates = pd.to_datetime(["2024-01-31", "2024-02-29", "2024-03-01"]).to_numpy()
        values = np.array([100.0, 110.0, 999.0])

        result = forward_return(dates, values, pd.Timestamp("2024-01-31"), 1)

        self.assertAlmostEqual(result, 0.10, places=10)

    def test_forward_return_rejects_large_future_nav_jump(self):
        dates = pd.to_datetime(["2024-01-31", "2024-02-15", "2024-02-29"]).to_numpy()
        values = np.array([100.0, 180.0, 181.0])

        result = forward_return(dates, values, pd.Timestamp("2024-01-31"), 1)

        self.assertTrue(np.isnan(result))

    def test_historical_metrics_ignore_nav_after_rebalance_date(self):
        dates = pd.bdate_range("2020-01-01", "2024-01-02")
        values = 100.0 * (1.0005 ** np.arange(len(dates)))
        as_of = pd.Timestamp("2023-12-29")
        past_dates = dates[dates <= as_of]
        past_values = values[:len(past_dates)]

        base = pd.DataFrame({
            "scheme_code": "12345",
            "scheme_name": "Test Fund",
            "date": past_dates,
            "nav": past_values,
        })
        with_future = pd.concat([
            base,
            pd.DataFrame({
                "scheme_code": ["12345"],
                "scheme_name": ["Test Fund"],
                "date": [pd.Timestamp("2024-01-02")],
                "nav": [999999.0],
            }),
        ], ignore_index=True)

        first = metrics_at_date(base, as_of, "Equity - Large Cap")
        second = metrics_at_date(with_future, as_of, "Equity - Large Cap")

        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        self.assertEqual(first["return_1y"], second["return_1y"])
        self.assertEqual(first["return_3y"], second["return_3y"])
        self.assertEqual(first["volatility"], second["volatility"])


if __name__ == "__main__":
    unittest.main()
