# -*- coding: utf-8 -*-
# ============================================================
# نقش این فایل: دریافت و آماده‌سازی اطلاعات صندوق‌ها و تاریخچه NAV
# بالای هر تابع و کلاس، توضیح فارسی درباره مسئولیت آن آمده است.
# اولویت در اصلاح این فایل، حفظ رفتار و نتیجه محاسبات فعلی است.
# ============================================================

# دریافت فهرست صندوق‌ها و تاریخچه NAV از منبع داده

import time
import io
import re
import requests
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from threading import Lock, local

آدرس_اصلی = "https://api.tigzig.com/mf/v1"

# گروه‌های استاندارد را دقیق تشخیص می‌دهیم تا دسته‌هایی مثل Large & Mid Cap
# به‌اشتباه با Mid Cap یکی نشوند. دسته‌های بخشی، موضوعی و کالایی نیز جدا هستند.
گروه_ها = {
    "Equity - Large Cap": ["large cap", "large cap fund"],
    "Equity - Mid Cap": ["mid cap", "mid cap fund"],
    "Equity - Small Cap": ["small cap", "small cap fund"],
    "Equity - Flexi Cap": ["flexi cap", "flexi cap fund"],
    "Equity - Multi Cap": ["multi cap", "multi cap fund"],
    "Equity - Focused": ["focused", "focused fund", "focused equity fund"],
    "Equity - Large & Mid Cap": ["large mid cap", "large and mid cap", "large mid cap fund", "large and mid cap fund"],
    "Equity - Value": ["value", "value fund"],
    "Equity - Contra": ["contra", "contra fund"],
    "Equity - ELSS": ["elss", "elss fund", "equity linked savings scheme"],
    "Equity - Dividend Yield": ["dividend yield", "dividend yield fund"],
    "Debt - Overnight": ["overnight", "overnight fund"],
    "Debt - Liquid": ["liquid", "liquid fund"],
    "Debt - Ultra Short Duration": ["ultra short duration", "ultra short duration fund"],
    "Debt - Low Duration": ["low duration", "low duration fund"],
    "Debt - Money Market": ["money market", "money market fund"],
    "Debt - Short Duration": ["short duration", "short duration fund"],
    "Debt - Medium Duration": ["medium duration", "medium duration fund"],
    "Debt - Medium to Long Duration": ["medium to long duration", "medium to long duration fund"],
    "Debt - Long Duration": ["long duration", "long duration fund"],
    "Debt - Dynamic Bond": ["dynamic bond", "dynamic bond fund"],
    "Debt - Corporate Bond": ["corporate bond", "corporate bond fund"],
    "Debt - Credit Risk": ["credit risk", "credit risk fund"],
    "Debt - Banking and PSU": ["banking and psu", "banking and psu fund"],
    "Debt - Gilt": ["gilt", "gilt fund"],
    "Debt - Gilt 10Y": ["gilt fund with 10 year constant duration", "gilt with 10 year constant duration"],
    "Debt - Floater": ["floater", "floater fund"],
    "Hybrid - Conservative": ["conservative", "conservative hybrid", "conservative hybrid fund"],
    "Hybrid - Balanced": ["balanced", "balanced hybrid", "balanced hybrid fund"],
    "Hybrid - Aggressive": ["aggressive", "aggressive hybrid", "aggressive hybrid fund"],
    "Hybrid - Dynamic Allocation": ["dynamic asset allocation", "dynamic asset allocation or balanced advantage", "balanced advantage"],
    "Hybrid - Multi Asset": ["multi asset allocation", "multi asset allocation fund"],
    "Hybrid - Equity Savings": ["equity savings", "equity savings fund"],
    "Hybrid - Arbitrage": ["arbitrage", "arbitrage fund"]
}


# توضیح: این تابع وظیفه «تمیزکردن نام» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def تمیزکردن_نام(مقدار):
    متن = str(مقدار).lower().strip()
    متن = re.sub(r"[^a-z0-9 ]", " ", متن)
    متن = " ".join(متن.split())

    # پیشوند گروه اصلی را حذف می‌کنیم تا تطبیق فقط با نام زیرگروه باشد.
    for پیشوند in ["equity scheme ", "debt scheme ", "hybrid scheme ", "other scheme ", "equity ", "debt ", "hybrid ", "other "]:
        if متن.startswith(پیشوند):
            متن = متن[len(پیشوند):].strip()
    return متن


