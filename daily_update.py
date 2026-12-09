# -*- coding: utf-8 -*-
# ============================================================
# نقش این فایل: اجرای فرایند به‌روزرسانی داده‌ها و تولید فایل خروجی روزانه
# بالای هر تابع و کلاس، توضیح فارسی درباره مسئولیت آن آمده است.
# اولویت در اصلاح این فایل، حفظ رفتار و نتیجه محاسبات فعلی است.
# ============================================================

# به‌روزرسانی خودکار روزانه داده‌های صندوق‌ها
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from simple_data import دریافت_صندوق_ها, انتخاب_صندوق_ها, دریافت_nav, دریافت_دارایی_تحت_مدیریت
from simple_metrics import محاسبه_شاخص_ها, دریافت_آلفا_بتا_از_سرویس
from simple_ranking import رتبه_بندی
from simple_validation import (
    normalize_scheme_code,
    validate_fund_metadata,
    validate_nav_data,
    validate_aum_data,
    validate_snapshot_payload,
    دلیل_تحلیل_نشدن,
)


# توضیح: این تابع وظیفه «دریافت آلفا بتا با حافظه» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def دریافت_آلفا_بتا_با_حافظه(کدهای_صندوق, تصویر_قبلی, اکنون=None):
    """مقادیر معتبر آلفا/بتا را تا هفت روز نگه می‌دارد و فقط داده‌های لازم را می‌گیرد."""
    اکنون = pd.Timestamp.now(tz="UTC") if اکنون is None else pd.Timestamp(اکنون)
    if اکنون.tzinfo is None:
        اکنون = اکنون.tz_localize("UTC")

    زمان_قبلی = (
        تصویر_قبلی.get("alpha_beta_updated_at")
        or تصویر_قبلی.get("updated_at_utc")
    )
    try:
        تاریخ_قبلی = pd.to_datetime(زمان_قبلی, utc=True)
        حافظه_تازه = pd.Timedelta(0) <= اکنون - تاریخ_قبلی <= pd.Timedelta(days=7)
    except (TypeError, ValueError):
        حافظه_تازه = False

    داده_قبلی = pd.DataFrame(تصویر_قبلی.get("results", []))
    قبلی = {}
    if not داده_قبلی.empty and "scheme_code" in داده_قبلی.columns:
        داده_قبلی["scheme_code"] = داده_قبلی["scheme_code"].map(normalize_scheme_code)
        قبلی = {
            str(ردیف["scheme_code"]): ردیف.to_dict()
            for _, ردیف in داده_قبلی.iterrows()
            if ردیف["scheme_code"] is not None
        }

    کدهای_معتبر_قبلی = {
        کد for کد, ردیف in قبلی.items()
        if pd.notna(ردیف.get("alpha")) and pd.notna(ردیف.get("beta"))
    }
    کدهای_درخواست = [
        کد for کد in کدهای_صندوق
        if not (حافظه_تازه and کد in کدهای_معتبر_قبلی)
    ]

    if کدهای_درخواست:
        داده_جدید = دریافت_آلفا_بتا_از_سرویس(کدهای_درخواست, افق="3Y")
        جدید = {
            str(ردیف["scheme_code"]): ردیف.to_dict()
            for _, ردیف in داده_جدید.iterrows()
        }
    else:
        جدید = {}

    ستون_ها = [
        "alpha", "beta", "alpha_beta_sample_count",
        "alpha_beta_benchmark", "alpha_beta_as_of",
        "alpha_beta_source", "alpha_beta_error"
    ]
    خروجی = []

    for کد in کدهای_صندوق:
        قبلی_این_صندوق = قبلی.get(کد, {})
        از_حافظه = حافظه_تازه and کد in کدهای_معتبر_قبلی
        منبع = قبلی_این_صندوق if از_حافظه else جدید.get(کد, {})
        ردیف = {"scheme_code": کد}
        مقدار_قدیمی_استفاده_شد = False

        for ستون in ستون_ها:
            مقدار = منبع.get(ستون)
            خالی = مقدار is None or pd.isna(مقدار) or str(مقدار).strip() == ""
            if خالی and ستون in قبلی_این_صندوق:
                مقدار_قبلی = قبلی_این_صندوق[ستون]
                if مقدار_قبلی is not None and not pd.isna(مقدار_قبلی) and str(مقدار_قبلی).strip() != "":
                    مقدار = مقدار_قبلی
                    if ستون in ["alpha", "beta"] and not از_حافظه:
                        مقدار_قدیمی_استفاده_شد = True
            ردیف[ستون] = مقدار

        خطا = ردیف["alpha_beta_error"]
        خطا_خالی = خطا is None or pd.isna(خطا) or str(خطا).strip() == ""
        if pd.notna(ردیف["alpha"]) and pd.notna(ردیف["beta"]):
            if مقدار_قدیمی_استفاده_شد and خطا_خالی:
                ردیف["alpha_beta_error"] = "به‌دلیل نبود داده تازه، مقدار قبلی حفظ شد."
            elif not مقدار_قدیمی_استفاده_شد:
                ردیف["alpha_beta_error"] = ""
        elif خطا_خالی:
            ردیف["alpha_beta_error"] = "داده آلفا یا بتا در دسترس نیست"

        خروجی.append(ردیف)

    زمان_به_روزرسانی = زمان_قبلی if حافظه_تازه and زمان_قبلی else اکنون.isoformat()
    return pd.DataFrame(خروجی), زمان_به_روزرسانی, len(کدهای_درخواست)


