# -*- coding: utf-8 -*-
# ============================================================
# نقش این فایل: ارزیابی تاریخی رتبه‌بندی و سنجش عملکرد سبدها در تاریخ‌های گذشته
# بالای هر تابع و کلاس، توضیح فارسی درباره مسئولیت آن آمده است.
# اولویت در اصلاح این فایل، حفظ رفتار و نتیجه محاسبات فعلی است.
# ============================================================

# بازآزمایی تاریخی ماه‌به‌ماه مدل رتبه‌بندی
# این فایل مستقل است و منطق داشبورد یا فرمول‌های اصلی را تغییر نمی‌دهد.
# این آزمون از همان محاسبات و رتبه‌بندی نسخه ساده استفاده می‌کند؛ پس از تغییر آن‌ها باید دوباره اجرا شود.

import json
from pathlib import Path

import numpy as np
import pandas as pd

from simple_data import دریافت_صندوق_ها, انتخاب_صندوق_ها, دریافت_nav
from simple_validation import normalize_scheme_code, validate_fund_metadata
from simple_ranking import رتبه_بندی, انتخاب_صندوق_های_متنوع, محاسبه_وزن_سبد


HORIZONS = {1: "forward_1m", 3: "forward_3m", 6: "forward_6m", 12: "forward_12m"}
PROFILES = ["Conservative", "Moderate", "Growth", "Aggressive"]
STRATEGIES = {
    "Conservative": "Conservative_score",
    "Moderate": "Moderate_score",
    "Growth": "Growth_score",
    "Aggressive": "Aggressive_score",
    "1Y momentum baseline": "return_1y",
}


# توضیح: این تابع وظیفه «index before» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def index_before(dates, target):
    """شماره آخرین NAV در یا قبل از تاریخ هدف."""
    return int(np.searchsorted(dates, pd.Timestamp(target).to_datetime64(), side="right") - 1)


# توضیح: این تابع وظیفه «forward outcomes» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def forward_outcomes(dates, values, as_of, months, max_gap_days=7):
    """بازدهی، نوسان و افت آینده را فقط از NAV بعد از تاریخ بازآزمایی می‌سنجد."""
    start_index = index_before(dates, as_of)
    target = pd.Timestamp(as_of) + pd.DateOffset(months=months)
    end_index = index_before(dates, target)

    empty = {
        "forward_return": np.nan,
        "forward_volatility": np.nan,
        "forward_max_drawdown": np.nan,
    }
    if start_index < 0 or end_index <= start_index:
        return empty

    start_gap = (pd.Timestamp(as_of) - pd.Timestamp(dates[start_index])).days
    end_gap = (target - pd.Timestamp(dates[end_index])).days
    if start_gap > max_gap_days or end_gap > max_gap_days:
        return empty

    path = np.asarray(values[start_index:end_index + 1], dtype=float)
    date_path = np.asarray(dates[start_index:end_index + 1])
    if len(path) < 2 or np.any(np.diff(date_path) <= np.timedelta64(0, "ns")):
        return empty
    if np.any(~np.isfinite(path)) or np.any(path <= 0):
        return empty

    daily_changes = path[1:] / path[:-1] - 1
    # جهش بیش از ۵۰ درصد در دوره آینده، نتیجه را نامعتبر می‌کند.
    if np.any(np.abs(daily_changes) > 0.50):
        return empty

    volatility = (
        float(np.std(daily_changes, ddof=1) * np.sqrt(252))
        if len(daily_changes) >= 10 else np.nan
    )
    drawdown = path / np.maximum.accumulate(path) - 1

    return {
        "forward_return": float(path[-1] / path[0] - 1),
        "forward_volatility": volatility,
        "forward_max_drawdown": float(np.min(drawdown)),
    }


# توضیح: این تابع وظیفه «forward return» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def forward_return(dates, values, as_of, months, max_gap_days=7):
    """سازگاری با آزمون‌های قبلی؛ فقط بازدهی آینده را برمی‌گرداند."""
    return forward_outcomes(dates, values, as_of, months, max_gap_days)["forward_return"]

