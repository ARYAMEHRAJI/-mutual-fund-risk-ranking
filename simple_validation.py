# -*- coding: utf-8 -*-
# ============================================================
# نقش این فایل: کنترل کیفیت داده‌ها و شناسایی اطلاعات ناقص، قدیمی یا ناسازگار
# بالای هر تابع و کلاس، توضیح فارسی درباره مسئولیت آن آمده است.
# اولویت در اصلاح این فایل، حفظ رفتار و نتیجه محاسبات فعلی است.
# ============================================================

"""کنترل کیفیت داده‌ها پیش از محاسبه و نمایش در داشبورد.

داده خراب را بی‌صدا اصلاح نمی‌کنیم؛ آن را گزارش می‌کنیم و در صورت نیاز
طرح مربوط را تا زمان بررسی منبع از رتبه‌بندی کنار می‌گذاریم.
"""
import math
import re

import numpy as np
import pandas as pd

MAX_NAV_STALENESS_DAYS = 7
MAX_SUSPICIOUS_DAILY_MOVE = 0.50

SUPPORTED_GROUPS = {
    "Equity - Large Cap", "Equity - Mid Cap", "Equity - Small Cap",
    "Equity - Flexi Cap", "Equity - Multi Cap", "Equity - Focused",
    "Equity - Large & Mid Cap", "Equity - Value", "Equity - Contra",
    "Equity - ELSS", "Equity - Dividend Yield",
    "Equity - Sectoral", "Equity - Thematic",
    "Debt - Overnight", "Debt - Liquid", "Debt - Ultra Short Duration",
    "Debt - Low Duration", "Debt - Money Market", "Debt - Short Duration",
    "Debt - Medium Duration", "Debt - Medium to Long Duration",
    "Debt - Long Duration", "Debt - Dynamic Bond", "Debt - Corporate Bond",
    "Debt - Credit Risk", "Debt - Banking and PSU", "Debt - Gilt",
    "Debt - Gilt 10Y", "Debt - Floater",
    "Hybrid - Conservative", "Hybrid - Balanced", "Hybrid - Aggressive",
    "Hybrid - Dynamic Allocation", "Hybrid - Multi Asset",
    "Hybrid - Equity Savings", "Hybrid - Arbitrage",
    "Other - Index", "Other - Debt Index", "Other - Gold", "Other - Silver",
    "Other - Gold & Silver",
}

REQUIRED_SNAPSHOT_FIELDS = {
    "updated_at_utc", "metrics_as_of", "source_funds", "eligible_funds",
    "analyzed_funds", "results",
}
REQUIRED_RESULT_FIELDS = {"scheme_code", "scheme_name", "fund_group", "metrics_as_of"}


# توضیح: این تابع وظیفه «india today» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def india_today():
    return pd.Timestamp.now(tz="Asia/Kolkata").normalize().tz_localize(None)


# توضیح: این تابع وظیفه «normalize scheme code» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def normalize_scheme_code(value):
    """کد صندوق را به متن عددی استاندارد تبدیل می‌کند؛ مقدار نامعتبر None است."""
    text = str(value).strip()

    # بعضی فایل‌های اکسل کد عددی را با پسوند .0 تحویل می‌دهند.
    if text.endswith(".0"):
        text = text[:-2]

    return text if re.fullmatch(r"[0-9]+", text) else None


# توضیح: این تابع وظیفه «validate fund metadata» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def validate_fund_metadata(metadata):
    """Fail closed if the provider metadata is structurally unsafe."""
    if not isinstance(metadata, pd.DataFrame) or metadata.empty:
        raise ValueError("فهرست صندوق‌ها خالی یا نامعتبر است.")
    required = {
        "scheme_code", "scheme_name", "is_active", "scheme_plan",
        "scheme_option", "scheme_type", "first_date",
    }
    missing = required.difference(metadata.columns)
    if missing:
        raise ValueError("ستون‌های ضروری اطلاعات صندوق ناقص است: " + ", ".join(sorted(missing)))

    data = metadata.copy()
    data["scheme_code"] = data["scheme_code"].map(normalize_scheme_code)
    if data["scheme_code"].isna().any():
        raise ValueError("در فهرست منبع، کد صندوق نامعتبر وجود دارد.")
    if data["scheme_name"].isna().any() or data["scheme_name"].astype(str).str.strip().eq("").any():
        raise ValueError("نام بعضی صندوق‌ها خالی است.")

    duplicates = data[data["scheme_code"].duplicated(keep=False)]
    if not duplicates.empty:
        identity_columns = [c for c in [
            "scheme_name", "scheme_plan", "scheme_option", "scheme_type",
            "is_active", "first_date", "scheme_sub_category", "category_sub",
        ] if c in duplicates.columns]
        conflicts = duplicates.groupby("scheme_code")[identity_columns].nunique(dropna=False)
        if conflicts.gt(1).any(axis=None):
            raise ValueError("یک کد صندوق با مشخصات متناقض از منبع دریافت شده است.")
        # Identical duplicate records are harmless; retain one deterministic row.
        data = data.drop_duplicates("scheme_code", keep="last")

    # تاریخ نامعتبر یا شروع در آینده نباید باعث حذف کل فهرست شود؛ چنین طرحی
    # در فیلتر واجدشرایط‌بودن کنار گذاشته می‌شود و هرگز وارد رتبه‌بندی نخواهد شد.
    data["first_date"] = pd.to_datetime(data["first_date"], errors="coerce")
    data.loc[data["first_date"] > india_today(), "first_date"] = pd.NaT
    return data.reset_index(drop=True)


