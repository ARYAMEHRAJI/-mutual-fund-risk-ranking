# -*- coding: utf-8 -*-
# ============================================================
# نقش این فایل: امتیازدهی، رتبه‌بندی گروهی صندوق‌ها و ساخت سبد متناسب با سطح ریسک
# بالای هر تابع و کلاس، توضیح فارسی درباره مسئولیت آن آمده است.
# اولویت در اصلاح این فایل، حفظ رفتار و نتیجه محاسبات فعلی است.
# ============================================================

# رتبه‌بندی ساده و قابل توضیح صندوق‌ها در مقایسه با هم‌گروهی‌هایشان

import pandas as pd


# توضیح: این تابع وظیفه «تبدیل به امتیاز» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def تبدیل_به_امتیاز(جدول, ستون, بیشتر_بهتر=True):
    مقدارها = pd.to_numeric(جدول[ستون], errors="coerce")
    تعداد = مقدارها.notna().sum()

    if تعداد == 0:
        return pd.Series(float("nan"), index=جدول.index)

    # در گروه کوچک، امتیاز را به عدد میانی ۵۰ نزدیک می‌کنیم تا نتیجه افراطی نشود.
    if تعداد == 1:
        return pd.Series(50.0, index=جدول.index).where(مقدارها.notna())

    امتیاز_خام = مقدارها.rank(pct=True, ascending=بیشتر_بهتر, method="average") * 100
    ضریب_اعتماد = تعداد / (تعداد + 10)
    return 50 + (امتیاز_خام - 50) * ضریب_اعتماد


# توضیح: این تابع وظیفه «تعدیل نوع دارایی» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def تعدیل_نوع_دارایی(گروه, پروفایل):
    """امتیاز تناسب نوع صندوق؛ یک فرض آموزشی و قابل توضیح است."""
    گروه = str(گروه)

    # ریسک اعتباری با سایر صندوق‌های درآمد ثابت یکسان نیست.
    # این گروه برای پروفایل محافظه‌کار جریمه بیشتری می‌گیرد.
    if گروه == "Debt - Credit Risk":
        return {"Conservative": -8, "Moderate": -3, "Growth": -2, "Aggressive": -2}[پروفایل]

    if گروه.startswith("Debt") or گروه == "Other - Debt Index":
        return {"Conservative": 10, "Moderate": 3, "Growth": -5, "Aggressive": -10}[پروفایل]

    if گروه.startswith("Equity") or گروه == "Other - Index":
        return {"Conservative": -10, "Moderate": 3, "Growth": 7, "Aggressive": 10}[پروفایل]

    if گروه.startswith("Hybrid"):
        زیرگروه = گروه.split(" - ", 1)[-1]
        جدول = {
            "Conservative": {
                "Conservative": 8, "Balanced": 5, "Aggressive": -8,
                "Arbitrage": 8, "Dynamic Allocation": 3,
                "Multi Asset": 3, "Equity Savings": 2
            },
            "Moderate": {
                "Conservative": 3, "Balanced": 8, "Aggressive": 4,
                "Arbitrage": 5, "Dynamic Allocation": 6,
                "Multi Asset": 6, "Equity Savings": 5
            },
            "Growth": {
                "Conservative": -2, "Balanced": 3, "Aggressive": 7,
                "Arbitrage": 1, "Dynamic Allocation": 5,
                "Multi Asset": 6, "Equity Savings": 5
            },
            "Aggressive": {
                "Conservative": -5, "Balanced": 2, "Aggressive": 10,
                "Arbitrage": 1, "Dynamic Allocation": 5,
                "Multi Asset": 7, "Equity Savings": 6
            }
        }
        return جدول[پروفایل].get(زیرگروه, 0)

    if گروه == "Other - Gold & Silver":
        # امتیاز صندوق ترکیبی، میانگین امتیاز طلا و نقره است.
        امتیاز_طلا = {"Conservative": 1, "Moderate": 3, "Growth": 5, "Aggressive": 5}[پروفایل]
        امتیاز_نقره = {"Conservative": -4, "Moderate": 2, "Growth": 6, "Aggressive": 7}[پروفایل]
        return (امتیاز_طلا + امتیاز_نقره) / 2

    if گروه == "Other - Gold":
        return {"Conservative": 1, "Moderate": 3, "Growth": 5, "Aggressive": 5}[پروفایل]

    if گروه == "Other - Silver":
        return {"Conservative": -4, "Moderate": 2, "Growth": 6, "Aggressive": 7}[پروفایل]

    return 0