# توضیح: این تابع وظیفه «پیدا کردن گروه» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def پیدا_کردن_گروه(نام_دسته, نام_صندوق=""):
    نام = تمیزکردن_نام(نام_دسته)
    نام_کامل = تمیزکردن_نام(str(نام_دسته) + " " + str(نام_صندوق))

    # ابتدا دسته‌های بخشی و موضوعی را از روی دسته رسمی تشخیص می‌دهیم.
    if "sectoral" in نام or "sector fund" in نام:
        return "Equity - Sectoral"
    if "thematic" in نام or "theme fund" in نام:
        return "Equity - Thematic"

    # صندوق‌های دارای هم‌زمان طلا و نقره باید در گروه ترکیبی قرار بگیرند.
    # این بررسی پیش از گروه‌های جداگانه طلا و نقره انجام می‌شود.
    طلا_دارد = "gold" in نام_کامل
    نقره_دارد = "silver" in نام_کامل
    if طلا_دارد and نقره_دارد:
        return "Other - Gold & Silver"

    # صندوق‌های طلا و نقره جدا از ETFهای شاخصی قرار می‌گیرند.
    if "gold" in نام or "gold fund" in نام_کامل or "gold etf" in نام_کامل:
        return "Other - Gold"
    if "silver" in نام or "silver fund" in نام_کامل or "silver etf" in نام_کامل:
        return "Other - Silver"
    if "index" in نام or "etf" in نام or "index" in نام_کامل or "etf" in نام_کامل:
        # شاخص‌های اوراق بدهی را از شاخص‌های سهامی جدا می‌کنیم.
        نام_صندوق_تمیز = تمیزکردن_نام(نام_صندوق)
        کلیدواژه_های_بدهی = [
            "bond", "gilt", "sdl", "g sec", "gsec", "treasury",
            "t bill", "liquid etf", "overnight etf", "money market"
        ]
        if any(کلیدواژه in نام_صندوق_تمیز for کلیدواژه in کلیدواژه_های_بدهی):
            return "Other - Debt Index"
        return "Other - Index"

    for گروه, نام_های_مجاز in گروه_ها.items():
        if نام in نام_های_مجاز:
            return گروه

    return None


# توضیح: این تابع وظیفه «تشخیص ETF» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def تشخیص_ETF(نام_صندوق):
    """ETF واقعی را از صندوق‌های سرمایه‌گذاری در ETF جدا می‌کند."""
    نام = str(نام_صندوق).lower()
    صندوق_در_صندوق = re.search(r"\bfof\b|\bfund\s+of\s+funds?\b", نام)
    دارای_نام_ETF = re.search(r"\betf\b", نام)
    # ETF باید در نام باشد و صندوق، صندوقِ صندوق‌ها (FoF) نباشد.
    return bool(دارای_نام_ETF and not صندوق_در_صندوق)