# توضیح: این تابع وظیفه «historical return» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def historical_return(dates, values, as_of, days, max_start_gap):
    target = pd.Timestamp(as_of) - pd.Timedelta(days=days)
    start_index = index_before(dates, target)
    end_index = index_before(dates, as_of)

    if start_index < 0 or end_index <= start_index:
        return np.nan

    start_gap = (target - pd.Timestamp(dates[start_index])).days
    end_gap = (pd.Timestamp(as_of) - pd.Timestamp(dates[end_index])).days
    if start_gap > max_start_gap or end_gap > 7:
        return np.nan

    if values[start_index] <= 0 or values[end_index] <= 0:
        return np.nan
    return float(values[end_index] / values[start_index] - 1)


# توضیح: این تابع وظیفه «metrics at date» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def metrics_at_date(frame, as_of, fund_group):
    """شاخص‌ها را فقط از تاریخچه موجود تا تاریخ بازآزمایی می‌سازد."""
    dates = frame["date"].to_numpy(dtype="datetime64[ns]")
    values = frame["nav"].to_numpy(dtype=float)
    end_index = index_before(dates, as_of)

    if end_index < 1:
        return None

    last_date = pd.Timestamp(dates[end_index])
    if (pd.Timestamp(as_of) - last_date).days > 7:
        return None

    # تاریخچه سه‌ساله؛ دقیقاً هیچ ردیف بعد از تاریخ بازآزمایی وارد نمی‌شود.
    start_date = pd.Timestamp(as_of) - pd.DateOffset(years=3)
    start_index = int(np.searchsorted(dates, start_date.to_datetime64(), side="left"))
    history = values[start_index:end_index + 1]
    history_dates = dates[start_index:end_index + 1]

    if len(history) < 200 or np.any(~np.isfinite(history)) or np.any(history <= 0):
        return None

    # تاریخ‌های تکراری با NAV متفاوت در همان تاریخ، باعث حذف آن مشاهده می‌شوند.
    if len(np.unique(history_dates)) != len(history_dates):
        return None

    daily_returns = history[1:] / history[:-1] - 1
    if len(daily_returns) < 150 or np.any(~np.isfinite(daily_returns)):
        return None

    # جهش تاریخی غیرعادی فقط با اطلاعاتی بررسی می‌شود که تا همان تاریخ وجود داشته است.
    if np.any(np.abs(daily_returns) > 0.50):
        return None

    return_1y = historical_return(dates[:end_index + 1], values[:end_index + 1], as_of, 365, 30)
    return_3y = historical_return(dates[:end_index + 1], values[:end_index + 1], as_of, 365 * 3, 60)
    if pd.isna(return_1y) or pd.isna(return_3y):
        return None

    volatility = float(np.std(daily_returns, ddof=1) * np.sqrt(252))
    drawdown = history / np.maximum.accumulate(history) - 1
    max_drawdown = float(np.min(drawdown))

    minimum_risk = 0.005
    sharpe = (
        float(np.mean(daily_returns) * 252 / volatility)
        if np.isfinite(volatility) and volatility >= minimum_risk else np.nan
    )

    downside = np.minimum(daily_returns, 0)
    downside_risk = float(np.sqrt(np.mean(downside ** 2)) * np.sqrt(252))
    sortino = (
        float(np.mean(daily_returns) * 252 / downside_risk)
        if np.isfinite(downside_risk) and downside_risk >= minimum_risk else np.nan
    )

    return {
        "scheme_code": str(frame["scheme_code"].iloc[0]),
        "scheme_name": str(frame["scheme_name"].iloc[-1]),
        "fund_group": fund_group,
        "return_1w": np.nan,
        "return_1m": np.nan,
        "return_3m": np.nan,
        "return_6m": np.nan,
        "return_1y": return_1y,
        "return_3y": return_3y,
        "volatility": volatility,
        "max_drawdown": max_drawdown,
        "sharpe": sharpe,
        "sortino": sortino,
        # AUM تاریخی در این منبع در دسترس نیست؛ AUM امروز عمداً استفاده نمی‌شود.
        "aum_cr": np.nan,
        "metrics_as_of": pd.Timestamp(as_of).strftime("%Y-%m-%d"),
    }