# توضیح: این تابع وظیفه «امتیازدهی یک گروه» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def امتیازدهی_یک_گروه(گروه):
    داده = گروه.copy()

    # فقط بازدهی یک‌ساله و سه‌ساله وارد امتیاز می‌شود؛
    # بازه‌های کوتاه‌تر برای نمایش هستند تا یک روند چند بار شمرده نشود.
    داده["return_score"] = pd.concat([
        تبدیل_به_امتیاز(داده, "return_1y"),
        تبدیل_به_امتیاز(داده, "return_3y")
    ], axis=1).mean(axis=1)

    # نوسان کمتر و افت سرمایه نزدیک‌تر به صفر بهتر است.
    داده["volatility_score"] = تبدیل_به_امتیاز(
        داده, "volatility", بیشتر_بهتر=False
    )
    داده["drawdown_score"] = تبدیل_به_امتیاز(
        داده, "max_drawdown", بیشتر_بهتر=True
    )
    داده["risk_score"] = داده[
        ["volatility_score", "drawdown_score"]
    ].mean(axis=1)

    # کیفیت عملکرد با شارپ و سورتینو سنجیده می‌شود.
    داده["sharpe_score"] = تبدیل_به_امتیاز(داده, "sharpe")
    داده["sortino_score"] = تبدیل_به_امتیاز(داده, "sortino")
    داده["quality_score"] = داده[
        ["sharpe_score", "sortino_score"]
    ].mean(axis=1)

    # AUM معیار مکمل اندازه صندوق است؛ رتبه آن فقط درون همان گروه محاسبه می‌شود.
    if "aum_cr" not in داده.columns:
        داده["aum_cr"] = float("nan")
    داده["size_score"] = تبدیل_به_امتیاز(داده, "aum_cr")

    # برای رتبه‌بندی، بازدهی بلندمدت، ریسک و کیفیت باید قابل محاسبه باشند.
    داده["data_coverage"] = داده[
        ["return_1w", "return_1m", "return_3m", "return_6m",
         "return_1y", "return_3y", "volatility", "max_drawdown",
         "sharpe", "sortino", "aum_cr"]
    ].notna().mean(axis=1) * 100

    داده["eligible_for_ranking"] = (
        داده["return_1y"].notna()
        & داده["return_3y"].notna()
        & داده["volatility"].notna()
        & داده["max_drawdown"].notna()
        & داده["quality_score"].notna()
    )

    # وزن‌های مدل برای هر سطح ریسک.
    وزن_ها = {
        "Conservative": [18, 45, 27, 10],
        "Moderate": [36, 27, 27, 10],
        "Growth": [49.5, 18, 22.5, 10],
        "Aggressive": [58.5, 9, 22.5, 10]
    }

    ستون_ها = ["return_score", "risk_score", "quality_score", "size_score"]
    for پروفایل, وزن in وزن_ها.items():
        امتیازها = داده[ستون_ها]
        وزن_های_موجود = امتیازها.notna().mul(وزن, axis=1)
        مجموع_وزن = وزن_های_موجود.sum(axis=1)
        مجموع_امتیاز = امتیازها.mul(وزن, axis=1).sum(axis=1, min_count=1)
        داده[پروفایل + "_score"] = مجموع_امتیاز / مجموع_وزن.where(مجموع_وزن != 0)

        # تعدیل نوع دارایی را با توجه به زیرگروه هم انجام می‌دهیم؛
        # برای نمونه، مختلط تهاجمی برای کاربر محافظه‌کار امتیاز منفی می‌گیرد.
        تعدیل_ها = داده["fund_group"].apply(
            lambda گروه: تعدیل_نوع_دارایی(گروه, پروفایل)
        )

        # ۹۰ درصد امتیاز از شاخص‌های محاسبه‌شده و ۱۰ درصد از تناسب نوع دارایی است.
        امتیاز_نهایی = داده[پروفایل + "_score"] * 0.9 + تعدیل_ها
        داده[پروفایل + "_score"] = امتیاز_نهایی.clip(0, 100)

        داده.loc[~داده["eligible_for_ranking"], پروفایل + "_score"] = float("nan")

    return داده