# توضیح: این تابع وظیفه «دریافت دارایی تحت مدیریت» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def دریافت_دارایی_تحت_مدیریت(کد_صندوق_ها):
    """
    دریافت AUM روزانه کل صندوق (همه طرح‌ها و گزینه‌ها) از داده AMFI.
    واحد مقدار خروجی: کرور روپیه هند.
    """
    آدرس = "https://api.tigzig.com/mf/v1/download/scheme_details_latest"
    پاسخ = requests.get(آدرس, params={"format": "csv.gz"}, timeout=120)
    پاسخ.raise_for_status()

    جزئیات = pd.read_csv(io.BytesIO(پاسخ.content), compression="gzip", low_memory=False)

    ستون_های_لازم = [
        "scheme_code", "amfi_daily_fund_aum_cr_all_plans", "amfi_daily_aum_date"
    ]
    ستون_های_گم_شده = [ستون for ستون in ستون_های_لازم if ستون not in جزئیات.columns]
    if ستون_های_گم_شده:
        raise ValueError("ستون‌های دارایی تحت مدیریت در منبع پیدا نشد: " + ", ".join(ستون_های_گم_شده))

    # شاخص رسمی اعلام‌شده در گزارش AMFI و سند صندوق را نیز نگه می‌داریم.
    ستون_های_شاخص_مرجع = [
        ستون for ستون in ["amfi_daily_benchmark", "ssd_benchmark_tier1_std"]
        if ستون in جزئیات.columns
    ]

    if "source" in جزئیات.columns:
        جزئیات = جزئیات[جزئیات["source"].astype(str).str.upper() == "MF"].copy()

    جزئیات["scheme_code"] = (
        جزئیات["scheme_code"].astype(str).str.replace(r"\.0$", "", regex=True)
    )
    جزئیات["aum_cr"] = pd.to_numeric(
        جزئیات["amfi_daily_fund_aum_cr_all_plans"], errors="coerce"
    )
    جزئیات["aum_as_of"] = pd.to_datetime(
        جزئیات["amfi_daily_aum_date"], errors="coerce"
    ).dt.strftime("%Y-%m-%d")

    کدها = [
        str(کد).strip().removesuffix(".0") for کد in کد_صندوق_ها
    ]
    ستون_های_خروجی = ["scheme_code", "aum_cr", "aum_as_of"] + ستون_های_شاخص_مرجع
    # ردیف‌های تکراری را اینجا حذف نمی‌کنیم؛ لایه اعتبارسنجی باید
    # مقادیر متناقض را شناسایی کند، نه اینکه یکی را تصادفی انتخاب کند.
    خروجی = جزئیات[جزئیات["scheme_code"].isin(کدها)][ستون_های_خروجی]

    return خروجی.reset_index(drop=True)


# توضیح: این تابع وظیفه «دریافت صندوق ها» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def دریافت_صندوق_ها():
    پاسخ = requests.get(
        آدرس_اصلی + "/download",
        params={"format": "latest"},
        timeout=60
    )
    پاسخ.raise_for_status()
    return pd.read_csv(io.StringIO(پاسخ.text))


# توضیح: این تابع وظیفه «انتخاب صندوق ها» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def انتخاب_صندوق_ها(صندوق_ها):
    داده = صندوق_ها.copy()

    ستون_های_لازم = [
        "scheme_code", "scheme_name", "is_active",
        "scheme_plan", "scheme_option", "scheme_type", "first_date"
    ]
    ستون_های_گم_شده = [ستون for ستون in ستون_های_لازم if ستون not in داده.columns]
    if ستون_های_گم_شده:
        raise ValueError("ستون‌های ضروری در فایل منبع پیدا نشد: " + ", ".join(ستون_های_گم_شده))

    # صندوق‌های فعال، باز و باسابقه را انتخاب می‌کنیم؛ ETFها می‌توانند طرح Other داشته باشند.
    فعال = داده["is_active"].astype(str).str.lower().isin(["true", "1", "yes"])
    مستقیم = داده["scheme_plan"].astype(str).str.lower().str.strip().eq("direct")
    رشد = داده["scheme_option"].astype(str).str.lower().str.strip().eq("growth")
    باز = داده["scheme_type"].astype(str).str.lower().str.contains("open ended", na=False)

    # برای محاسبه عملکرد سه‌ساله، صندوق باید حداقل سه سال سابقه داشته باشد.
    داده["first_date"] = pd.to_datetime(داده["first_date"], errors="coerce")
    تاریخ_مجاز = pd.Timestamp.now().normalize() - pd.DateOffset(years=3)
    سابقه = داده["first_date"].notna() & (داده["first_date"] <= تاریخ_مجاز)

    # نام ستون دسته‌بندی در نسخه‌های مختلف فایل ممکن است فرق کند.
    دسته_ها = pd.Series(index=داده.index, dtype="object")
    for ستون in ["scheme_sub_category", "category_sub", "scheme_category", "category"]:
        if ستون in داده.columns:
            مقدار_دسته = داده[ستون].replace(r"^\s*$", pd.NA, regex=True)
            دسته_ها = دسته_ها.combine_first(مقدار_دسته)

    if دسته_ها.isna().all():
        raise ValueError("ستون دسته‌بندی صندوق در فایل منبع پیدا نشد.")

    داده["fund_group"] = [
        پیدا_کردن_گروه(دسته, نام)
        for دسته, نام in zip(دسته_ها, داده["scheme_name"])
    ]

    # صندوق‌های فعال، باز و باسابقه؛ ETFها و صندوق‌های شاخصی ممکن است طرح Direct نداشته باشند.
    طرح_مجاز = مستقیم | (
        داده["fund_group"].astype(str).str.startswith("Other -")
        & داده["scheme_plan"].astype(str).str.lower().str.strip().isin(["other", "direct"])
    )
    گزینه_مجاز = رشد | (
        داده["fund_group"].astype(str).str.startswith("Other -")
        & داده["scheme_option"].astype(str).str.lower().str.strip().eq("other")
    )
    منبع_مجاز = (
        داده["source"].astype(str).str.upper().eq("MF")
        if "source" in داده.columns else pd.Series(True, index=داده.index)
    )
    انتخاب = فعال & طرح_مجاز & گزینه_مجاز & باز & سابقه & منبع_مجاز & داده["fund_group"].notna()

    نتیجه = داده[انتخاب].copy()
    نتیجه["scheme_code"] = نتیجه["scheme_code"].astype(str).str.replace(r"\.0$", "", regex=True)

    # ETF از روی نام رسمی طرح تشخیص داده می‌شود؛ صندوق‌های ETF Fund of Fund خود ETF نیستند.
    نتیجه["is_etf"] = نتیجه["scheme_name"].apply(تشخیص_ETF)
    نتیجه["trading_type"] = نتیجه["is_etf"].apply(
        lambda مقدار: "ETF؛ قابل معامله در بورس"
        if مقدار else "غیر ETF؛ صدور و ابطال از مسیر صندوق یا پلتفرم"
    )

    نتیجه = نتیجه.drop_duplicates("scheme_code")
    return نتیجه.reset_index(drop=True)