# توضیح: این تابع وظیفه «validate nav against amfi» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def validate_nav_against_amfi(nav, amfi_nav, expected_codes=None,
                              tolerance=0.0001, minimum_match_ratio=0.95):
    """آخرین NAV منبع اصلی را با فایل رسمی AMFI تطبیق می‌دهد."""
    required = {"scheme_code", "date", "nav"}
    if not isinstance(nav, pd.DataFrame) or nav.empty:
        raise ValueError("تاریخچه NAV برای تطبیق با AMFI خالی است.")
    if not isinstance(amfi_nav, pd.DataFrame) or amfi_nav.empty:
        raise ValueError("فایل رسمی NAV از AMFI خالی است.")
    if not required.issubset(nav.columns) or not required.issubset(amfi_nav.columns):
        raise ValueError("ستون‌های لازم برای تطبیق NAV با AMFI ناقص است.")

    داده = nav.copy()
    رسمی = amfi_nav.copy()
    for جدول in [داده, رسمی]:
        جدول["scheme_code"] = جدول["scheme_code"].map(normalize_scheme_code)
        جدول["date"] = pd.to_datetime(جدول["date"], errors="coerce")
        جدول["nav"] = pd.to_numeric(جدول["nav"], errors="coerce")
        جدول.dropna(subset=["scheme_code", "date", "nav"], inplace=True)
        جدول.drop(جدول[جدول["nav"] <= 0].index, inplace=True)

    if expected_codes is None:
        expected = set(داده["scheme_code"].dropna()) | set(رسمی["scheme_code"].dropna())
    else:
        expected = {normalize_scheme_code(code) for code in expected_codes}
        expected.discard(None)

    # اگر AMFI برای یک کد و تاریخ دو مقدار متفاوت ثبت کرده باشد، آن کد امن نیست.
    تکراری = رسمی[رسمی.duplicated(["scheme_code", "date"], keep=False)]
    متناقض = set()
    if not تکراری.empty:
        تعداد_مقادیر = تکراری.groupby(["scheme_code", "date"])["nav"].nunique()
        متناقض = {str(code) for code, _ in تعداد_مقادیر[تعداد_مقادیر > 1].index}

    آخرین_داده = (
        داده.sort_values(["scheme_code", "date"])
        .drop_duplicates("scheme_code", keep="last")
        .set_index("scheme_code")
    )
    آخرین_رسمی = (
        رسمی.sort_values(["scheme_code", "date"])
        .drop_duplicates("scheme_code", keep="last")
        .set_index("scheme_code")
    )

    تطبیق_شده = []
    اختلاف_ها = []
    for کد in sorted(expected):
        if کد in متناقض:
            اختلاف_ها.append({"scheme_code": کد, "reason": "مقادیر متناقض در فایل رسمی AMFI"})
            continue
        if کد not in آخرین_داده.index:
            اختلاف_ها.append({"scheme_code": کد, "reason": "NAV در منبع اصلی موجود نیست"})
            continue
        if کد not in آخرین_رسمی.index:
            اختلاف_ها.append({"scheme_code": کد, "reason": "کد در فایل رسمی AMFI پیدا نشد"})
            continue

        ردیف_منبع = آخرین_داده.loc[کد]
        ردیف_رسمی = آخرین_رسمی.loc[کد]
        تاریخ_منبع = pd.Timestamp(ردیف_منبع["date"]).normalize()
        تاریخ_رسمی = pd.Timestamp(ردیف_رسمی["date"]).normalize()
        مقدار_منبع = float(ردیف_منبع["nav"])
        مقدار_رسمی = float(ردیف_رسمی["nav"])

        if تاریخ_منبع != تاریخ_رسمی:
            علت = "تاریخ آخرین NAV با AMFI یکسان نیست"
        elif abs(مقدار_منبع - مقدار_رسمی) > tolerance:
            علت = "مقدار آخرین NAV با AMFI یکسان نیست"
        else:
            تطبیق_شده.append(کد)
            continue

        اختلاف_ها.append({
            "scheme_code": کد,
            "reason": علت,
            "source_date": تاریخ_منبع.strftime("%Y-%m-%d"),
            "amfi_date": تاریخ_رسمی.strftime("%Y-%m-%d"),
            "source_nav": مقدار_منبع,
            "amfi_nav": مقدار_رسمی,
        })

    نسبت_تطبیق = len(تطبیق_شده) / len(expected) if expected else 0
    گزارش = {
        "official_source": "AMFI NAVAll.txt",
        "expected_funds": len(expected),
        "matched_funds": len(تطبیق_شده),
        "mismatched_funds": len(اختلاف_ها),
        "match_ratio": round(نسبت_تطبیق, 4),
        "tolerance": tolerance,
        "mismatches": اختلاف_ها,
        "checked_at_india": india_today().strftime("%Y-%m-%d"),
    }

    if نسبت_تطبیق < minimum_match_ratio:
        # گزارش را پیش از توقف چاپ می‌کنیم تا علت مغایرت‌ها در لاگ GitHub Actions بماند.
        شمارش_علت = (
            pd.Series([ردیف["reason"] for ردیف in اختلاف_ها])
            .value_counts()
            .to_dict()
        )
        print("گزارش تفصیلی تطبیق NAV با AMFI:")
        print("تعداد مورد انتظار:", len(expected))
        print("تطبیق موفق:", len(تطبیق_شده))
        print("تعداد مغایرت:", len(اختلاف_ها))
        print("دسته‌بندی علت‌ها:", شمارش_علت)
        print("نمونه مغایرت‌ها (حداکثر ۳۰ مورد):")
        for ردیف in اختلاف_ها[:30]:
            print(ردیف)
        raise ValueError(
            "تطبیق NAV با AMFI فقط "
            + str(round(نسبت_تطبیق * 100, 1))
            + " درصد موفق بود؛ انتشار داده جدید متوقف شد."
        )

    داده = داده[داده["scheme_code"].isin(تطبیق_شده)].copy()
    if داده.empty:
        raise ValueError("هیچ صندوقی پس از تطبیق با AMFI باقی نماند.")
    return داده.reset_index(drop=True), گزارش