# توضیح: این تابع وظیفه «رتبه بندی» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def رتبه_بندی(جدول, ستون_گروه="fund_group"):
    داده = جدول.copy()

    if ستون_گروه not in داده.columns:
        raise ValueError("ستون گروه صندوق برای رتبه‌بندی لازم است.")

    if داده.empty:
        raise ValueError("داده‌ای برای رتبه‌بندی وجود ندارد.")

    # هر گروه جداگانه امتیازدهی می‌شود و سپس نتیجه گروه‌ها به هم متصل می‌شود.
    بخش_ها = [
        امتیازدهی_یک_گروه(گروه)
        for _, گروه in داده.groupby(ستون_گروه, dropna=False)
    ]

    نتیجه = pd.concat(بخش_ها, ignore_index=True)

    for پروفایل in ["Conservative", "Moderate", "Growth", "Aggressive"]:
        نتیجه[پروفایل + "_rank"] = نتیجه[پروفایل + "_score"].rank(
            ascending=False, method="min"
        )

    return نتیجه.sort_values("Moderate_rank", na_position="last").reset_index(drop=True)



# توضیح: این تابع وظیفه «دسته دارایی» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def دسته_دارایی(گروه):
    """گروه‌های اصلی دارایی را برای متنوع‌سازی مشخص می‌کند."""
    گروه = str(گروه)
    if گروه.startswith("Debt") or گروه == "Other - Debt Index":
        return "debt"
    if گروه.startswith("Hybrid"):
        return "hybrid"
    if گروه.startswith("Equity") or گروه == "Other - Index":
        return "equity"
    if گروه in ["Other - Gold", "Other - Silver", "Other - Gold & Silver"]:
        return "alternative"
    return "other"