# توضیح: این تابع وظیفه «دریافت nav رسمی amfi» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def دریافت_nav_رسمی_amfi(کد_صندوق_ها):
    """دریافت آخرین NAV رسمی از فایل روزانه AMFI برای تطبیق مستقل."""
    آدرس = "https://portal.amfiindia.com/spages/NAVAll.txt"
    پاسخ = requests.get(آدرس, timeout=60)
    پاسخ.raise_for_status()

    کدهای_مجاز = {
        str(کد).strip().removesuffix(".0") for کد in کد_صندوق_ها
    }
    ردیف_ها = []

    for خط in پاسخ.text.splitlines():
        بخش_ها = خط.strip().split(";")
        if len(بخش_ها) < 8:
            continue

        کد = بخش_ها[0].strip()
        if کد not in کدهای_مجاز:
            continue

        ردیف_ها.append({
            "scheme_code": کد,
            "scheme_name": بخش_ها[3].strip(),
            "date": بخش_ها[7].strip(),
            "nav": بخش_ها[6].strip(),
        })

    جدول = pd.DataFrame(ردیف_ها)
    if جدول.empty:
        raise ValueError("هیچ‌یک از کدهای مورد بررسی در فایل رسمی AMFI پیدا نشد.")

    جدول["date"] = pd.to_datetime(
        جدول["date"], format="%d-%b-%Y", errors="coerce"
    )
    جدول["nav"] = pd.to_numeric(جدول["nav"], errors="coerce")
    return جدول


# برای جلوگیری از محدودیت نرخ درخواست Tigzig، شروع درخواست‌ها با فاصله انجام می‌شود.
# در صورت پاسخ 429 یا خطای موقت سرور، درخواست با مکث افزایشی تکرار خواهد شد.
قفل_NAV = Lock()
زمان_درخواست_بعدی_NAV = 0.0
نشست_محلی_NAV = local()
فاصله_درخواست_NAV = 2.0
حداکثر_تلاش_NAV = 6


