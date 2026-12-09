# -*- coding: utf-8 -*-
# ============================================================
# نقش این فایل: آزمون صحت بازآزمایی تاریخی و جلوگیری از استفاده ناخواسته از داده‌های آینده
# بالای هر تابع و کلاس، توضیح فارسی درباره مسئولیت آن آمده است.
# اولویت در اصلاح این فایل، حفظ رفتار و نتیجه محاسبات فعلی است.
# ============================================================

import unittest

import numpy as np
import pandas as pd

from backtest_validation import forward_return, metrics_at_date, محاسبه_عملکرد_سبد


# توضیح: این کلاس، آزمون‌ها یا داده‌های مرتبط را در یک مجموعه نگه می‌دارد.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
class BacktestValidationTests(unittest.TestCase):
    # توضیح: این آزمون بررسی می‌کند که رفتار «forward return uses only nav on or before target» مطابق انتظار باشد.
    # نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
    def test_forward_return_uses_only_nav_on_or_before_target(self):
        dates = pd.to_datetime(["2024-01-31", "2024-02-29", "2024-03-01"]).to_numpy()
        values = np.array([100.0, 110.0, 999.0])

        result = forward_return(dates, values, pd.Timestamp("2024-01-31"), 1)

        self.assertAlmostEqual(result, 0.10, places=10)

    # توضیح: این آزمون بررسی می‌کند که رفتار «forward return rejects large future nav jump» مطابق انتظار باشد.
    # نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
    def test_forward_return_rejects_large_future_nav_jump(self):
        dates = pd.to_datetime(["2024-01-31", "2024-02-15", "2024-02-29"]).to_numpy()
        values = np.array([100.0, 180.0, 181.0])

        result = forward_return(dates, values, pd.Timestamp("2024-01-31"), 1)

        self.assertTrue(np.isnan(result))

    # توضیح: این آزمون بررسی می‌کند که رفتار «historical metrics ignore nav after rebalance date» مطابق انتظار باشد.
    # نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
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


    # توضیح: این آزمون بررسی می‌کند که رفتار «portfolio return uses common nav dates and ignores future after horizon» مطابق انتظار باشد.
    # نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
    def test_portfolio_return_uses_common_nav_dates_and_ignores_future_after_horizon(self):
        dates = pd.to_datetime([
            "2024-01-31", "2024-02-29", "2024-03-31", "2024-04-30"
        ])
        histories = {
            "A": pd.DataFrame({
                "scheme_code": "A", "date": dates,
                "nav": [100.0, 110.0, 120.0, 5000.0],
            }),
            "B": pd.DataFrame({
                "scheme_code": "B", "date": dates,
                "nav": [100.0, 90.0, 100.0, 5000.0],
            }),
        }
        portfolio = pd.DataFrame({
            "scheme_code": ["A", "B"],
            "portfolio_weight": [50.0, 50.0],
        })

        result = محاسبه_عملکرد_سبد(
            histories, portfolio, pd.Timestamp("2024-01-31"), 2,
            حداقل_روز_مشترک=2,
        )

        self.assertIsNotNone(result)
        self.assertAlmostEqual(result["portfolio_return"], 0.10, places=10)
        self.assertAlmostEqual(result["portfolio_max_drawdown"], 0.0, places=10)
        self.assertEqual(result["common_days"], 2)

    # توضیح: این آزمون بررسی می‌کند که رفتار «portfolio rejects suspicious future nav jump» مطابق انتظار باشد.
    # نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
    def test_portfolio_rejects_suspicious_future_nav_jump(self):
        dates = pd.to_datetime([
            "2024-01-31", "2024-02-29", "2024-03-31"
        ])
        histories = {
            "A": pd.DataFrame({
                "scheme_code": "A", "date": dates,
                "nav": [100.0, 110.0, 120.0],
            }),
            "B": pd.DataFrame({
                "scheme_code": "B", "date": dates,
                "nav": [100.0, 180.0, 181.0],
            }),
        }
        portfolio = pd.DataFrame({
            "scheme_code": ["A", "B"],
            "portfolio_weight": [50.0, 50.0],
        })

        result = محاسبه_عملکرد_سبد(
            histories, portfolio, pd.Timestamp("2024-01-31"), 2,
            حداقل_روز_مشترک=2,
        )

        self.assertIsNone(result)



if __name__ == "__main__":
    unittest.main()