# توضیح: این تابع وظیفه «validate nav data» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def validate_nav_data(nav, expected_codes=None, as_of_date=None,
                      max_staleness_days=MAX_NAV_STALENESS_DAYS):
    """Return only defensible NAV observations plus a transparent QA report."""
    if not isinstance(nav, pd.DataFrame) or nav.empty:
        raise ValueError("تاریخچه NAV خالی است.")
    required = {"scheme_code", "scheme_name", "date", "nav"}
    missing = required.difference(nav.columns)
    if missing:
        raise ValueError("ستون‌های ضروری NAV ناقص است: " + ", ".join(sorted(missing)))

    data = nav.copy()
    received_rows = len(data)
    data["scheme_code"] = data["scheme_code"].map(normalize_scheme_code)
    data["date"] = pd.to_datetime(data["date"], errors="coerce")
    data["nav"] = pd.to_numeric(data["nav"], errors="coerce")
    data["nav"] = data["nav"].replace([np.inf, -np.inf], np.nan)

    invalid_code = data["scheme_code"].isna()
    invalid_value = data["date"].isna() | data["nav"].isna() | (data["nav"] <= 0)
    invalid_name = data["scheme_name"].isna() | data["scheme_name"].astype(str).str.strip().eq("")
    invalid_rows = int((invalid_code | invalid_value | invalid_name).sum())
    data = data.loc[~(invalid_code | invalid_value | invalid_name)].copy()

    if expected_codes is not None:
        expected = {normalize_scheme_code(x) for x in expected_codes}
        expected.discard(None)
        unexpected = set(data["scheme_code"]) - expected
        data = data[data["scheme_code"].isin(expected)].copy()
    else:
        unexpected = set()

    today = pd.Timestamp(as_of_date) if as_of_date is not None else india_today()
    if today.tzinfo is not None:
        today = today.tz_localize(None)
    today = today.normalize()
    future_mask = data["date"].dt.normalize() > today
    future_rows = int(future_mask.sum())
    data = data.loc[~future_mask].copy()

    # Conflicting values for the same scheme/date are not safe to choose between.
    duplicate_mask = data.duplicated(["scheme_code", "date"], keep=False)
    conflicting_codes = set()
    if duplicate_mask.any():
        duplicate_rows = data.loc[duplicate_mask]
        spreads = duplicate_rows.groupby(["scheme_code", "date"])["nav"].agg(
            lambda values: (values.max() - values.min()) / values.median()
            if values.median() > 0 else math.inf
        )
        bad_keys = spreads[spreads > 0.001].index
        conflicting_codes = {str(code) for code, _ in bad_keys}
        data = data[~data["scheme_code"].isin(conflicting_codes)].copy()
        data = data.drop_duplicates(["scheme_code", "date"], keep="last")

    data = data.sort_values(["scheme_code", "date"]).reset_index(drop=True)

    # A single >50% daily NAV move is quarantined rather than silently corrected.
    suspicious_codes = set()
    suspicious_reasons = {}
    for code, group in data.groupby("scheme_code", sort=False):
        changes = group["nav"].pct_change().replace([np.inf, -np.inf], np.nan)
        large = changes[changes.abs() > MAX_SUSPICIOUS_DAILY_MOVE]
        if not large.empty:
            suspicious_codes.add(str(code))
            suspicious_reasons[str(code)] = (
                "تغییر روزانه NAV بیش از ۵۰٪؛ نیازمند بررسی منبع"
            )
    if suspicious_codes:
        data = data[~data["scheme_code"].isin(suspicious_codes)].copy()

    latest_by_fund = data.groupby("scheme_code")["date"].max()
    stale_codes = {
        str(code) for code, last_date in latest_by_fund.items()
        if (today - pd.Timestamp(last_date).normalize()).days > max_staleness_days
    }
    if stale_codes:
        data = data[~data["scheme_code"].isin(stale_codes)].copy()

    if data.empty:
        raise ValueError(
            "پس از کنترل تاریخ، مقدار NAV، کد صندوق، داده تکراری و جهش‌های مشکوک، "
            "هیچ صندوق دارای داده معتبر و به‌روز باقی نماند."
        )

    report = {
        "received_rows": int(received_rows),
        "valid_rows": int(len(data)),
        "invalid_rows_removed": invalid_rows,
        "future_rows_removed": future_rows,
        "unexpected_scheme_codes": sorted(unexpected),
        "conflicting_duplicate_scheme_codes": sorted(conflicting_codes),
        "suspicious_jump_scheme_codes": sorted(suspicious_codes),
        "suspicious_jump_reasons": suspicious_reasons,
        "stale_scheme_codes": sorted(stale_codes),
        "valid_funds": int(data["scheme_code"].nunique()),
        "latest_nav_date": data["date"].max().strftime("%Y-%m-%d"),
        "checked_at_india": today.strftime("%Y-%m-%d"),
    }
    return data.reset_index(drop=True), report