# توضیح: این تابع وظیفه «محاسبه وزن سبد» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def محاسبه_وزن_سبد(جدول, پروفایل):
    """وزن سبد را با هدف دارایی، نوسان و سقف تمرکز محاسبه می‌کند."""
    if جدول.empty:
        نتیجه = جدول.copy()
        نتیجه["portfolio_weight"] = []
        return نتیجه

    # سهم هدف هر گروه دارایی برای چهار سطح ریسک
    وزن_هدف = {
        "Conservative": {"debt": 65, "hybrid": 30, "equity": 5, "alternative": 0, "other": 0},
        "Moderate": {"debt": 25, "hybrid": 30, "equity": 35, "alternative": 10, "other": 0},
        "Growth": {"debt": 10, "hybrid": 15, "equity": 60, "alternative": 15, "other": 0},
        "Aggressive": {"debt": 5, "hybrid": 10, "equity": 70, "alternative": 15, "other": 0}
    }
    هدف = وزن_هدف.get(پروفایل, وزن_هدف["Moderate"]).copy()
    نتیجه = جدول.copy().reset_index(drop=True)
    انواع = [دسته_دارایی(گروه) for گروه in نتیجه["fund_group"]]
    انواع_موجود = set(انواع)

    # اگر گروه هدفی در پیشنهادها نباشد، سهمش به گروه‌های کم‌ریسک‌تر منتقل می‌شود.
    اولویت_جایگزینی = {
        "alternative": ["debt", "hybrid"],
        "equity": ["hybrid", "debt", "alternative"],
        "hybrid": ["debt", "equity", "alternative"],
        "debt": ["hybrid", "equity", "alternative"],
        "other": ["debt", "hybrid", "equity", "alternative"]
    }
    for نوع in list(هدف):
        if هدف[نوع] <= 0 or نوع in انواع_موجود:
            continue
        سهم_منتقل_شده = هدف[نوع]
        هدف[نوع] = 0
        گیرنده_ها = [
            گیرنده for گیرنده in اولویت_جایگزینی[نوع]
            if گیرنده in انواع_موجود and هدف.get(گیرنده, 0) > 0
        ]
        if گیرنده_ها:
            # سهم دارایی جایگزین بین بدهی و مختلط تقسیم می‌شود؛
            # سایر گروه‌های غایب به اولین گروه کم‌ریسک‌تر موجود منتقل می‌شوند.
            if نوع == "alternative" and len(گیرنده_ها) > 1:
                سهم_هر_گروه = سهم_منتقل_شده / len(گیرنده_ها)
                for گیرنده in گیرنده_ها:
                    هدف[گیرنده] += سهم_هر_گروه
            else:
                هدف[گیرنده_ها[0]] += سهم_منتقل_شده

    # اگر هیچ گروه موجودی سهم هدف نداشته باشد، وزن‌ها مساوی می‌شوند.
    مجموع_هدف = sum(هدف.get(نوع, 0) for نوع in انواع_موجود)
    if مجموع_هدف <= 0:
        for نوع in انواع_موجود:
            هدف[نوع] = 100 / len(انواع_موجود)
        مجموع_هدف = 100

    # سهم هر گروه با توجه به نوسان صندوق‌های همان گروه تقسیم می‌شود.
    وزن_خام = [0.0] * len(نتیجه)
    for نوع in انواع_موجود:
        اعضای_گروه = [i for i, مقدار in enumerate(انواع) if مقدار == نوع]
        سهم_گروه = هدف.get(نوع, 0) / مجموع_هدف * 100
        نوسان_ها = pd.to_numeric(
            نتیجه.iloc[اعضای_گروه]["volatility"]
            if "volatility" in نتیجه.columns
            else pd.Series([float("nan")] * len(اعضای_گروه)),
            errors="coerce"
        )
        if نوسان_ها.notna().all() and (نوسان_ها > 0).all():
            ضریب_ها = 1 / نوسان_ها
            سهم_ها = ضریب_ها / ضریب_ها.sum()
        else:
            سهم_ها = pd.Series([1 / len(اعضای_گروه)] * len(اعضای_گروه))
        for جایگاه, شماره in enumerate(اعضای_گروه):
            وزن_خام[شماره] = سهم_گروه * float(سهم_ها.iloc[جایگاه])

    # صندوق بخشی یا متمرکز در رشدگرا حداکثر ۱۰٪ و در ریسک‌پذیر حداکثر ۱۵٪ می‌گیرد.
    سقف_تمرکز = {"Growth": 10.0, "Aggressive": 15.0}.get(پروفایل, 100.0)
    متمرکز = [
        i for i, ردیف in نتیجه.iterrows()
        if (
            str(ردیف.get("fund_group", "")) in ["Equity - Sectoral", "Equity - Thematic"]
            or bool(صنعت_صندوق(ردیف.get("scheme_name", "")))
        )
    ]

    # اضافه‌وزن را متناسب با وزن فعلی بین صندوق‌های گیرنده پخش می‌کند.
    def پخش_اضافی(اضافه, گیرنده_ها, سقف):
        for _ in range(len(گیرنده_ها) + 1):
            if اضافه <= 0.0000001:
                break
            فعال = [i for i in گیرنده_ها if وزن_خام[i] < سقف - 0.0000001]
            if not فعال:
                break
            مجموع = sum(وزن_خام[i] for i in فعال)
            تغییرات = []
            for i in فعال:
                سهم = وزن_خام[i] / مجموع if مجموع > 0 else 1 / len(فعال)
                مقدار = min(سقف - وزن_خام[i], اضافه * سهم)
                تغییرات.append((i, مقدار))
            for i, مقدار in تغییرات:
                وزن_خام[i] += مقدار
            اضافه -= sum(مقدار for _, مقدار in تغییرات)
        return اضافه

    # ابتدا سقف صندوق‌های متمرکز را اعمال می‌کنیم.
    for شماره in متمرکز:
        if وزن_خام[شماره] > سقف_تمرکز:
            اضافه = وزن_خام[شماره] - سقف_تمرکز
            وزن_خام[شماره] = سقف_تمرکز
            # ابتدا سهم اضافه را به صندوق‌های متنوع همان گروه سهامی می‌دهیم.
            نوع_صندوق = انواع[شماره]
            هم_گروهی = [
                i for i in range(len(وزن_خام))
                if i not in متمرکز and انواع[i] == نوع_صندوق
            ]
            باقی = پخش_اضافی(اضافه, هم_گروهی, 40.0)
            if باقی > 0.0000001:
                دیگران = [
                    i for i in range(len(وزن_خام))
                    if i not in متمرکز and انواع[i] != نوع_صندوق
                ]
                باقی = پخش_اضافی(باقی, دیگران, 40.0)
            if باقی > 0.0000001:
                پخش_اضافی(
                    باقی, [i for i in range(len(وزن_خام)) if i != شماره], 40.0
                )

    # سقف عمومی هر صندوق ۴۰ درصد است.
    for شماره in range(len(وزن_خام)):
        if وزن_خام[شماره] > 40.0:
            اضافه = وزن_خام[شماره] - 40.0
            وزن_خام[شماره] = 40.0
            # ابتدا اضافه‌وزن را بین صندوق‌های همان گروه دارایی پخش می‌کنیم.
            نوع_صندوق = انواع[شماره]
            هم_گروهی = [
                i for i in range(len(وزن_خام))
                if i != شماره and انواع[i] == نوع_صندوق
            ]
            باقی = پخش_اضافی(اضافه, هم_گروهی, 40.0)
            if باقی > 0.0000001:
                دیگران = [
                    i for i in range(len(وزن_خام))
                    if i != شماره and انواع[i] != نوع_صندوق
                ]
                باقی = پخش_اضافی(باقی, دیگران, 40.0)
            if باقی > 0.0000001:
                # اگر ظرفیت پنج صندوق کافی نباشد، محدودیت ۴۰٪ از نظر ریاضی شدنی نیست.
                وزن_خام[شماره] += باقی

    # گرد کردن به یک رقم اعشار، طوری که مجموع دقیقاً ۱۰۰ درصد بماند.
    واحدها = [int(وزن * 10) for وزن in وزن_خام]
    باقی_مانده = 1000 - sum(واحدها)
    ترتیب = sorted(
        range(len(واحدها)),
        key=lambda شماره: وزن_خام[شماره] * 10 - واحدها[شماره],
        reverse=True
    )
    # تا حد امکان یک واحد گردکردن را به هر گروه دارایی می‌دهیم؛
    # این کار اختلاف مصنوعی میان دو صندوق هم‌وزن یک گروه را کم می‌کند.
    گروه_های_گرد_شده = set()
    for شماره in ترتیب:
        if باقی_مانده <= 0:
            break
        نوع = انواع[شماره]
        if نوع not in گروه_های_گرد_شده:
            واحدها[شماره] += 1
            گروه_های_گرد_شده.add(نوع)
            باقی_مانده -= 1
    for شماره in ترتیب:
        if باقی_مانده <= 0:
            break
        واحدها[شماره] += 1
        باقی_مانده -= 1

    نتیجه["portfolio_weight"] = [واحد / 10 for واحد in واحدها]
    return نتیجه


