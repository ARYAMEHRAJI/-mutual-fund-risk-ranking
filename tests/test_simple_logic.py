# -*- coding: utf-8 -*-
# ============================================================
# نقش این فایل: آزمون منطق رتبه‌بندی، امتیازدهی، تنوع سبد، محاسبات و پایگاه داده
# توضیحات هر آزمون هدف بررسی‌شده را به زبان ساده بیان می‌کند.
# این فایل فقط آزمون است؛ تغییر در آن نباید انتظار یا منطق اصلی برنامه را ناخواسته عوض کند.
# ============================================================

import os
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

import simple_data
import simple_database
from simple_metrics import بازدهی_در_بازه, محاسبه_شاخص_ها, تبدیل_پاسخ_آلفا_بتا
from simple_ranking import رتبه_بندی, تعدیل_نوع_دارایی, دسته_دارایی, صنعت_صندوق, انتخاب_صندوق_های_متنوع, محاسبه_وزن_سبد, محاسبه_امتیاز_مقایسه
from simple_validation import دلیل_تحلیل_نشدن
import daily_update


# آزمون‌های رتبه‌بندی، امتیازدهی، انتخاب متنوع صندوق‌ها و تعیین وزن سبد را در بر می‌گیرد.
class TestFundRanking(unittest.TestCase):
    # بررسی می‌کند صندوقی که هم طلا و هم نقره دارد، فقط نقره یا طلا شناخته نشود.
    def test_gold_and_silver_fund_gets_a_mixed_category(self):
        group = simple_data.پیدا_کردن_گروه(
            "Silver Fund",
            "Edelweiss Gold and Silver ETF FOF - Direct Plan - Growth"
        )
        self.assertEqual(group, "Other - Gold & Silver")
        self.assertEqual(دسته_دارایی(group), "alternative")
        self.assertFalse(simple_data.تشخیص_ETF(
            "Edelweiss Gold and Silver ETF FOF - Direct Plan - Growth"
        ))

    # امتیاز صندوق ترکیبی باید میانگین امتیازهای طلا و نقره باشد.
    def test_gold_and_silver_adjustment_uses_both_assets(self):
        self.assertEqual(
            تعدیل_نوع_دارایی("Other - Gold & Silver", "Growth"),
            5.5
        )
        self.assertEqual(
            تعدیل_نوع_دارایی("Other - Gold & Silver", "Aggressive"),
            6.0
        )

    # داده نمونه صندوق‌ها را برای آزمون رتبه‌بندی و مقایسه پروفایل‌ها آماده می‌کند.
    def make_data(self):
        rows = []
        for group in ["Debt - Liquid", "Equity - Large Cap"]:
            for i in range(4):
                rows.append({
                    "scheme_code": group + str(i),
                    "scheme_name": "Fund " + str(i),
                    "fund_group": group,
                    "return_1w": 0.01 + i * 0.001,
                    "return_1m": 0.02 + i * 0.002,
                    "return_3m": 0.04 + i * 0.003,
                    "return_6m": 0.06 + i * 0.004,
                    "return_1y": 0.10 + i * 0.01,
                    "return_3y": 0.30 + i * 0.02,
                    "volatility": 0.20 - i * 0.01,
                    "max_drawdown": -0.30 + i * 0.02,
                    "sharpe": 0.5 + i * 0.1,
                    "sortino": 0.7 + i * 0.1,
                    "metrics_as_of": "2026-11-27"
                })
        return pd.DataFrame(rows)

    # بررسی می‌کند که در مقایسه دو صندوق، صندوق کم‌نوسان امتیاز بیشتری بگیرد.
    def test_comparison_gives_higher_score_to_lower_volatility(self):
        data = pd.DataFrame({
            "scheme_name": ["کم‌نوسان", "پرنوسان"],
            "return_1y": [0.10, 0.10],
            "return_3y": [0.30, 0.30],
            "volatility": [0.10, 0.20],
            "max_drawdown": [-0.10, -0.10],
            "sharpe": [1.0, 1.0],
            "sortino": [1.2, 1.2],
        })
        result = محاسبه_امتیاز_مقایسه(data)
        self.assertGreater(result.loc[0, "comparison_score"], result.loc[1, "comparison_score"])

    # بررسی می‌کند که محاسبه امتیاز مقایسه به حداقل سه شاخص معتبر نیاز داشته باشد.
    def test_comparison_needs_three_valid_metrics(self):
        data = pd.DataFrame({
            "return_1y": [0.10, None],
            "return_3y": [None, None],
            "volatility": [0.10, None],
        })
        result = محاسبه_امتیاز_مقایسه(data)
        self.assertEqual(result.loc[0, "comparison_coverage"], 2)
        self.assertTrue(pd.isna(result.loc[0, "comparison_score"]))
        self.assertEqual(result.loc[1, "comparison_coverage"], 0)

    # بررسی می‌کند که پروفایل محافظه‌کار به صندوق‌های بدهی و پروفایل ریسک‌پذیر به سهام تمایل بیشتری داشته باشد.
    def test_conservative_prefers_debt_and_aggressive_prefers_equity(self):
        result = رتبه_بندی(self.make_data())
        debt = result[result["fund_group"].str.startswith("Debt")].iloc[0]
        equity = result[result["fund_group"].str.startswith("Equity")].iloc[0]
        self.assertGreater(debt["Conservative_score"], equity["Conservative_score"])
        self.assertGreater(equity["Aggressive_score"], debt["Aggressive_score"])

    # بررسی می‌کند که صندوق‌های مختلط پرریسک در پروفایل محافظه‌کار امتیاز کمتری بگیرند.
    def test_conservative_profile_penalizes_aggressive_hybrid(self):
        self.assertGreater(
            تعدیل_نوع_دارایی("Hybrid - Conservative", "Conservative"),
            تعدیل_نوع_دارایی("Hybrid - Aggressive", "Conservative")
        )

    # بررسی می‌کند که صندوق‌های دارای ریسک اعتباری در پروفایل محافظه‌کار جریمه شوند.
    def test_conservative_profile_penalizes_credit_risk_funds(self):
        self.assertLess(
            تعدیل_نوع_دارایی("Debt - Credit Risk", "Conservative"),
            تعدیل_نوع_دارایی("Debt - Corporate Bond", "Conservative")
        )

    # بررسی می‌کند که صندوق‌های ریسک اعتباری از انتخاب نهایی پروفایل محافظه‌کار حذف شوند.
    def test_conservative_profile_excludes_credit_risk_funds(self):
        data = pd.DataFrame([
            {"scheme_code": "1", "scheme_name": "Credit Risk Fund",
             "fund_group": "Debt - Credit Risk", "score": 100},
            {"scheme_code": "2", "scheme_name": "Corporate Bond Fund",
             "fund_group": "Debt - Corporate Bond", "score": 90},
            {"scheme_code": "3", "scheme_name": "Liquid Fund",
             "fund_group": "Debt - Liquid", "score": 80},
            {"scheme_code": "4", "scheme_name": "Balanced Hybrid Fund",
             "fund_group": "Hybrid - Balanced", "score": 70},
            {"scheme_code": "5", "scheme_name": "Dynamic Allocation Fund",
             "fund_group": "Hybrid - Dynamic Allocation", "score": 60},
            {"scheme_code": "6", "scheme_name": "Large Cap Fund",
             "fund_group": "Equity - Large Cap", "score": 50},
            {"scheme_code": "7", "scheme_name": "Gold ETF",
             "fund_group": "Other - Gold", "score": 40},
        ])
        conservative = انتخاب_صندوق_های_متنوع(
            data, "score", تعداد=5, پروفایل="Conservative"
        )
        moderate = انتخاب_صندوق_های_متنوع(
            data, "score", تعداد=5, پروفایل="Moderate"
        )
        self.assertEqual(len(conservative), 5)
        self.assertNotIn("1", conservative["scheme_code"].tolist())
        self.assertIn("1", moderate["scheme_code"].tolist())

    # بررسی می‌کند که برای صندوق‌های دارای آلفا و بتای معتبر، درخواست تکراری ارسال نشود.
    def test_alpha_beta_cache_only_requests_missing_funds(self):
        now = pd.Timestamp("2026-12-01T12:00:00Z")
        previous = {
            "updated_at_utc": now.isoformat(),
            "results": [{
                "scheme_code": "101", "alpha": 0.12, "beta": 0.85,
                "alpha_beta_as_of": "2026-11-30",
                "alpha_beta_source": "Charlie Alpha API"
            }]
        }
        missing = pd.DataFrame([{
            "scheme_code": "202", "alpha": np.nan, "beta": np.nan,
            "alpha_beta_error": "آلفا در پاسخ افق 3Y موجود نیست"
        }])
        with patch("daily_update.دریافت_آلفا_بتا_از_سرویس", return_value=missing) as api:
            result, refreshed_at, requested = daily_update.دریافت_آلفا_بتا_با_حافظه(
                ["101", "202"], previous, now
            )
        api.assert_called_once_with(["202"], افق="3Y")
        self.assertEqual(requested, 1)
        self.assertAlmostEqual(result.loc[0, "alpha"], 0.12)
        self.assertAlmostEqual(result.loc[0, "beta"], 0.85)
        self.assertEqual(refreshed_at, now.isoformat())
        self.assertNotIn("metrics_as_of", result.columns)

    # بررسی می‌کند که در صورت قدیمی بودن حافظه آلفا و بتا، اطلاعات همه صندوق‌ها دوباره دریافت شود.
    def test_stale_alpha_beta_cache_refreshes_all_funds(self):
        now = pd.Timestamp("2026-12-01T12:00:00Z")
        old_time = (now - pd.Timedelta(days=10)).isoformat()
        previous = {
            "alpha_beta_updated_at": old_time,
            "results": [{
                "scheme_code": "101", "alpha": 0.12, "beta": 0.85,
                "alpha_beta_as_of": "2026-11-20"
            }]
        }
        failed = pd.DataFrame([
            {"scheme_code": code, "alpha": np.nan, "beta": np.nan,
             "alpha_beta_error": "خطای موقت سرویس"}
            for code in ["101", "202"]
        ])
        with patch("daily_update.دریافت_آلفا_بتا_از_سرویس", return_value=failed) as api:
            result, refreshed_at, requested = daily_update.دریافت_آلفا_بتا_با_حافظه(
                ["101", "202"], previous, now
            )
        api.assert_called_once_with(["101", "202"], افق="3Y")
        self.assertEqual(requested, 2)
        self.assertAlmostEqual(result.loc[0, "alpha"], 0.12)
        self.assertAlmostEqual(result.loc[0, "beta"], 0.85)
        self.assertEqual(refreshed_at, now.isoformat())


    # بررسی می‌کند که علت تحلیل نشدن صندوق دارای NAV مشکوک درست گزارش شود.
    def test_unanalyzed_reason_identifies_suspicious_nav(self):
        report = {
            "suspicious_jump_scheme_codes": ["123"],
            "suspicious_jump_reasons": {"123": "جهش روزانه NAV بیش از ۵۰٪"}
        }
        reason = دلیل_تحلیل_نشدن("123", report, {"123", "456"})
        self.assertIn("۵۰٪", reason)

    # بررسی می‌کند که کمبود سابقه اطلاعات از سایر علت‌های تحلیل نشدن تفکیک شود.
    def test_unanalyzed_reason_distinguishes_insufficient_history(self):
        reason = دلیل_تحلیل_نشدن("456", {}, {"456"})
        self.assertIn("سه‌ساله", reason)

    # بررسی می‌کند که امتیاز صندوق‌ها در گروه‌های کوچک بیش از حد به رتبه‌های انتهایی کشیده نشود.
    def test_small_group_scores_stay_near_middle(self):
        data = self.make_data().query("fund_group == 'Debt - Liquid'").head(2)
        result = رتبه_بندی(data)
        self.assertLess(result["return_score"].max(), 60)

    # بررسی می‌کند که صندوق فاقد بازدهی بلندمدت معتبر وارد رتبه‌بندی نشود.
    def test_missing_long_term_return_is_not_ranked(self):
        data = self.make_data()
        data.loc[0, "return_3y"] = np.nan
        result = رتبه_بندی(data)
        missing = result[result["scheme_code"] == "Debt - Liquid0"].iloc[0]
        self.assertFalse(bool(missing["eligible_for_ranking"]))
        self.assertTrue(pd.isna(missing["Conservative_rank"]))



    # بررسی می‌کند که پیشنهادهای هر چهار پروفایل از تنوع کافی برخوردار باشند.
    def test_diversified_recommendations_for_all_profiles(self):
        rows = []
        groups = [
            ("Debt - Liquid", "Liquid Fund"),
            ("Debt - Corporate Bond", "Corporate Bond Fund"),
            ("Hybrid - Balanced", "Balanced Hybrid Fund"),
            ("Hybrid - Dynamic Allocation", "Balanced Advantage Fund"),
            ("Equity - Large Cap", "Large Cap Fund"),
            ("Equity - Flexi Cap", "Flexi Cap Fund"),
            ("Equity - Sectoral", "Healthcare Sectoral Fund"),
            ("Equity - Thematic", "Healthcare Pharma Thematic Fund"),
            ("Other - Gold", "Gold ETF"),
            ("Other - Silver", "Silver ETF"),
        ]
        for i, (group, name) in enumerate(groups):
            rows.append({
                "scheme_code": str(i), "scheme_name": name,
                "fund_group": group, "score": 95 - i
            })
        data = pd.DataFrame(rows)

        for profile in ["Conservative", "Moderate", "Growth", "Aggressive"]:
            selected = انتخاب_صندوق_های_متنوع(
                data, "score", تعداد=5, حداکثر_از_هر_گروه=1, پروفایل=profile
            )
            self.assertEqual(len(selected), 5)
            self.assertLessEqual(selected["fund_group"].value_counts().max(), 1)
            sector_count = selected["fund_group"].isin(
                ["Equity - Sectoral", "Equity - Thematic"]
            ).sum()
            self.assertLessEqual(sector_count, 1)
            if profile in ["Conservative", "Moderate"]:
                self.assertEqual(sector_count, 0)
            self.assertLessEqual(
                selected["fund_group"].apply(
                    lambda g: "debt" if g.startswith("Debt") or g == "Other - Debt Index"
                    else "hybrid" if g.startswith("Hybrid")
                    else "equity" if g.startswith("Equity") or g == "Other - Index"
                    else "alternative"
                ).value_counts().max(),
                3
            )

    # بررسی می‌کند که تمرکز بیش از حد سبد روی گروه سلامت محدود شود.
    def test_healthcare_concentration_is_limited(self):
        data = pd.DataFrame([
            {"scheme_code": "1", "scheme_name": "Healthcare Fund A", "fund_group": "Equity - Sectoral", "score": 99},
            {"scheme_code": "2", "scheme_name": "Pharma Healthcare Fund B", "fund_group": "Equity - Thematic", "score": 98},
            {"scheme_code": "3", "scheme_name": "Large Cap Fund", "fund_group": "Equity - Large Cap", "score": 97},
            {"scheme_code": "4", "scheme_name": "Liquid Fund", "fund_group": "Debt - Liquid", "score": 96},
            {"scheme_code": "5", "scheme_name": "Balanced Hybrid Fund", "fund_group": "Hybrid - Balanced", "score": 95},
            {"scheme_code": "6", "scheme_name": "Gold Fund", "fund_group": "Other - Gold", "score": 94},
            {"scheme_code": "7", "scheme_name": "Edelweiss MSCI India Domestic & World Healthcare 45 Index Fund", "fund_group": "Other - Index", "score": 100},
        ])
        selected = انتخاب_صندوق_های_متنوع(data, "score", تعداد=5, پروفایل="Moderate")
        self.assertFalse({"1", "2", "7"}.intersection(set(selected["scheme_code"])))


    # بررسی می‌کند که مجموع وزن‌های هر چهار پروفایل برابر ۱۰۰ درصد باشد.
    def test_portfolio_weights_sum_to_100_for_all_profiles(self):
        data = pd.DataFrame([
            {"scheme_name": "Debt A", "fund_group": "Debt - Liquid"},
            {"scheme_name": "Debt B", "fund_group": "Other - Debt Index"},
            {"scheme_name": "Hybrid A", "fund_group": "Hybrid - Balanced"},
            {"scheme_name": "Equity A", "fund_group": "Equity - Large Cap"},
            {"scheme_name": "Equity B", "fund_group": "Other - Index"},
            {"scheme_name": "Gold", "fund_group": "Other - Gold"}
        ])
        for profile in ["Conservative", "Moderate", "Growth", "Aggressive"]:
            result = محاسبه_وزن_سبد(data, profile)
            self.assertAlmostEqual(result["portfolio_weight"].sum(), 100.0, places=1)
            self.assertTrue((result["portfolio_weight"] >= 0).all())

    # بررسی می‌کند که در یک گروه دارایی، صندوق کم‌نوسان‌تر وزن بیشتری بگیرد.
    def test_lower_volatility_gets_higher_weight_within_same_asset_group(self):
        data = pd.DataFrame([
            {"scheme_name": "Low volatility equity", "fund_group": "Equity - Large Cap", "volatility": 0.10},
            {"scheme_name": "Medium volatility equity", "fund_group": "Equity - Flexi Cap", "volatility": 0.20},
            {"scheme_name": "High volatility equity", "fund_group": "Equity - Mid Cap", "volatility": 0.30},
            {"scheme_name": "Gold", "fund_group": "Other - Gold", "volatility": 0.15}
        ])
        result = محاسبه_وزن_سبد(data, "Growth")
        self.assertGreater(result.loc[0, "portfolio_weight"], result.loc[1, "portfolio_weight"])
        self.assertLessEqual(result["portfolio_weight"].max(), 40.0)
        self.assertAlmostEqual(result["portfolio_weight"].sum(), 100.0, places=1)

    # بررسی می‌کند که در نبود اطلاعات نوسان، وزن صندوق‌های همان گروه به‌صورت برابر تعیین شود.
    def test_missing_volatility_uses_equal_weights_within_group(self):
        data = pd.DataFrame([
            {"scheme_name": "Equity A", "fund_group": "Equity - Large Cap", "volatility": 0.10},
            {"scheme_name": "Equity B", "fund_group": "Equity - Flexi Cap", "volatility": np.nan},
            {"scheme_name": "Gold", "fund_group": "Other - Gold", "volatility": 0.15}
        ])
        result = محاسبه_وزن_سبد(data, "Growth")
        self.assertAlmostEqual(
            result.loc[0, "portfolio_weight"],
            result.loc[1, "portfolio_weight"],
            places=1
        )
        self.assertAlmostEqual(result["portfolio_weight"].sum(), 100.0, places=1)

    # بررسی می‌کند که وزن هر صندوق از ۴۰ درصد بیشتر نشود و سهم گروه تا حد امکان حفظ شود.
    def test_portfolio_weight_cap_is_40_and_preserves_group_total_when_possible(self):
        data = pd.DataFrame([
            {"scheme_name": "Debt A", "fund_group": "Debt - Liquid", "volatility": 0.20},
            {"scheme_name": "Debt B", "fund_group": "Debt - Corporate Bond", "volatility": 0.10},
            {"scheme_name": "Debt C", "fund_group": "Other - Debt Index", "volatility": 0.01},
            {"scheme_name": "Hybrid A", "fund_group": "Hybrid - Balanced", "volatility": 0.15},
            {"scheme_name": "Hybrid B", "fund_group": "Hybrid - Conservative", "volatility": 0.18}
        ])
        result = محاسبه_وزن_سبد(data, "Conservative")
        self.assertLessEqual(result["portfolio_weight"].max(), 40.0)
        self.assertAlmostEqual(result["portfolio_weight"].sum(), 100.0, places=1)
        debt_total = result.loc[
            result["fund_group"].str.startswith("Debt") |
            (result["fund_group"] == "Other - Debt Index"),
            "portfolio_weight"
        ].sum()
        self.assertAlmostEqual(debt_total, 65.0, places=1)

    # بررسی می‌کند که در نبود یک نوع دارایی، وزن آن میان دارایی‌های موجود بازتوزیع شود.
    def test_missing_asset_types_are_redistributed(self):
        data = pd.DataFrame([
            {"scheme_name": "Equity A", "fund_group": "Equity - Large Cap"},
            {"scheme_name": "Equity B", "fund_group": "Other - Index"},
            {"scheme_name": "Gold", "fund_group": "Other - Gold"}
        ])
        result = محاسبه_وزن_سبد(data, "Growth")
        self.assertAlmostEqual(result["portfolio_weight"].sum(), 100.0, places=1)
        self.assertGreater(result.loc[2, "portfolio_weight"], 0)
        self.assertAlmostEqual(
            result.loc[0, "portfolio_weight"],
            result.loc[1, "portfolio_weight"],
            places=1
        )


    # بررسی می‌کند که حتی در انتخاب جایگزین نهایی، بیش از دو صندوق از یک گروه انتخاب نشود.
    def test_final_fallback_never_selects_more_than_two_from_one_group(self):
        data = pd.DataFrame({
            "scheme_code": ["1", "2", "3", "4", "5", "6"],
            "fund_group": ["A", "A", "A", "B", "C", "D"],
            "Growth_score": [99, 98, 97, 96, 95, 94],
        })
        selected = انتخاب_صندوق_های_متنوع(
            data, "Growth_score", تعداد=5,
            حداکثر_از_هر_گروه=1, پروفایل="Growth"
        )
        self.assertEqual(len(selected), 5)
        self.assertLessEqual(selected["fund_group"].value_counts().max(), 2)


