# محاسبه بازدهی و ریسک صندوق‌ها از روی تاریخچه NAV

import requests
import numpy as np
import time
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from threading import Lock, local


def بازدهی_در_بازه(جدول, تعداد_روز, تاریخ_پایان_مشترک, حداکثر_فاصله):
    تاریخ_شروع_هدف = تاریخ_پایان_مشترک - pd.Timedelta(days=تعداد_روز)

    داده_پایان = جدول[جدول["date"] <= تاریخ_پایان_مشترک]
    داده_شروع = جدول[جدول["date"] <= تاریخ_شروع_هدف]

    if داده_شروع.empty or داده_پایان.empty:
        return np.nan

    ردیف_شروع = داده_شروع.iloc[-1]
    ردیف_پایان = داده_پایان.iloc[-1]

    # اگر NAV خیلی از تاریخ هدف دور باشد، بازدهی را محاسبه نمی‌کنیم.
    فاصله_شروع = (تاریخ_شروع_هدف - ردیف_شروع["date"]).days
    فاصله_پایان = (تاریخ_پایان_مشترک - ردیف_پایان["date"]).days

    if فاصله_شروع > حداکثر_فاصله or فاصله_پایان > 7:
        return np.nan

    nav_شروع = ردیف_شروع["nav"]
    nav_پایان = ردیف_پایان["nav"]

    if nav_شروع <= 0 or nav_پایان <= 0:
        return np.nan

    return nav_پایان / nav_شروع - 1


def _نسبت_ریسک_تعدیل_شده(میانگین_روزانه, ریسک_سالانه):
    """نسبت شارپ یا سورتینو را فقط با مخرج معتبر محاسبه می‌کند."""
    if pd.isna(ریسک_سالانه) or not np.isfinite(ریسک_سالانه) or ریسک_سالانه < 0.005:
        return np.nan
    return میانگین_روزانه * 252 / ریسک_سالانه