# توضیح: این تابع وظیفه «evaluate rankings» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def evaluate_rankings(all_rows):
    details = []

    for (as_of, fund_group), group in all_rows.groupby(["metrics_as_of", "fund_group"]):
        for horizon, return_column in HORIZONS.items():
            volatility_column = f"forward_volatility_{horizon}m"
            drawdown_column = f"forward_max_drawdown_{horizon}m"
            valid = group.dropna(
                subset=[return_column, volatility_column, drawdown_column]
            ).copy()
            if len(valid) < 10:
                continue

            group_mean = float(valid[return_column].mean())
            group_median = float(valid[return_column].median())

            for strategy, score_column in STRATEGIES.items():
                sample = valid.dropna(subset=[score_column]).copy()
                if len(sample) < 10:
                    continue

                count = max(1, int(np.ceil(len(sample) * 0.20)))
                sample = sample.sort_values(score_column, ascending=False)
                top = sample.head(count)
                bottom = sample.tail(count)

                rank_score = sample[score_column].rank(method="average")
                rank_return = sample[return_column].rank(method="average")
                correlation = rank_score.corr(rank_return, method="pearson")

                top_return = float(top[return_column].mean())
                bottom_return = float(bottom[return_column].mean())
                top_volatility = float(top[volatility_column].mean())
                bottom_volatility = float(bottom[volatility_column].mean())
                top_drawdown = float(top[drawdown_column].mean())
                bottom_drawdown = float(bottom[drawdown_column].mean())

                details.append({
                    "as_of": as_of,
                    "fund_group": fund_group,
                    "strategy": strategy,
                    "horizon_months": horizon,
                    "funds": int(len(sample)),
                    "top_20_return": top_return,
                    "bottom_20_return": bottom_return,
                    "top_minus_bottom": top_return - bottom_return,
                    "spearman_correlation": float(correlation) if pd.notna(correlation) else np.nan,
                    "top_20_beats_group_mean": bool(top_return > group_mean),
                    "top_20_beats_group_median": bool(top_return > group_median),
                    "top_20_volatility": top_volatility,
                    "bottom_20_volatility": bottom_volatility,
                    "top_minus_bottom_volatility": top_volatility - bottom_volatility,
                    "top_20_lower_volatility": bool(top_volatility < bottom_volatility),
                    "top_20_max_drawdown": top_drawdown,
                    "bottom_20_max_drawdown": bottom_drawdown,
                    "top_minus_bottom_max_drawdown": top_drawdown - bottom_drawdown,
                    "top_20_better_drawdown": bool(top_drawdown > bottom_drawdown),
                })

    detail = pd.DataFrame(details)
    if detail.empty:
        raise RuntimeError("برای ساخت گزارش بازآزمایی، مشاهده معتبر کافی به دست نیامد.")

    summary = []
    for (strategy, horizon), group in detail.groupby(["strategy", "horizon_months"]):
        summary.append({
            "strategy": strategy,
            "horizon_months": int(horizon),
            "group_month_samples": int(len(group)),
            "average_funds_per_group_month": round(float(group["funds"].mean()), 2),
            "average_top_20_return": float(group["top_20_return"].mean()),
            "average_bottom_20_return": float(group["bottom_20_return"].mean()),
            "average_top_minus_bottom": float(group["top_minus_bottom"].mean()),
            "median_spearman_correlation": (
                float(group["spearman_correlation"].median())
                if group["spearman_correlation"].notna().any() else None
            ),
            "top_20_beats_group_mean_rate": float(group["top_20_beats_group_mean"].mean()),
            "top_20_beats_group_median_rate": float(group["top_20_beats_group_median"].mean()),
            "average_top_20_volatility": float(group["top_20_volatility"].mean()),
            "average_bottom_20_volatility": float(group["bottom_20_volatility"].mean()),
            "average_top_minus_bottom_volatility": float(group["top_minus_bottom_volatility"].mean()),
            "top_20_lower_volatility_rate": float(group["top_20_lower_volatility"].mean()),
            "average_top_20_max_drawdown": float(group["top_20_max_drawdown"].mean()),
            "average_bottom_20_max_drawdown": float(group["bottom_20_max_drawdown"].mean()),
            "average_top_minus_bottom_max_drawdown": float(group["top_minus_bottom_max_drawdown"].mean()),
            "top_20_better_drawdown_rate": float(group["top_20_better_drawdown"].mean()),
        })

    return pd.DataFrame(summary), detail