# توضیح: این تابع وظیفه «دلیل تحلیل نشدن» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def دلیل_تحلیل_نشدن(کد, گزارش_NAV, کدهای_NAV_معتبر):
    """علت واقعی خارج ماندن یک صندوق از تحلیل را از گزارش کنترل کیفیت مشخص می‌کند."""
    کد = normalize_scheme_code(کد)
    کدهای_NAV_معتبر = {normalize_scheme_code(x) for x in کدهای_NAV_معتبر}

    مشکوک = set(گزارش_NAV.get("suspicious_jump_scheme_codes", []))
    متناقض = set(گزارش_NAV.get("conflicting_duplicate_scheme_codes", []))
    قدیمی = set(گزارش_NAV.get("stale_scheme_codes", []))

    if کد in مشکوک:
        return گزارش_NAV.get("suspicious_jump_reasons", {}).get(
            کد, "جهش غیرعادی در NAV؛ نیازمند بررسی منبع"
        )
    if کد in متناقض:
        return "برای یک تاریخ NAV متناقض دریافت شده و صندوق قرنطینه شده است."
    if کد in قدیمی:
        return "آخرین NAV صندوق بیش از حد قدیمی است."
    if کد not in کدهای_NAV_معتبر:
        return "NAV معتبر برای این صندوق دریافت نشده یا داده آن در کنترل کیفیت کنار گذاشته شده است."
    return "تاریخچه سه‌ساله یا تعداد نقاط NAV برای محاسبه شاخص‌های لازم کافی نیست."