def محاسبه_شاخص_ها(اطلاعات_nav):
    داده = اطلاعات_nav.copy()
    داده["date"] = pd.to_datetime(داده["date"], errors="coerce")
    داده["nav"] = pd.to_numeric(داده["nav"], errors="coerce")
    داده = داده.dropna(subset=["date", "nav"])
    داده = داده[داده["nav"] > 0]

    # بعضی NAVها با تاریخ آینده منتشر می‌شوند؛ آن‌ها را وارد محاسبات نمی‌کنیم.
    تاریخ_امروز_هند = pd.Timestamp.now(tz="Asia/Kolkata").date()
    داده = داده[داده["date"].dt.date <= تاریخ_امروز_هند]

    if داده.empty:
        return pd.DataFrame()

    تاریخ_پایان_مشترک = داده["date"].max()
    تاریخ_شروع_سه_ساله = تاریخ_پایان_مشترک - pd.DateOffset(years=3)
    نتیجه = []

    for کد, صندوق_کامل in داده.groupby("scheme_code"):
        صندوق_کامل = صندوق_کامل.sort_values("date").drop_duplicates("date").reset_index(drop=True)

        if len(صندوق_کامل) < 30:
            continue

        # صندوق باید NAV به‌روز داشته باشد.
        if (تاریخ_پایان_مشترک - صندوق_کامل.iloc[-1]["date"]).days > 7:
            continue

        # برای شاخص‌های ریسک فقط سه سال اخیر را استفاده می‌کنیم.
        صندوق = صندوق_کامل[
            صندوق_کامل["date"] >= تاریخ_شروع_سه_ساله
        ].copy().reset_index(drop=True)

        if len(صندوق) < 200:
            continue

        بازدهی_روزانه = صندوق["nav"].pct_change().dropna()
        if len(بازدهی_روزانه) < 150:
            continue

        بازدهی_سه_ساله = بازدهی_در_بازه(
            صندوق_کامل, 365 * 3, تاریخ_پایان_مشترک, 60
        )
        بازدهی_یک_ساله = بازدهی_در_بازه(
            صندوق_کامل, 365, تاریخ_پایان_مشترک, 30
        )

        # بدون داده معتبر یک‌ساله و سه‌ساله، صندوق وارد رتبه‌بندی نمی‌شود.
        if pd.isna(بازدهی_سه_ساله) or pd.isna(بازدهی_یک_ساله):
            continue

        نوسان = بازدهی_روزانه.std() * np.sqrt(252)
        افت = صندوق["nav"] / صندوق["nav"].cummax() - 1
        بیشترین_افت = افت.min()

        # نسبت‌های ریسک‌تعدیل‌شده با مخرج بسیار کوچک ناپایدارند؛
        # در این حالت مقدار خالی می‌ماند و امتیاز مصنوعی تولید نمی‌شود.
        # شارپ و سورتینو هر دو به ریسک سالانه تقسیم می‌شوند.
        میانگین_بازدهی_روزانه = بازدهی_روزانه.mean()
        شارپ = _نسبت_ریسک_تعدیل_شده(میانگین_بازدهی_روزانه, نوسان)

        بازدهی_منفی = بازدهی_روزانه.clip(upper=0)
        ریسک_نزولی = np.sqrt((بازدهی_منفی ** 2).mean()) * np.sqrt(252)
        سورتینو = _نسبت_ریسک_تعدیل_شده(میانگین_بازدهی_روزانه, ریسک_نزولی)

        نتیجه.append({
            "scheme_code": str(کد),
            "scheme_name": صندوق_کامل.iloc[-1]["scheme_name"],
            "return_1w": بازدهی_در_بازه(صندوق_کامل, 7, تاریخ_پایان_مشترک, 5),
            "return_1m": بازدهی_در_بازه(صندوق_کامل, 30, تاریخ_پایان_مشترک, 7),
            "return_3m": بازدهی_در_بازه(صندوق_کامل, 90, تاریخ_پایان_مشترک, 10),
            "return_6m": بازدهی_در_بازه(صندوق_کامل, 180, تاریخ_پایان_مشترک, 15),
            "return_1y": بازدهی_یک_ساله,
            "return_3y": بازدهی_سه_ساله,
            "volatility": نوسان,
            "max_drawdown": بیشترین_افت,
            "sharpe": شارپ,
            "sortino": سورتینو,
            "metrics_as_of": تاریخ_پایان_مشترک.strftime("%Y-%m-%d"),
            "nav_as_of": صندوق_کامل.iloc[-1]["date"].strftime("%Y-%m-%d"),
            "nav_lag_days": int((تاریخ_پایان_مشترک - صندوق_کامل.iloc[-1]["date"]).days)
        })

    return pd.DataFrame(نتیجه)


def تبدیل_پاسخ_آلفا_بتا(داده, کد, افق="3Y"):
    """اطلاعات آلفا و بتا را از پاسخ سرویس جدا می‌کند."""
    # گاهی نام افق با حروف بزرگ یا کوچک نوشته می‌شود.
    کلیدهای_افق = [افق, str(افق).upper(), str(افق).lower()]

    همه_افق_ها = داده.get("metrics") or {}
    شاخص_ها = {}

    for کلید in کلیدهای_افق:
        شاخص_ها = همه_افق_ها.get(کلید) or {}
        if شاخص_ها:
            break

    if isinstance(شاخص_ها, dict):
        آلفا = شاخص_ها.get("alpha")
        بتا = شاخص_ها.get("beta")
    else:
        آلفا = None
        بتا = None

    # تعداد نمونه‌ها هم از همان افق خوانده می‌شود.
    شمارش_ها = (داده.get("sample_counts") or {}).get("metrics", {})
    شمارش_افق = {}

    for کلید in کلیدهای_افق:
        شمارش_افق = شمارش_ها.get(کلید) or {}
        if شمارش_افق:
            break

    خطاها = []

    if آلفا is None:
        خطاها.append("آلفا در پاسخ افق " + str(افق) + " موجود نیست")

    if بتا is None:
        خطاها.append("بتا در پاسخ افق " + str(افق) + " موجود نیست")

    # آلفا در سرویس به درصد است؛ اینجا به عدد اعشاری تبدیل می‌شود.
    if آلفا is not None:
        آلفا = float(آلفا) / 100
    else:
        آلفا = np.nan

    if بتا is not None:
        بتا = float(بتا)
    else:
        بتا = np.nan

    return {
        "scheme_code": str(کد).strip().removesuffix(".0"),
        "alpha": آلفا,
        "beta": بتا,
        "alpha_beta_sample_count": شمارش_افق.get("alpha"),
        "alpha_beta_benchmark": داده.get("benchmark", ""),
        "alpha_beta_as_of": داده.get("data_as_of", ""),
        "alpha_beta_source": "Charlie Alpha API",
        "alpha_beta_error": "؛ ".join(خطاها)
    }