# توضیح: این تابع وظیفه «محاسبه عملکرد سبد» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def محاسبه_عملکرد_سبد(تاریخچه_ها, صندوق_ها, تاریخ_رتبه_بندی, افق_ماه,
                     حداقل_روز_مشترک=10, حداکثر_فاصله=7):
    """بازدهی و ریسک سبد را از NAVهای مشترک و فقط در دوره آینده حساب می‌کند."""
    if صندوق_ها.empty or "portfolio_weight" not in صندوق_ها.columns:
        return None

    تاریخ_رتبه_بندی = pd.Timestamp(تاریخ_رتبه_بندی)
    تاریخ_پایان = تاریخ_رتبه_بندی + pd.DateOffset(months=افق_ماه)
    وزن_ها = pd.to_numeric(صندوق_ها["portfolio_weight"], errors="coerce").fillna(0)
    مجموع_وزن = وزن_ها.sum()

    if مجموع_وزن <= 0 or (وزن_ها < 0).any():
        return None

    مسیر_سبد = None

    for شماره, ردیف in صندوق_ها.reset_index(drop=True).iterrows():
        کد = str(ردیف["scheme_code"])
        if کد not in تاریخچه_ها:
            return None

        تاریخچه = تاریخچه_ها[کد].sort_values("date").reset_index(drop=True)
        تاریخ_ها = تاریخچه["date"].to_numpy(dtype="datetime64[ns]")
        nav_ها = pd.to_numeric(تاریخچه["nav"], errors="coerce").to_numpy(dtype=float)

        شروع = index_before(تاریخ_ها, تاریخ_رتبه_بندی)
        پایان = index_before(تاریخ_ها, تاریخ_پایان)
        if شروع < 0 or پایان <= شروع:
            return None

        فاصله_شروع = (تاریخ_رتبه_بندی - pd.Timestamp(تاریخ_ها[شروع])).days
        فاصله_پایان = (تاریخ_پایان - pd.Timestamp(تاریخ_ها[پایان])).days
        if فاصله_شروع > حداکثر_فاصله or فاصله_پایان > حداکثر_فاصله:
            return None

        nav_دوره = nav_ها[شروع:پایان + 1]
        تاریخ_دوره = تاریخ_ها[شروع:پایان + 1]
        if len(nav_دوره) < 2 or np.any(~np.isfinite(nav_دوره)) or np.any(nav_دوره <= 0):
            return None
        if len(np.unique(تاریخ_دوره)) != len(تاریخ_دوره):
            return None

        تغییرات = nav_دوره[1:] / nav_دوره[:-1] - 1
        if np.any(np.abs(تغییرات) > 0.50):
            return None

        مسیر_صندوق = pd.DataFrame({
            "date": pd.to_datetime(تاریخ_دوره),
            f"صندوق_{شماره}": nav_دوره / nav_دوره[0],
        })
        مسیر_صندوق = مسیر_صندوق[مسیر_صندوق["date"] > تاریخ_رتبه_بندی]

        # نقطه شروع همه صندوق‌ها را در تاریخ تصمیم برابر ۱۰۰ قرار می‌دهیم.
        نقطه_شروع = pd.DataFrame({
            "date": [تاریخ_رتبه_بندی],
            f"صندوق_{شماره}": [1.0],
        })
        مسیر_صندوق = pd.concat([نقطه_شروع, مسیر_صندوق], ignore_index=True)

        if مسیر_سبد is None:
            مسیر_سبد = مسیر_صندوق
        else:
            مسیر_سبد = مسیر_سبد.merge(مسیر_صندوق, on="date", how="inner")

    if مسیر_سبد is None or len(مسیر_سبد) - 1 < حداقل_روز_مشترک:
        return None

    if (تاریخ_پایان - مسیر_سبد["date"].max()).days > حداکثر_فاصله:
        return None

    ارزش_سبد = pd.Series(0.0, index=مسیر_سبد.index)
    for شماره, وزن in enumerate(وزن_ها):
        ارزش_سبد += مسیر_سبد[f"صندوق_{شماره}"] * float(وزن) / مجموع_وزن

    بازدهی_روزانه = ارزش_سبد.pct_change().dropna()
    if بازدهی_روزانه.empty or np.any(~np.isfinite(بازدهی_روزانه)):
        return None

    افت_سبد = ارزش_سبد / ارزش_سبد.cummax() - 1
    return {
        "portfolio_return": float(ارزش_سبد.iloc[-1] - 1),
        "portfolio_volatility": float(np.std(بازدهی_روزانه, ddof=1) * np.sqrt(252)),
        "portfolio_max_drawdown": float(افت_سبد.min()),
        "common_days": int(len(بازدهی_روزانه)),
    }