# توضیح: این تابع وظیفه «صنعت صندوق» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def صنعت_صندوق(نام):
    """برای جلوگیری از پیشنهاد چند صندوق از یک صنعت، کلیدواژه‌های رایج را می‌سنجد."""
    نام = str(نام).lower()
    صنایع = {
        "healthcare": ["health", "healthcare", "pharma", "medical"],
        "banking": ["bank", "banking", "financial"],
        "technology": ["technology", "tech", "it fund", "software", "fang"],
        "energy": ["energy", "power", "oil", "gas"],
        "infrastructure": ["infrastructure", "construction"],
        "consumption": ["consumption", "consumer", "fmcg"],
        "auto": ["automobile", "auto"],
        "real_estate": ["realty", "real estate"],
        "metal": ["metal", "mining", "commodity"]
    }
    for صنعت, واژه_ها in صنایع.items():
        if any(واژه in نام for واژه in واژه_ها):
            return صنعت
    return ""


# توضیح: این تابع وظیفه «انتخاب صندوق های متنوع» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def انتخاب_صندوق_های_متنوع(
    جدول, ستون_امتیاز, تعداد=5, حداکثر_از_هر_گروه=1, پروفایل="Moderate"
):
    """پنج صندوق را با اولویت پوشش گروه‌های دارایی و کنترل تمرکز انتخاب می‌کند."""
    if جدول.empty or ستون_امتیاز not in جدول.columns:
        return جدول.head(0).copy()

    داده = جدول.dropna(subset=[ستون_امتیاز]).copy()
    داده = داده.sort_values(ستون_امتیاز, ascending=False, kind="mergesort")
    if داده.empty:
        return داده

    # سقف تعداد صندوق از هر گروه دارایی
    سقف_دارایی = {
        "Conservative": {"debt": 3, "hybrid": 2, "equity": 1, "alternative": 0, "other": 5},
        "Moderate": {"debt": 2, "hybrid": 2, "equity": 2, "alternative": 1, "other": 5},
        "Growth": {"debt": 1, "hybrid": 2, "equity": 3, "alternative": 1, "other": 5},
        "Aggressive": {"debt": 1, "hybrid": 1, "equity": 3, "alternative": 2, "other": 5}
    }
    وزن_هدف = {
        "Conservative": {"debt": 65, "hybrid": 30, "equity": 5, "alternative": 0},
        "Moderate": {"debt": 25, "hybrid": 30, "equity": 35, "alternative": 10},
        "Growth": {"debt": 10, "hybrid": 15, "equity": 60, "alternative": 15},
        "Aggressive": {"debt": 5, "hybrid": 10, "equity": 70, "alternative": 15}
    }
    سقف = سقف_دارایی.get(پروفایل, سقف_دارایی["Moderate"])
    هدف = وزن_هدف.get(پروفایل, وزن_هدف["Moderate"])
    انتخاب = []
    شمارش_دارایی = {}
    شمارش_گروه = {}
    شمارش_صنعت = {}
    تعداد_متمرکز = 0
    گروه_های_هدف_موجود = {
        نوع for نوع, سهم in هدف.items()
        if سهم > 0 and نوع in set(داده["fund_group"].map(دسته_دارایی))
    }

    # یک صندوق متمرکز صنعتی را فقط در رشدگرا و ریسک‌پذیر می‌پذیریم.
    def افزودن(ردیف, محدودیت_صنعت=True, محدودیت_گروه=True, محدودیت_دارایی=True):
        nonlocal تعداد_متمرکز
        گروه = str(ردیف.get("fund_group", "نامشخص"))
        دارایی = دسته_دارایی(گروه)
        نام = ردیف.get("scheme_name", "")
        صنعت = صنعت_صندوق(نام)
        بخشی = گروه in ["Equity - Sectoral", "Equity - Thematic"]
        تمرکز_صنعتی = بخشی or bool(صنعت)

        if هدف.get(دارایی, 0) <= 0 and گروه_های_هدف_موجود:
            return False
        if پروفایل == "Conservative" and گروه == "Debt - Credit Risk":
            return False
        if محدودیت_دارایی and شمارش_دارایی.get(دارایی, 0) >= سقف.get(دارایی, 1):
            return False
        if محدودیت_گروه and شمارش_گروه.get(گروه, 0) >= حداکثر_از_هر_گروه:
            return False
        if محدودیت_صنعت and صنعت and شمارش_صنعت.get(صنعت, 0) >= 1:
            return False
        if تمرکز_صنعتی and پروفایل in ["Conservative", "Moderate"]:
            return False
        if تمرکز_صنعتی and تعداد_متمرکز >= 1:
            return False

        انتخاب.append(ردیف)
        شمارش_دارایی[دارایی] = شمارش_دارایی.get(دارایی, 0) + 1
        شمارش_گروه[گروه] = شمارش_گروه.get(گروه, 0) + 1
        if صنعت:
            شمارش_صنعت[صنعت] = شمارش_صنعت.get(صنعت, 0) + 1
        if تمرکز_صنعتی:
            تعداد_متمرکز += 1
        return True

    # ابتدا از هر گروه دارایی دارای سهم هدف، یک صندوق انتخاب می‌شود.
    گروه_های_هدف = [
        نوع for نوع, سهم in هدف.items()
        if سهم > 0 and نوع in set(داده["fund_group"].map(دسته_دارایی))
    ]
    for نوع in گروه_های_هدف:
        نامزدها = داده[داده["fund_group"].map(دسته_دارایی) == نوع].copy()
        نامزدها["تمرکز_صنعتی"] = نامزدها.apply(
            lambda ردیف: (
                str(ردیف.get("fund_group", "")) in ["Equity - Sectoral", "Equity - Thematic"]
                or bool(صنعت_صندوق(ردیف.get("scheme_name", "")))
            ),
            axis=1
        )
        نامزدها = نامزدها.sort_values(
            ["تمرکز_صنعتی", ستون_امتیاز],
            ascending=[True, False],
            kind="mergesort"
        )
        for _, ردیف in نامزدها.iterrows():
            if افزودن(ردیف):
                break

    # برای تکمیل سبد، صندوق‌های متنوع را پیش از صندوق‌های متمرکز بررسی می‌کنیم.
    نامزدهای_تکمیل = داده.copy()
    نامزدهای_تکمیل["تمرکز_صنعتی"] = نامزدهای_تکمیل.apply(
        lambda ردیف: (
            str(ردیف.get("fund_group", "")) in ["Equity - Sectoral", "Equity - Thematic"]
            or bool(صنعت_صندوق(ردیف.get("scheme_name", "")))
        ),
        axis=1
    )
    نامزدهای_تکمیل = نامزدهای_تکمیل.sort_values(
        ["تمرکز_صنعتی", ستون_امتیاز],
        ascending=[True, False],
        kind="mergesort"
    )
    for _, ردیف in نامزدهای_تکمیل.iterrows():
        if len(انتخاب) >= تعداد:
            break
        افزودن(ردیف)

    # اگر لازم بود، فقط محدودیت تعداد از هر گروه را برای تکمیل پنج پیشنهاد افزایش می‌دهیم.
    if len(انتخاب) < تعداد:
        حداکثر_از_هر_گروه = max(2, حداکثر_از_هر_گروه)
        انتخاب_شده = {str(ردیف.get("scheme_code", "")) for ردیف in انتخاب}
        for _, ردیف in نامزدهای_تکمیل.iterrows():
            if len(انتخاب) >= تعداد:
                break
            کد = str(ردیف.get("scheme_code", ""))
            if کد not in انتخاب_شده and افزودن(
                ردیف, محدودیت_صنعت=False, محدودیت_گروه=False, محدودیت_دارایی=True
            ):
                انتخاب_شده.add(کد)

    نتیجه = pd.DataFrame(انتخاب).reset_index(drop=True)
    return نتیجه.drop(columns=["تمرکز_صنعتی"], errors="ignore")