# آزمون‌های محاسبه شاخص‌ها، دسته‌بندی صندوق‌ها، فیلتر داده و پردازش آلفا و بتا را در بر می‌گیرد.
class TestFundData(unittest.TestCase):
    # بررسی می‌کند که تاریخ واقعی NAV هر صندوق جدا از تاریخ مرجع مشترک ثبت شود.
    def test_records_actual_nav_date_separately_from_common_reference_date(self):
        today = pd.Timestamp.now(tz="Asia/Kolkata").normalize().tz_localize(None)
        dates = pd.date_range(end=today, periods=1100, freq="D")
        rows = []
        for date in dates:
            rows.append({
                "scheme_code": "101", "scheme_name": "Fund A",
                "date": date, "nav": 100 + (date - dates[0]).days * 0.01
            })
        for date in dates[:-2]:
            rows.append({
                "scheme_code": "202", "scheme_name": "Fund B",
                "date": date, "nav": 100 + (date - dates[0]).days * 0.01
            })
        result = محاسبه_شاخص_ها(pd.DataFrame(rows))
        fund_a = result[result["scheme_code"] == "101"].iloc[0]
        fund_b = result[result["scheme_code"] == "202"].iloc[0]
        self.assertEqual(fund_a["metrics_as_of"], today.strftime("%Y-%m-%d"))
        self.assertEqual(fund_b["metrics_as_of"], today.strftime("%Y-%m-%d"))
        self.assertEqual(fund_b["nav_as_of"], (today - pd.Timedelta(days=2)).strftime("%Y-%m-%d"))
        self.assertEqual(int(fund_b["nav_lag_days"]), 2)

    # بررسی می‌کند که دسته‌بندی صندوق‌ها بر اساس نام گروه، دقیق و بدون تطبیق اشتباه انجام شود.
    def test_category_matching_is_exact(self):
        self.assertEqual(
            simple_data.پیدا_کردن_گروه("Large Cap Fund"),
            "Equity - Large Cap"
        )
        self.assertEqual(
            simple_data.پیدا_کردن_گروه("Large & Mid Cap Fund"),
            "Equity - Large & Mid Cap"
        )
        self.assertEqual(
            simple_data.پیدا_کردن_گروه("Value Fund"),
            "Equity - Value"
        )
        self.assertEqual(
            simple_data.پیدا_کردن_گروه("Contra Fund"),
            "Equity - Contra"
        )
        self.assertEqual(
            simple_data.پیدا_کردن_گروه("ELSS Fund"),
            "Equity - ELSS"
        )
        self.assertEqual(
            simple_data.پیدا_کردن_گروه("Dividend Yield Fund"),
            "Equity - Dividend Yield"
        )
        self.assertEqual(
            simple_data.پیدا_کردن_گروه("Liquid Fund"),
            "Debt - Liquid"
        )
        self.assertEqual(
            simple_data.پیدا_کردن_گروه("Balanced Hybrid Fund"),
            "Hybrid - Balanced"
        )
        self.assertEqual(
            simple_data.پیدا_کردن_گروه(
                "Index Funds",
                "Nippon India Nifty AAA CPSE Bond Plus SDL Index Fund"
            ),
            "Other - Debt Index"
        )
        self.assertTrue(simple_data.تشخیص_ETF("Nippon India Nifty Pharma ETF"))
        self.assertFalse(simple_data.تشخیص_ETF("Mirae Asset NYSE FANG ETF Fund of Fund"))

    # بررسی می‌کند که فقط صندوق‌های فعال، قابل پشتیبانی، از نوع مستقیم، رشد و باز باقی بمانند.
    def test_fund_filters_keep_only_supported_open_direct_growth_schemes(self):
        data = pd.DataFrame([
            {
                "scheme_code": "1", "scheme_name": "Large fund",
                "is_active": True, "scheme_plan": "Direct",
                "scheme_option": "Growth", "scheme_type": "Open Ended Schemes",
                "first_date": "2020-01-01", "scheme_sub_category": "Large Cap Fund"
            },
            {
                "scheme_code": "2", "scheme_name": "Large and Mid fund",
                "is_active": True, "scheme_plan": "Direct",
                "scheme_option": "Growth", "scheme_type": "Open Ended Schemes",
                "first_date": "2020-01-01", "scheme_sub_category": "Large & Mid Cap Fund"
            },
            {
                "scheme_code": "3", "scheme_name": "Liquid fund",
                "is_active": True, "scheme_plan": "Direct",
                "scheme_option": "Growth", "scheme_type": "Open Ended Schemes",
                "first_date": "2020-01-01", "scheme_sub_category": "Liquid Fund"
            },
            {
                "scheme_code": "4", "scheme_name": "Inactive fund",
                "is_active": False, "scheme_plan": "Direct",
                "scheme_option": "Growth", "scheme_type": "Open Ended Schemes",
                "first_date": "2020-01-01", "scheme_sub_category": "Liquid Fund"
            }
        ])
        selected = simple_data.انتخاب_صندوق_ها(data)
        self.assertEqual(set(selected["scheme_code"]), {"1", "2", "3"})
        self.assertEqual(
            selected.set_index("scheme_code").loc["2", "fund_group"],
            "Equity - Large & Mid Cap"
        )
        self.assertEqual(
            selected.set_index("scheme_code").loc["3", "fund_group"],
            "Debt - Liquid"
        )

    # بررسی می‌کند که برای صندوق بدون ریسک و نوسان، نسبت شارپ و سورتینو خالی بماند.
    def test_zero_risk_keeps_sharpe_and_sortino_empty(self):
        today = pd.Timestamp.now(tz="Asia/Kolkata").normalize().tz_localize(None)
        dates = pd.date_range(end=today, periods=1100, freq="D")
        data = pd.DataFrame({
            "scheme_code": "901",
            "scheme_name": "Flat Fund",
            "date": dates,
            "nav": 100.0
        })
        result = محاسبه_شاخص_ها(data)
        self.assertEqual(len(result), 1)
        self.assertTrue(pd.isna(result.loc[0, "sharpe"]))
        self.assertTrue(pd.isna(result.loc[0, "sortino"]))

    # بررسی می‌کند که بازدهی یک‌ساله و سه‌ساله و نوسان از تاریخچه روزانه NAV محاسبه شوند.
    def test_metrics_calculate_three_year_returns_from_daily_nav(self):
        dates = pd.date_range("2023-11-27", "2026-11-27", freq="B")
        nav = 100 * (1.0005 ** np.arange(len(dates)))
        data = pd.DataFrame({
            "scheme_code": "900",
            "scheme_name": "Sample Fund",
            "date": dates,
            "nav": nav
        })
        result = محاسبه_شاخص_ها(data)
        self.assertEqual(len(result), 1)
        self.assertTrue(pd.notna(result.loc[0, "return_1y"]))
        self.assertTrue(pd.notna(result.loc[0, "return_3y"]))
        self.assertGreater(result.loc[0, "volatility"], 0)

    # بررسی می‌کند که محاسبه بازدهی فقط از تاریخ‌های نزدیک به بازه هدف استفاده کند.
    def test_return_uses_nearby_dates_only(self):
        data = pd.DataFrame({
            "date": pd.to_datetime(["2026-01-05", "2026-01-10"]),
            "nav": [100.0, 110.0]
        })
        value = بازدهی_در_بازه(
            data, 5, pd.Timestamp("2026-01-10"), 2
        )
        self.assertAlmostEqual(value, 0.10, places=6)

        old_data = pd.DataFrame({
            "date": pd.to_datetime(["2026-01-01", "2026-01-10"]),
            "nav": [100.0, 110.0]
        })
        old_value = بازدهی_در_بازه(
            old_data, 5, pd.Timestamp("2026-01-10"), 2
        )
        self.assertTrue(pd.isna(old_value))


    # بررسی می‌کند که اطلاعات آلفا و بتا از پاسخ معمول سرویس به‌درستی استخراج شوند.
    def test_alpha_beta_parser_reads_normal_response(self):
        data = {
            "metrics": {"3Y": {"alpha": 12.5, "beta": 0.8}},
            "sample_counts": {"metrics": {"3Y": {"alpha": 36}}},
            "benchmark": "NIFTY 50",
            "data_as_of": "2026-11-30"
        }

        result = تبدیل_پاسخ_آلفا_بتا(data, "123.0")

        self.assertEqual(result["scheme_code"], "123")
        self.assertAlmostEqual(result["alpha"], 0.125)
        self.assertAlmostEqual(result["beta"], 0.8)
        self.assertEqual(result["alpha_beta_sample_count"], 36)
        self.assertEqual(result["alpha_beta_benchmark"], "NIFTY 50")

    # بررسی می‌کند که پردازش آلفا و بتا با حروف بزرگ و کوچک افق زمانی سازگار باشد.
    def test_alpha_beta_parser_accepts_uppercase_horizon(self):
        data = {
            "metrics": {"3Y": {"alpha": 5, "beta": 1.1}},
            "sample_counts": {"metrics": {"3Y": {"alpha": 20}}}
        }

        result = تبدیل_پاسخ_آلفا_بتا(data, "456", "3y")

        self.assertAlmostEqual(result["alpha"], 0.05)
        self.assertAlmostEqual(result["beta"], 1.1)
        self.assertEqual(result["alpha_beta_sample_count"], 20)

    # بررسی می‌کند که در نبود داده آلفا یا بتا، مقدار خالی حفظ و خطا ثبت شود.
    def test_alpha_beta_parser_keeps_missing_values_empty(self):
        result = تبدیل_پاسخ_آلفا_بتا({"metrics": {}}, "789")

        self.assertTrue(pd.isna(result["alpha"]))
        self.assertTrue(pd.isna(result["beta"]))
        self.assertIn("آلفا", result["alpha_beta_error"])
        self.assertIn("بتا", result["alpha_beta_error"])