# توضیح: این تابع وظیفه «ساخت نتایج سبد» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def ساخت_نتایج_سبد(رتبه_ها, تاریخچه_ها, تاریخ_رتبه_بندی):
    """سبد پنج‌صندوقی هر پروفایل را با دو روش ساده مقایسه می‌کند."""
    نتیجه = []
    پروفایل_ها = {
        "Conservative": "Conservative_score",
        "Moderate": "Moderate_score",
        "Growth": "Growth_score",
        "Aggressive": "Aggressive_score",
    }

    for پروفایل, ستون_امتیاز in پروفایل_ها.items():
        منتخب = انتخاب_صندوق_های_متنوع(
            رتبه_ها, ستون_امتیاز, تعداد=5, پروفایل=پروفایل
        )
        اگر_منتخب_کافی = len(منتخب) == 5

        اگر_بازدهی_کافی = انتخاب_صندوق_های_متنوع(
            رتبه_ها, "return_1y", تعداد=5, پروفایل=پروفایل
        )

        روش_ها = []
        if اگر_منتخب_کافی:
            سبد_وزنی = محاسبه_وزن_سبد(منتخب, پروفایل)
            سبد_مساوی = منتخب.copy()
            سبد_مساوی["portfolio_weight"] = 100 / len(سبد_مساوی)
            روش_ها.extend([
                ("مدل با وزن پیشنهادی", سبد_وزنی),
                ("مدل با وزن مساوی", سبد_مساوی),
            ])

        if len(اگر_بازدهی_کافی) == 5:
            سبد_بازدهی = اگر_بازدهی_کافی.copy()
            سبد_بازدهی["portfolio_weight"] = 100 / len(سبد_بازدهی)
            روش_ها.append(("پنج صندوق برتر بازدهی یک‌ساله", سبد_بازدهی))

        for نام_روش, سبد in روش_ها:
            کدها = سبد["scheme_code"].astype(str).tolist()
            وزن_ها = pd.to_numeric(سبد["portfolio_weight"], errors="coerce").fillna(0)

            for افق in HORIZONS:
                عملکرد = محاسبه_عملکرد_سبد(
                    تاریخچه_ها, سبد, تاریخ_رتبه_بندی, افق
                )
                if عملکرد is None:
                    continue

                نتیجه.append({
                    "as_of": pd.Timestamp(تاریخ_رتبه_بندی).strftime("%Y-%m-%d"),
                    "profile": پروفایل,
                    "strategy": نام_روش,
                    "horizon_months": افق,
                    "selected_funds": len(سبد),
                    "scheme_codes": ",".join(کدها),
                    "weights": ",".join(f"{float(وزن):.1f}" for وزن in وزن_ها),
                    **عملکرد,
                })

    return نتیجه