# سرویس حداکثر ۵۰ درخواست در هر ۱۰ ثانیه می‌پذیرد.
# با فاصله ۰٫۲۲ ثانیه، حدود ۴٫۵ درخواست در ثانیه می‌فرستیم؛ کمتر از سقف سرویس.
قفل_درخواست = Lock()
زمان_درخواست_بعدی = 0.0
نشست_محلی = local()


def گرفتن_نشست():
    # هر کارگر یک اتصال پایدار دارد تا برای هر صندوق اتصال تازه نسازد.
    if not hasattr(نشست_محلی, "نشست"):
        نشست_محلی.نشست = requests.Session()
    return نشست_محلی.نشست


def رعایت_محدودیت_درخواست():
    global زمان_درخواست_بعدی

    with قفل_درخواست:
        اکنون = time.monotonic()
        صبر = max(0, زمان_درخواست_بعدی - اکنون)
        if صبر:
            time.sleep(صبر)
        زمان_درخواست_بعدی = time.monotonic() + 0.22


def دریافت_آلفا_بتا_از_سرویس(کد_صندوق_ها, افق="3Y"):
    """دریافت آلفا و بتا؛ خطای سرویس را از مقدار واقعی صفر جدا نگه می‌دارد."""
    آدرس_پایه = "https://api.charliealpha.in/v1/mf/metrics/"

    def دریافت_یک_صندوق(کد):
        کد = str(کد).strip().removesuffix(".0")
        خطای_آخر = ""
        for تلاش in range(2):
            try:
                رعایت_محدودیت_درخواست()
                پاسخ = گرفتن_نشست().get(
                    آدرس_پایه + کد,
                    headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", "Referer": "https://api.charliealpha.in/", "Origin": "https://api.charliealpha.in"},
                    timeout=12
                )
                if پاسخ.status_code == 429 or پاسخ.status_code >= 500:
                    خطای_آخر = "خطای موقت سرویس (HTTP " + str(پاسخ.status_code) + ")"
                    if تلاش == 0:
                        time.sleep(1)
                        continue
                پاسخ.raise_for_status()
                داده = پاسخ.json()
                نتیجه = تبدیل_پاسخ_آلفا_بتا(داده, کد, افق)
                if pd.isna(نتیجه["alpha"]) and pd.isna(نتیجه["beta"]):
                    raise ValueError(
                        نتیجه["alpha_beta_error"] or "شاخصی برای این صندوق در پاسخ API موجود نیست"
                    )
                return نتیجه
            except Exception as خطا:
                خطای_آخر = str(خطا)
                if تلاش == 0 and not isinstance(خطا, ValueError):
                    # خطاهای دسترسی مانند 403 با تکرار درخواست برطرف نمی‌شوند.
                    کد_وضعیت = getattr(getattr(خطا, "response", None), "status_code", None)
                    if کد_وضعیت is None or کد_وضعیت == 429 or کد_وضعیت >= 500:
                        time.sleep(1)
                        continue
                break

        return {
            "scheme_code": کد,
            "alpha": np.nan,
            "beta": np.nan,
            "alpha_beta_sample_count": 0,
            "alpha_beta_benchmark": "",
            "alpha_beta_as_of": "",
            "alpha_beta_source": "Charlie Alpha API",
            "alpha_beta_error": خطای_آخر[:300]
        }

    کدهای_یکتا = list(dict.fromkeys(
        str(کد).strip().removesuffix(".0") for کد in کد_صندوق_ها
        if str(کد).strip() and str(کد).lower() != "nan"
    ))

    # ۱۲ کارگر هم‌زمان کار می‌کنند؛ محدودکننده بالا سرعت را کنترل می‌کند.
    with ThreadPoolExecutor(max_workers=12) as اجراکننده:
        ردیف_ها = list(اجراکننده.map(دریافت_یک_صندوق, کدهای_یکتا))

    return pd.DataFrame(ردیف_ها)