# توضیح: این تابع وظیفه «validate aum data» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def validate_aum_data(aum, expected_codes=None, as_of_date=None,
                      max_staleness_days=MAX_NAV_STALENESS_DAYS):
    """Keep only positive, finite, fresh AUM observations with unambiguous IDs."""
    if not isinstance(aum, pd.DataFrame) or aum.empty:
        return pd.DataFrame(columns=["scheme_code", "aum_cr", "aum_as_of"]), {
            "valid_aum_funds": 0, "invalid_aum_rows": 0, "stale_aum_funds": [],
        }
    required = {"scheme_code", "aum_cr", "aum_as_of"}
    missing = required.difference(aum.columns)
    if missing:
        raise ValueError("ستون‌های ضروری AUM ناقص است: " + ", ".join(sorted(missing)))
    data = aum.copy()
    data["scheme_code"] = data["scheme_code"].map(normalize_scheme_code)
    data["aum_cr"] = pd.to_numeric(data["aum_cr"], errors="coerce")
    data["aum_as_of"] = pd.to_datetime(data["aum_as_of"], errors="coerce")
    invalid = (
        data["scheme_code"].isna() | data["aum_cr"].isna()
        | ~np.isfinite(data["aum_cr"].fillna(0))
        | (data["aum_cr"] <= 0) | data["aum_as_of"].isna()
    )
    invalid_count = int(invalid.sum())
    data = data.loc[~invalid].copy()
    if expected_codes is not None:
        expected = {normalize_scheme_code(x) for x in expected_codes}
        expected.discard(None)
        data = data[data["scheme_code"].isin(expected)].copy()
    today = pd.Timestamp(as_of_date) if as_of_date is not None else india_today()
    if today.tzinfo is not None:
        today = today.tz_localize(None)
    today = today.normalize()
    data = data[data["aum_as_of"].dt.normalize() <= today].copy()
    stale_codes = set()
    for code, group in data.groupby("scheme_code"):
        if group["aum_as_of"].max().normalize() < today - pd.Timedelta(days=max_staleness_days):
            stale_codes.add(str(code))
    data = data[~data["scheme_code"].isin(stale_codes)].copy()
    conflicts = data.groupby(["scheme_code", "aum_as_of"])["aum_cr"].nunique()
    conflict_codes = {str(code) for code, _ in conflicts[conflicts > 1].index}
    if conflict_codes:
        data = data[~data["scheme_code"].isin(conflict_codes)].copy()
    data = data.sort_values("aum_as_of").drop_duplicates("scheme_code", keep="last")
    data["aum_as_of"] = data["aum_as_of"].dt.strftime("%Y-%m-%d")
    report = {
        "valid_aum_funds": int(data["scheme_code"].nunique()),
        "invalid_aum_rows": invalid_count,
        "stale_aum_funds": sorted(stale_codes),
        "conflicting_aum_funds": sorted(conflict_codes),
        "aum_as_of": data["aum_as_of"].max() if not data.empty else None,
    }
    return data.reset_index(drop=True), report