# توضیح: این تابع وظیفه «خلاصه نتایج سبد» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def خلاصه_نتایج_سبد(جزئیات):
    """خلاصه عملکرد سبدها و مقایسه آن‌ها با روش بازدهی یک‌ساله."""
    if جزئیات.empty:
        return pd.DataFrame()

    مبنا = جزئیات[
        جزئیات["strategy"] == "پنج صندوق برتر بازدهی یک‌ساله"
    ][["profile", "as_of", "horizon_months", "portfolio_return"]].rename(
        columns={"portfolio_return": "benchmark_return"}
    )

    داده = جزئیات.merge(
        مبنا, on=["profile", "as_of", "horizon_months"], how="left"
    )
    داده["beats_momentum"] = (
        داده["portfolio_return"] > داده["benchmark_return"]
    )

    خلاصه = []
    for (پروفایل, روش, افق), گروه in داده.groupby(
        ["profile", "strategy", "horizon_months"]
    ):
        خلاصه.append({
            "profile": پروفایل,
            "strategy": روش,
            "horizon_months": int(افق),
            "valid_months": int(len(گروه)),
            "average_return": float(گروه["portfolio_return"].mean()),
            "median_return": float(گروه["portfolio_return"].median()),
            "average_volatility": float(گروه["portfolio_volatility"].mean()),
            "average_max_drawdown": float(گروه["portfolio_max_drawdown"].mean()),
            "positive_month_rate": float((گروه["portfolio_return"] > 0).mean()),
            "beats_1y_momentum_rate": (
                float(گروه["beats_momentum"].dropna().mean())
                if گروه["beats_momentum"].notna().any() else None
            ),
            "average_common_days": float(گروه["common_days"].mean()),
        })

    return pd.DataFrame(خلاصه)

# توضیح: این تابع وظیفه «json safe» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def json_safe(value):
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, float) and not np.isfinite(value):
        return None
    if pd.isna(value):
        return None
    return value