# توضیح: این تابع وظیفه « دریافت یک بسته NAV» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def _دریافت_یک_بسته_NAV(دسته):
    global زمان_درخواست_بعدی_NAV

    if not hasattr(نشست_محلی_NAV, "نشست"):
        نشست_محلی_NAV.نشست = requests.Session()

    پاسخ = None
    for تلاش in range(حداکثر_تلاش_NAV):
        # فاصله بین شروع تمام درخواست‌ها، حتی درخواست‌های هم‌زمان، رعایت می‌شود.
        with قفل_NAV:
            اکنون = time.monotonic()
            صبر = max(0, زمان_درخواست_بعدی_NAV - اکنون)
            if صبر:
                time.sleep(صبر)
            زمان_درخواست_بعدی_NAV = time.monotonic() + فاصله_درخواست_NAV

        try:
            پاسخ = نشست_محلی_NAV.نشست.get(
                آدرس_اصلی + "/nav",
                params={"schemes": ",".join(دسته)},
                timeout=120
            )
            پاسخ.raise_for_status()
            break
        except requests.RequestException as خطا:
            وضعیت = getattr(getattr(خطا, "response", None), "status_code", None)
            وضعیت_موقت = وضعیت in (429, 500, 502, 503, 504) or وضعیت is None
            if not وضعیت_موقت or تلاش == حداکثر_تلاش_NAV - 1:
                raise

            # اگر سرویس Retry-After داده باشد، همان رعایت می‌شود؛
            # در غیر این صورت مکث نمایی از ۵ تا حداکثر ۸۰ ثانیه اعمال می‌شود.
            مقدار_انتظار = getattr(getattr(خطا, "response", None), "headers", {}).get("Retry-After")
            try:
                انتظار_سرویس = max(0.0, float(مقدار_انتظار))
            except (TypeError, ValueError):
                انتظار_سرویس = 0.0
            انتظار_پیش_فرض = min(5.0 * (2 ** تلاش), 80.0)
            انتظار = max(انتظار_سرویس, انتظار_پیش_فرض)
            print(
                f"خطای موقت در دریافت بسته NAV (وضعیت: {وضعیت}). "
                f"تلاش مجدد {تلاش + 2}/{حداکثر_تلاش_NAV} پس از {انتظار:.0f} ثانیه..."
            )
            time.sleep(انتظار)

    if پاسخ is None:
        raise RuntimeError("دریافت بسته NAV بدون پاسخ معتبر پایان یافت.")

    # اطلاعات همه صندوق‌ها را با حفظ ترتیب پاسخ منبع در یک فهرست جمع می‌کنیم.
    ردیف_ها = [
        {
            "scheme_code": str(صندوق["scheme_code"]),
            "scheme_name": صندوق.get("scheme_name", ""),
            "date": ردیف.get("date"),
            "nav": ردیف.get("nav")
        }
        for صندوق in پاسخ.json().get("schemes", [])
        for ردیف in صندوق.get("data", [])
    ]
    return ردیف_ها

# توضیح: این تابع وظیفه «دریافت nav» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def دریافت_nav(کد_صندوق_ها):
    اندازه_دسته = 50  # محدودیت بسته‌بندی منبع تغییر نکرده است.
    کدها = list(dict.fromkeys(str(کد).strip().removesuffix(".0") for کد in کد_صندوق_ها))
    بسته_ها = [
        کدها[شروع:شروع + اندازه_دسته]
        for شروع in range(0, len(کدها), اندازه_دسته)
    ]

    # دریافت هم‌زمان پاسخ‌ها زمان انتظار شبکه را کم می‌کند؛ ترتیب خروجی ثابت می‌ماند.
    with ThreadPoolExecutor(max_workers=4) as اجراکننده:
        پاسخ_بسته_ها = اجراکننده.map(_دریافت_یک_بسته_NAV, بسته_ها)
        همه_اطلاعات = [
            ردیف for ردیف_ها in پاسخ_بسته_ها for ردیف in ردیف_ها
        ]

    جدول = pd.DataFrame(همه_اطلاعات)
    if جدول.empty:
        raise ValueError("برای صندوق‌های انتخاب‌شده اطلاعات NAV دریافت نشد.")

    # تاریخ و NAV نامعتبر را نگه می‌داریم تا گزارش کنترل کیفیت آن‌ها را بشمارد.
    جدول["date"] = pd.to_datetime(جدول["date"], errors="coerce")
    جدول["nav"] = pd.to_numeric(جدول["nav"], errors="coerce")
    return جدول.sort_values(["scheme_code", "date"]).reset_index(drop=True)