# توضیح: نقطه شروع اجرای این بخش است و مراحل اصلی را به ترتیب اجرا می‌کند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def main():
    مسیر = Path("data/latest_snapshot.json")
    try:
        with مسیر.open("r", encoding="utf-8") as فایل:
            تصویر_قبلی = json.load(فایل)
    except (OSError, json.JSONDecodeError):
        تصویر_قبلی = {}

    print("دریافت فهرست صندوق‌ها...")
    همه_صندوق_ها = validate_fund_metadata(دریافت_صندوق_ها())
    واجد_شرایط = انتخاب_صندوق_ها(همه_صندوق_ها)
    if واجد_شرایط.empty:
        raise RuntimeError("هیچ صندوق واجد شرایطی پیدا نشد.")

    print(f"دریافت NAV برای {len(واجد_شرایط)} صندوق...")
    کدهای_واجد_شرایط = واجد_شرایط["scheme_code"].astype(str).tolist()
    nav = دریافت_nav(کدهای_واجد_شرایط)
    nav, گزارش_کیفیت_NAV = validate_nav_data(
        nav,
        expected_codes=کدهای_واجد_شرایط,
    )
    print("گزارش کنترل کیفیت NAV:", json.dumps(گزارش_کیفیت_NAV, ensure_ascii=False))
    شاخص_ها = محاسبه_شاخص_ها(nav)
    if شاخص_ها.empty:
        raise RuntimeError("شاخص معتبری از NAV دریافت نشد.")

    شاخص_ها["scheme_code"] = شاخص_ها["scheme_code"].map(normalize_scheme_code)
    گروه_ها = واجد_شرایط[["scheme_code", "fund_group"]].copy()
    گروه_ها["scheme_code"] = گروه_ها["scheme_code"].map(normalize_scheme_code)
    شاخص_ها = شاخص_ها.merge(گروه_ها.drop_duplicates("scheme_code"), on="scheme_code", how="left")

    print("دریافت دارایی تحت مدیریت از گزارش روزانه AMFI...")
    try:
        دارایی_تحت_مدیریت = دریافت_دارایی_تحت_مدیریت(
            واجد_شرایط["scheme_code"].astype(str).tolist()
        )
        دارایی_تحت_مدیریت, گزارش_کیفیت_AUM = validate_aum_data(
            دارایی_تحت_مدیریت,
            expected_codes=واجد_شرایط["scheme_code"].astype(str).tolist(),
        )
    except Exception as خطای_دارایی:
        print("هشدار: دریافت AUM ناموفق بود؛ رتبه‌بندی بدون این معیار انجام می‌شود: " + str(خطای_دارایی))
        دارایی_تحت_مدیریت = pd.DataFrame(columns=["scheme_code", "aum_cr", "aum_as_of"])
        گزارش_کیفیت_AUM = {"valid_aum_funds": 0, "error": str(خطای_دارایی)}
    شاخص_ها = شاخص_ها.merge(دارایی_تحت_مدیریت, on="scheme_code", how="left")

    # ابتدا رتبه‌بندی همه صندوق‌ها را انجام می‌دهیم.
    نتیجه = رتبه_بندی(شاخص_ها, ستون_گروه="fund_group")

    # اطلاعات طرح و نوع معامله را نیز به فایل نهایی اضافه می‌کنیم.
    ستون_های_طرح = [
        ستون for ستون in [
            "scheme_code", "scheme_plan", "scheme_option", "scheme_type",
            "category_sub", "is_etf", "trading_type", "source"
        ] if ستون in واجد_شرایط.columns
    ]
    اطلاعات_طرح = واجد_شرایط[ستون_های_طرح].copy()
    اطلاعات_طرح["scheme_code"] = اطلاعات_طرح["scheme_code"].map(normalize_scheme_code)
    نتیجه["scheme_code"] = نتیجه["scheme_code"].map(normalize_scheme_code)
    نتیجه = نتیجه.merge(اطلاعات_طرح.drop_duplicates("scheme_code"), on="scheme_code", how="left")

    # آلفا و بتا را برای همه صندوق‌های تحلیل‌شده می‌گیریم، نه فقط پنج پیشنهاد.
    کدهای_همه_صندوق_ها = نتیجه["scheme_code"].astype(str).tolist()
    print(f"بررسی آلفا و بتا برای {len(کدهای_همه_صندوق_ها)} صندوق...")
    آلفا_بتا, زمان_آلفا_بتا, تعداد_درخواست_آلفا_بتا = دریافت_آلفا_بتا_با_حافظه(
        کدهای_همه_صندوق_ها, تصویر_قبلی
    )
    print(
        "درخواست تازه آلفا/بتا:", تعداد_درخواست_آلفا_بتا,
        "؛ استفاده از مقادیر معتبر قبلی:", len(کدهای_همه_صندوق_ها) - تعداد_درخواست_آلفا_بتا
    )

    تعداد_آلفا = int(آلفا_بتا["alpha"].notna().sum())
    تعداد_بتا = int(آلفا_بتا["beta"].notna().sum())
    print("صندوق‌های دارای آلفا:", تعداد_آلفا, "/", len(کدهای_همه_صندوق_ها))
    print("صندوق‌های دارای بتا:", تعداد_بتا, "/", len(کدهای_همه_صندوق_ها))

    خطاهای_آلفا_بتا = آلفا_بتا[
        آلفا_بتا["alpha_beta_error"].astype(str).str.strip().ne("")
    ]
    for _, ردیف_خطا in خطاهای_آلفا_بتا.iterrows():
        print("هشدار آلفا/بتا برای", ردیف_خطا["scheme_code"], ":", ردیف_خطا["alpha_beta_error"])

    آلفا_بتا["scheme_code"] = آلفا_بتا["scheme_code"].map(normalize_scheme_code)
    نتیجه = نتیجه.merge(آلفا_بتا, on="scheme_code", how="left")

    for ستون in ["alpha", "beta"]:
        if ستون not in نتیجه.columns:
            نتیجه[ستون] = None

    تاریخ_شاخص = str(نتیجه["metrics_as_of"].dropna().max())
    آمار_گروه = واجد_شرایط.groupby("fund_group")["scheme_code"].nunique().to_dict()

    # صندوق‌های واجد شرایطی که به دلیل سابقه یا تازگی ناکافی NAV تحلیل نشدند.
    کدهای_تحلیل_شده = set(نتیجه["scheme_code"].astype(str))
    تحلیل_نشده = واجد_شرایط[
        ~واجد_شرایط["scheme_code"].astype(str).isin(کدهای_تحلیل_شده)
    ]
    کدهای_NAV_معتبر = set(nav["scheme_code"].astype(str))
    فهرست_تحلیل_نشده = [
        {
            "scheme_code": str(ردیف["scheme_code"]),
            "scheme_name": str(ردیف["scheme_name"]),
            "fund_group": str(ردیف["fund_group"]),
            "reason": دلیل_تحلیل_نشدن(
                ردیف["scheme_code"], گزارش_کیفیت_NAV, کدهای_NAV_معتبر
            )
        }
        for _, ردیف in تحلیل_نشده.iterrows()
    ]

    تعداد_ETF = int(واجد_شرایط["is_etf"].sum()) if "is_etf" in واجد_شرایط.columns else 0
    تعداد_غیر_ETF = int(len(واجد_شرایط) - تعداد_ETF)
    from zoneinfo import ZoneInfo
    زمان_هند = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()

    خروجی = {
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "updated_at_india": زمان_هند,
        "metrics_as_of": تاریخ_شاخص,
        "source_funds": int(همه_صندوق_ها["scheme_code"].nunique()),
        "eligible_funds": int(واجد_شرایط["scheme_code"].nunique()),
        "etf_funds": تعداد_ETF,
        "non_etf_funds": تعداد_غیر_ETF,
        "etf_classification_method": "تشخیص از نام رسمی طرح AMFI؛ طرح‌های ETF Fund of Fund در گروه غیر ETF قرار می‌گیرند",
        "analyzed_funds": int(نتیجه["scheme_code"].nunique()),
        "not_analyzed_count": int(len(تحلیل_نشده)),
        "not_analyzed_funds": فهرست_تحلیل_نشده,
        "funds_with_metrics": int(نتیجه["scheme_code"].nunique()),
        "funds_with_nav": int(nav["scheme_code"].nunique()),
        "nav_funds_received": int(nav["scheme_code"].nunique()),
        "alpha_beta_updated_at": زمان_آلفا_بتا,
        "alpha_received": int(نتیجه["alpha"].notna().sum()),
        "beta_received": int(نتیجه["beta"].notna().sum()),
        "alpha_beta_errors": [
            {"scheme_code": str(ردیف["scheme_code"]), "error": str(ردیف["alpha_beta_error"])}
            for _, ردیف in خطاهای_آلفا_بتا.iterrows()
        ],
        "aum_available": int(نتیجه["aum_cr"].notna().sum()) if "aum_cr" in نتیجه.columns else 0,
        "aum_as_of": str(نتیجه["aum_as_of"].dropna().max()) if "aum_as_of" in نتیجه.columns and not نتیجه["aum_as_of"].dropna().empty else "نامشخص",
        "group_counts": {str(k): int(v) for k, v in آمار_گروه.items()},
        "nav_quality": گزارش_کیفیت_NAV,
        "aum_quality": گزارش_کیفیت_AUM,
        "results": json.loads(نتیجه.to_json(orient="records", force_ascii=False, date_format="iso"))
    }

    # فایل قبلی فقط پس از اعتبارسنجی کامل جایگزین می‌شود؛ اجرای ناقص snapshot سالم را خراب نمی‌کند.
    validate_snapshot_payload(خروجی)
    مسیر.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=مسیر.parent, delete=False) as فایل_موقت:
        json.dump(خروجی, فایل_موقت, ensure_ascii=False, indent=2, allow_nan=False)
        فایل_موقت.write("\n")
        مسیر_موقت = فایل_موقت.name
    os.replace(مسیر_موقت, مسیر)
    print(f"Snapshot validated and saved: {مسیر}; metrics date: {تاریخ_شاخص}; rows: {len(نتیجه)}")


if __name__ == "__main__":
    main()