# توضیح: نقطه شروع اجرای این بخش است و مراحل اصلی را به ترتیب اجرا می‌کند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def main():
    print("دریافت فهرست صندوق‌های فعال و واجد شرایط...")
    metadata = validate_fund_metadata(دریافت_صندوق_ها())
    eligible = انتخاب_صندوق_ها(metadata)
    if eligible.empty:
        raise RuntimeError("هیچ صندوق واجد شرایطی برای بازآزمایی پیدا نشد.")

    codes = eligible["scheme_code"].astype(str).tolist()
    group_map = dict(zip(codes, eligible["fund_group"].astype(str)))
    print("تعداد طرح‌های فعلی واجد شرایط:", len(codes))

    print("دریافت تاریخچه NAV...")
    nav = دریافت_nav(codes)
    nav["scheme_code"] = nav["scheme_code"].map(normalize_scheme_code)
    nav["date"] = pd.to_datetime(nav["date"], errors="coerce")
    nav["nav"] = pd.to_numeric(nav["nav"], errors="coerce")
    nav = nav.dropna(subset=["scheme_code", "date", "nav"])
    nav = nav[nav["nav"] > 0].copy()

    india_today = pd.Timestamp.now(tz="Asia/Kolkata").normalize().tz_localize(None)
    nav = nav[nav["date"] <= india_today]
    if nav.empty:
        raise RuntimeError("تاریخچه NAV معتبر دریافت نشد.")

    nav = nav.sort_values(["scheme_code", "date"])
    # ردیف‌های تکراری کاملاً یکسان حذف می‌شوند؛ تکرارهای متناقض در تاریخچه همان صندوق
    # هنگام محاسبه هر تاریخ شناسایی و آن مشاهده حذف می‌شود.
    nav = nav.drop_duplicates(["scheme_code", "date", "nav"])
    nav = nav[["scheme_code", "scheme_name", "date", "nav"]].copy()

    histories = {
        str(code): frame.reset_index(drop=True)
        for code, frame in nav.groupby("scheme_code", sort=False)
        if str(code) in group_map
    }
    latest_nav_date = pd.Timestamp(nav["date"].max())
    latest_safe_rebalance = latest_nav_date - pd.DateOffset(months=12) + pd.Timedelta(days=7)
    last_rebalance = latest_safe_rebalance.to_period("M").to_timestamp(how="start") - pd.Timedelta(days=1)
    first_rebalance = last_rebalance - pd.DateOffset(months=34)
    rebalance_dates = pd.date_range(start=first_rebalance, end=last_rebalance, freq="ME")

    print("تعداد ردیف‌های NAV:", len(nav))
    print("آخرین تاریخ NAV:", latest_nav_date.date())
    print("دوره بازآزمایی:", rebalance_dates[0].date(), "تا", rebalance_dates[-1].date())
    print("تعداد تاریخ‌های ماهانه:", len(rebalance_dates))

    all_rows = []
    portfolio_rows = []
    skipped_dates = 0

    for number, as_of in enumerate(rebalance_dates, start=1):
        metric_rows = []
        for code, frame in histories.items():
            row = metrics_at_date(frame, as_of, group_map[code])
            if row is not None:
                metric_rows.append(row)

        if not metric_rows:
            skipped_dates += 1
            print(f"{as_of.date()}: داده واجد شرایط کافی وجود نداشت.")
            continue

        metrics = pd.DataFrame(metric_rows)
        ranked = رتبه_بندی(metrics, ستون_گروه="fund_group")
        ranked = ranked[ranked["eligible_for_ranking"]].copy()
        if ranked.empty:
            skipped_dates += 1
            continue

        portfolio_rows.extend(
            ساخت_نتایج_سبد(ranked, histories, as_of)
        )

        for horizon, column in HORIZONS.items():
            outcomes = [
                forward_outcomes(
                    histories[str(code)]["date"].to_numpy(dtype="datetime64[ns]"),
                    histories[str(code)]["nav"].to_numpy(dtype=float),
                    as_of,
                    horizon,
                )
                if str(code) in histories else {
                    "forward_return": np.nan,
                    "forward_volatility": np.nan,
                    "forward_max_drawdown": np.nan,
                }
                for code in ranked["scheme_code"]
            ]
            ranked[column] = [item["forward_return"] for item in outcomes]
            ranked[f"forward_volatility_{horizon}m"] = [
                item["forward_volatility"] for item in outcomes
            ]
            ranked[f"forward_max_drawdown_{horizon}m"] = [
                item["forward_max_drawdown"] for item in outcomes
            ]

        ranked["metrics_as_of"] = as_of.strftime("%Y-%m-%d")
        all_rows.append(ranked)
        print(f"[{number}/{len(rebalance_dates)}] {as_of.date()}: {len(ranked)} صندوق واجد شرایط")

    if not all_rows:
        raise RuntimeError("هیچ تاریخ ماهانه‌ای برای بازآزمایی معتبر نبود.")

    observations = pd.concat(all_rows, ignore_index=True)
    summary, detail = evaluate_rankings(observations)

    portfolio_detail = pd.DataFrame(portfolio_rows)
    portfolio_summary = خلاصه_نتایج_سبد(portfolio_detail)

    report = {
        "created_at_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "data_latest_nav_date": latest_nav_date.strftime("%Y-%m-%d"),
        "backtest_start": rebalance_dates[0].strftime("%Y-%m-%d"),
        "backtest_end": rebalance_dates[-1].strftime("%Y-%m-%d"),
        "monthly_rebalance_dates": int(len(rebalance_dates)),
        "completed_rebalance_dates": int(len(all_rows)),
        "skipped_rebalance_dates": int(skipped_dates),
        "current_eligible_schemes": int(len(codes)),
        "nav_rows_used": int(len(nav)),
        "fund_date_observations": int(len(observations)),
        "historical_aum": "excluded to avoid look-ahead bias; unavailable in the current AUM endpoint",
        "strategies": list(STRATEGIES.keys()),
        "forward_horizons_months": list(HORIZONS.keys()),
        "method": "Monthly walk-forward; features use only NAV available on or before each rebalance date; future returns are measured after the rebalance date.",
        "limitations": [
            "The historical universe is based on funds active and eligible at the current data date; closed or merged funds may be missing (survivorship bias).",
            "Current fund-group labels are applied retrospectively; historical category changes may not be represented.",
            "Historical AUM is unavailable in the current source and is excluded; therefore this test evaluates the score without the 10% AUM component.",
            "Results are NAV-based and do not include ETF market-price premiums/discounts, transaction costs, taxes, or investor cash flows.",
            "The test is observational and does not prove that the questionnaire or score causes better investment outcomes.",
            "Forward periods with stale NAV or a daily NAV jump above 50% are excluded from outcome evaluation.",
            "Forward realized volatility and maximum drawdown are evaluated separately from forward return; lower volatility and less-negative drawdown indicate lower realized risk.",
            "Portfolio results require common NAV dates for all five selected funds; periods without enough common observations are excluded.",
            "Portfolio weights are set at the rebalance date and held fixed; asset weights naturally drift as NAVs change. The simulation does not include fees, taxes, or cash flows."
        ],
        "summary": summary.to_dict(orient="records"),
        "portfolio_summary": portfolio_summary.to_dict(orient="records"),
        "portfolio_method": "Five-fund buy-and-hold portfolios with the suggested initial weights, compared with equal weights for the same selected funds and an equal-weight top-five one-year-return baseline. Portfolio risk is calculated from common NAV dates.",
    }

    output = Path("reports")
    output.mkdir(parents=True, exist_ok=True)
    (output / "backtest_summary.json").write_text(
        json.dumps(json_safe(report), ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    detail.to_csv(output / "backtest_group_detail.csv", index=False)
    portfolio_detail.to_csv(output / "backtest_portfolio_detail.csv", index=False)

    print("\nخلاصه نتایج بازآزمایی:")
    print(summary.to_string(index=False, formatters={
        "average_top_20_return": "{:.2%}".format,
        "average_bottom_20_return": "{:.2%}".format,
        "average_top_minus_bottom": "{:.2%}".format,
        "median_spearman_correlation": lambda value: "—" if pd.isna(value) else f"{value:.3f}",
        "top_20_beats_group_mean_rate": "{:.1%}".format,
        "top_20_beats_group_median_rate": "{:.1%}".format,
    }))
    print("\nگزارش در reports/backtest_summary.json و جزئیات در reports/backtest_group_detail.csv ذخیره شد.")


    print("خلاصه عملکرد سبدهای پنج‌صندوقی:")
    if not portfolio_summary.empty:
        print(portfolio_summary.to_string(index=False, formatters={
            "average_return": "{:.2%}".format,
            "median_return": "{:.2%}".format,
            "average_volatility": "{:.2%}".format,
            "average_max_drawdown": "{:.2%}".format,
            "positive_month_rate": "{:.1%}".format,
            "beats_1y_momentum_rate": lambda value: "—" if pd.isna(value) else f"{value:.1%}",
        }))


if __name__ == "__main__":
    main()