# توضیح: این تابع وظیفه «محاسبه امتیاز مقایسه» را بر عهده دارد؛ ورودی‌ها و خروجی‌ها در بدنه تابع مشخص شده‌اند.
# نکته: پیش از تغییر این بخش، اثر آن بر سایر قسمت‌های پروژه بررسی شود.
def محاسبه_امتیاز_مقایسه(جدول):
    """امتیاز مقایسه را با درنظرگرفتن جهت درست هر معیار محاسبه می‌کند."""
    نتیجه = جدول.copy()
    معیارها = {
        "return_1y": True,
        "return_3y": True,
        "volatility": False,
        "max_drawdown": True,
        "sharpe": True,
        "sortino": True,
    }
    امتیازها = []

    for ستون, بیشتر_بهتر in معیارها.items():
        if ستون not in نتیجه.columns:
            continue
        مقدار = pd.to_numeric(نتیجه[ستون], errors="coerce")
        تعداد = int(مقدار.notna().sum())
        if تعداد == 0:
            continue
        if تعداد == 1:
            رتبه = pd.Series(50.0, index=نتیجه.index).where(مقدار.notna())
        else:
            رتبه = مقدار.rank(
                pct=True, ascending=بیشتر_بهتر, method="average"
            ) * 100
        امتیازها.append(رتبه.rename(ستون))

    if امتیازها:
        جدول_امتیازها = pd.concat(امتیازها, axis=1)
        نتیجه["comparison_score"] = جدول_امتیازها.mean(axis=1)
        نتیجه["comparison_coverage"] = جدول_امتیازها.notna().sum(axis=1)
        نتیجه.loc[نتیجه["comparison_coverage"] < 3, "comparison_score"] = float("nan")
    else:
        نتیجه["comparison_score"] = float("nan")
        نتیجه["comparison_coverage"] = 0

    return نتیجه