# توضیح: این تابع وظیفه «validate snapshot payload» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def validate_snapshot_payload(payload, max_staleness_days=MAX_NAV_STALENESS_DAYS):
    """Reject malformed, stale, duplicated, or numerically impossible snapshots."""
    if not isinstance(payload, dict):
        raise ValueError("ساختار فایل داده روزانه معتبر نیست.")
    missing = REQUIRED_SNAPSHOT_FIELDS.difference(payload)
    if missing:
        raise ValueError("فیلدهای ضروری فایل داده ناقص است: " + ", ".join(sorted(missing)))
    if not isinstance(payload["results"], list) or not payload["results"]:
        raise ValueError("فایل داده روزانه هیچ نتیجه‌ای ندارد.")

    try:
        updated = pd.Timestamp(payload["updated_at_utc"])
        as_of = pd.Timestamp(payload["metrics_as_of"])
    except Exception as exc:
        raise ValueError("تاریخ به‌روزرسانی یا تاریخ محاسبات معتبر نیست.") from exc
    if pd.isna(updated) or pd.isna(as_of):
        raise ValueError("تاریخ فایل داده نامعتبر است.")
    if updated.tzinfo is None:
        updated = updated.tz_localize("UTC")
    today = india_today()
    if as_of.normalize() > today:
        raise ValueError("تاریخ محاسبات فایل در آینده قرار دارد.")
    if (today - as_of.normalize()).days > max_staleness_days:
        raise ValueError("داده روزانه بیش از حد مجاز قدیمی است؛ به‌روزرسانی جدید لازم است.")

    results = pd.DataFrame(payload["results"])
    missing_result = REQUIRED_RESULT_FIELDS.difference(results.columns)
    if missing_result:
        raise ValueError("ستون‌های ضروری نتایج ناقص است: " + ", ".join(sorted(missing_result)))
    results["scheme_code"] = results["scheme_code"].map(normalize_scheme_code)
    if results["scheme_code"].isna().any():
        raise ValueError("در نتایج، کد صندوق نامعتبر وجود دارد.")
    if results["scheme_code"].duplicated().any():
        raise ValueError("در فایل داده، رکورد تکراری برای یک کد صندوق وجود دارد.")
    if results["scheme_name"].isna().any() or results["scheme_name"].astype(str).str.strip().eq("").any():
        raise ValueError("نام صندوق در بخشی از نتایج خالی است.")
    invalid_groups = set(results["fund_group"].dropna().astype(str)) - SUPPORTED_GROUPS
    if invalid_groups or results["fund_group"].isna().any():
        raise ValueError("گروه‌بندی ناشناخته یا خالی در نتایج وجود دارد.")

    if "nav_as_of" in results:
        nav_dates = pd.to_datetime(results["nav_as_of"], errors="coerce")
        if nav_dates.isna().any() or (nav_dates.dt.normalize() > as_of.normalize()).any():
            raise ValueError("تاریخ آخرین NAV هر صندوق معتبر نیست.")
        if "nav_lag_days" in results:
            lag = pd.to_numeric(results["nav_lag_days"], errors="coerce")
            expected_lag = (as_of.normalize() - nav_dates.dt.normalize()).dt.days
            if lag.isna().any() or (lag < 0).any() or (lag != expected_lag).any():
                raise ValueError("فاصله تاریخ NAV تا تاریخ مرجع محاسبات معتبر نیست.")

    numeric_columns = [
        "return_1w", "return_1m", "return_3m", "return_6m", "return_1y",
        "return_3y", "volatility", "max_drawdown", "sharpe", "sortino",
        "alpha", "beta", "aum_cr",
    ]
    for column in numeric_columns:
        if column in results:
            values = pd.to_numeric(results[column], errors="coerce")
            raw_present = results[column].notna()
            if (raw_present & values.isna()).any():
                raise ValueError("مقدار غیرعددی در ستون " + column + " وجود دارد.")
            finite = values.dropna().map(math.isfinite)
            if not finite.all():
                raise ValueError("مقدار بی‌نهایت در ستون " + column + " وجود دارد.")
    for column in ["volatility", "aum_cr"]:
        if column in results:
            values = pd.to_numeric(results[column], errors="coerce")
            if (values.dropna() < 0).any():
                raise ValueError("مقدار منفی در ستون " + column + " وجود دارد.")
    if "max_drawdown" in results:
        drawdown = pd.to_numeric(results["max_drawdown"], errors="coerce").dropna()
        if ((drawdown < -1.000001) | (drawdown > 0.000001)).any():
            raise ValueError("مقدار افت سرمایه خارج از بازه منطقی است.")
    for column in [c for c in results.columns if c.endswith("_score")]:
        values = pd.to_numeric(results[column], errors="coerce").dropna()
        if ((values < 0) | (values > 100)).any():
            raise ValueError("امتیاز خارج از بازه صفر تا صد در ستون " + column + " وجود دارد.")

    counts = ["source_funds", "eligible_funds", "analyzed_funds"]
    for field in counts:
        try:
            value = int(payload[field])
        except (TypeError, ValueError):
            raise ValueError("آمار تعداد صندوق‌ها معتبر نیست: " + field)
        if value < 0:
            raise ValueError("آمار تعداد صندوق‌ها نمی‌تواند منفی باشد: " + field)
    if int(payload["analyzed_funds"]) != len(results):
        raise ValueError("تعداد صندوق‌های اعلام‌شده با تعداد رکوردهای فایل یکسان نیست.")
    if int(payload["eligible_funds"]) < int(payload["analyzed_funds"]):
        raise ValueError("تعداد تحلیل‌شده از تعداد واجد شرایط بیشتر است.")
    return payload