# آزمون‌های ذخیره‌سازی، به‌روزرسانی و شمارش اطلاعات در پایگاه داده را در بر می‌گیرد.
class TestDatabase(unittest.TestCase):
    # بررسی می‌کند که همه ردیف‌ها ذخیره و رکوردهای قبلی بدون ایجاد رکورد تکراری به‌روزرسانی شوند.
    def test_saves_all_rows_and_updates_existing_record(self):
        with tempfile.TemporaryDirectory() as folder:
            old_path = simple_database.مسیر_پایگاه
            simple_database.مسیر_پایگاه = os.path.join(folder, "test.db")
            try:
                rows = pd.DataFrame([
                    {
                        "scheme_code": "101.0",
                        "scheme_name": "Fund A",
                        "fund_group": "Debt - Liquid",
                        "metrics_as_of": "2026-11-27",
                        "return_1y": 0.12,
                        "return_3y": 0.35,
                        "Conservative_score": 80
                    },
                    {
                        "scheme_code": "102",
                        "scheme_name": "Fund B",
                        "fund_group": "Equity - Large Cap",
                        "metrics_as_of": "2026-11-27",
                        "return_1y": 0.20,
                        "return_3y": 0.50,
                        "Aggressive_score": 90
                    }
                ])
                simple_database.ذخیره_نتایج(rows)
                stats = simple_database.آمار_پایگاه_داده()
                self.assertEqual(stats["funds"], 2)
                with simple_database.اتصال() as database:
                    code = database.execute(
                        "SELECT scheme_code FROM funds WHERE scheme_name = ?",
                        ("Fund A",)
                    ).fetchone()[0]
                self.assertEqual(code, "101")
                self.assertEqual(stats["metrics"], 2)

                simple_database.ذخیره_نتایج(rows.iloc[[0]])
                stats = simple_database.آمار_پایگاه_داده()
                self.assertEqual(stats["funds"], 2)
                self.assertEqual(stats["metrics"], 2)
            finally:
                simple_database.مسیر_پایگاه = old_path


    # بررسی می‌کند که مقدار خالی آلفا و بتا، اطلاعات معتبر قبلی را پاک نکند.
    # همچنین اطمینان می‌دهد که مقدار معتبر جدید بتواند مقدار قبلی را جایگزین کند.
    def test_alpha_beta_values_are_preserved_when_new_values_are_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            old_path = simple_database.مسیر_پایگاه
            simple_database.مسیر_پایگاه = os.path.join(folder, "alpha_beta_test.db")
            try:
                first_row = pd.DataFrame([{
                    "scheme_code": "303",
                    "scheme_name": "Fund Alpha",
                    "fund_group": "Equity - Large Cap",
                    "metrics_as_of": "2026-12-01",
                    "alpha": 0.125,
                    "beta": 0.80
                }])
                simple_database.ذخیره_نتایج(first_row)

                # به‌روزرسانی با آلفا و بتای خالی نباید مقادیر قبلی را حذف کند.
                empty_update = first_row.copy()
                empty_update["alpha"] = np.nan
                empty_update["beta"] = np.nan
                simple_database.ذخیره_نتایج(empty_update)

                with simple_database.اتصال() as database:
                    saved = database.execute(
                        "SELECT alpha, beta FROM fund_metrics WHERE scheme_code = ? AND metrics_as_of = ?",
                        ("303", "2026-12-01")
                    ).fetchone()

                self.assertAlmostEqual(saved[0], 0.125)
                self.assertAlmostEqual(saved[1], 0.80)

                # مقدارهای معتبر جدید باید بتوانند مقدارهای قبلی را به‌روزرسانی کنند.
                new_values = first_row.copy()
                new_values["alpha"] = 0.20
                new_values["beta"] = 0.95
                simple_database.ذخیره_نتایج(new_values)

                with simple_database.اتصال() as database:
                    updated = database.execute(
                        "SELECT alpha, beta FROM fund_metrics WHERE scheme_code = ? AND metrics_as_of = ?",
                        ("303", "2026-12-01")
                    ).fetchone()

                self.assertAlmostEqual(updated[0], 0.20)
                self.assertAlmostEqual(updated[1], 0.95)
                self.assertEqual(simple_database.آمار_پایگاه_داده()["metrics"], 1)
            finally:
                simple_database.مسیر_پایگاه = old_path





    # بررسی می‌کند در صورت وجود گزینه، سبد هر پروفایل از گروه‌های هدف نماینده داشته باشد.
    def test_recommendations_cover_available_target_asset_groups(self):
        data = pd.DataFrame([
            {"scheme_code": "1", "scheme_name": "Liquid Fund", "fund_group": "Debt - Liquid", "score": 99},
            {"scheme_code": "2", "scheme_name": "Corporate Bond Fund", "fund_group": "Debt - Corporate Bond", "score": 98},
            {"scheme_code": "3", "scheme_name": "Balanced Hybrid Fund", "fund_group": "Hybrid - Balanced", "score": 97},
            {"scheme_code": "4", "scheme_name": "Aggressive Hybrid Fund", "fund_group": "Hybrid - Aggressive", "score": 96},
            {"scheme_code": "5", "scheme_name": "Large Cap Fund", "fund_group": "Equity - Large Cap", "score": 95},
            {"scheme_code": "6", "scheme_name": "Flexi Cap Fund", "fund_group": "Equity - Flexi Cap", "score": 94},
            {"scheme_code": "7", "scheme_name": "Gold Fund", "fund_group": "Other - Gold", "score": 93},
            {"scheme_code": "8", "scheme_name": "Silver Fund", "fund_group": "Other - Silver", "score": 92},
        ])
        for profile in ["Conservative", "Moderate", "Growth", "Aggressive"]:
            selected = انتخاب_صندوق_های_متنوع(data, "score", تعداد=5, پروفایل=profile)
            self.assertNotIn("تمرکز_صنعتی", selected.columns)
            assets = {دسته_دارایی(group) for group in selected["fund_group"]}
            expected = {
                "Conservative": {"debt", "hybrid", "equity"},
                "Moderate": {"debt", "hybrid", "equity", "alternative"},
                "Growth": {"debt", "hybrid", "equity", "alternative"},
                "Aggressive": {"debt", "hybrid", "equity", "alternative"},
            }[profile]
            self.assertTrue(expected.issubset(assets))

    # صندوق FANG+ باید به‌عنوان تمرکز فناوری شناخته شود، نه شاخص سهامی گسترده.
    def test_fang_fund_is_marked_as_technology_concentration(self):
        self.assertEqual(
            صنعت_صندوق("Mirae Asset NYSE FANG + ETF Fund of Fund"),
            "technology"
        )

    # بررسی می‌کند صندوق بخشی در رشدگرا بیش از ۱۰٪ و در ریسک‌پذیر بیش از ۱۵٪ وزن نگیرد.
    def test_sector_fund_weight_has_profile_specific_cap(self):
        data = pd.DataFrame([
            {"scheme_name": "Healthcare Sectoral Fund", "fund_group": "Equity - Sectoral", "volatility": 0.30},
            {"scheme_name": "Large Cap Fund", "fund_group": "Equity - Large Cap", "volatility": 0.20},
            {"scheme_name": "Flexi Cap Fund", "fund_group": "Equity - Flexi Cap", "volatility": 0.18},
            {"scheme_name": "Liquid Fund", "fund_group": "Debt - Liquid", "volatility": 0.03},
            {"scheme_name": "Balanced Hybrid Fund", "fund_group": "Hybrid - Balanced", "volatility": 0.10},
        ])
        growth = محاسبه_وزن_سبد(data, "Growth")
        aggressive = محاسبه_وزن_سبد(data, "Aggressive")
        self.assertLessEqual(growth.loc[0, "portfolio_weight"], 10.0)
        self.assertLessEqual(aggressive.loc[0, "portfolio_weight"], 15.0)
        self.assertAlmostEqual(growth["portfolio_weight"].sum(), 100.0, places=1)
        self.assertAlmostEqual(aggressive["portfolio_weight"].sum(), 100.0, places=1)

    # بررسی می‌کند نبود گروه جایگزین، سهم آن را به بدهی و مختلط منتقل کند نه سهام.
    def test_missing_alternative_weight_moves_to_debt_and_hybrid(self):
        data = pd.DataFrame([
            {"scheme_name": "Debt Fund", "fund_group": "Debt - Liquid", "volatility": 0.05},
            {"scheme_name": "Hybrid Fund", "fund_group": "Hybrid - Balanced", "volatility": 0.10},
            {"scheme_name": "Equity Fund", "fund_group": "Equity - Large Cap", "volatility": 0.20},
        ])
        result = محاسبه_وزن_سبد(data, "Growth")
        weights = dict(zip(result["fund_group"], result["portfolio_weight"]))
        # سقف عمومی ۴۰٪ باعث می‌شود اضافه‌وزن سهام بین بدهی و مختلط پخش شود.
        self.assertAlmostEqual(weights["Debt - Liquid"], 26.3, places=1)
        self.assertAlmostEqual(weights["Hybrid - Balanced"], 33.7, places=1)
        self.assertAlmostEqual(weights["Equity - Large Cap"], 40.0, places=1)

if __name__ == "__main__":
    unittest.main()
