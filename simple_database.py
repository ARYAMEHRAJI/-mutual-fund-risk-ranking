# -*- coding: utf-8 -*-
# ============================================================
# نقش این فایل: ذخیره‌سازی و بازیابی نتایج پروژه با پایگاه داده SQLite
# بالای هر تابع و کلاس، توضیح فارسی درباره مسئولیت آن آمده است.
# اولویت در اصلاح این فایل، حفظ رفتار و نتیجه محاسبات فعلی است.
# ============================================================

# پایگاه داده ساده پروژه با SQLite

import sqlite3
from contextlib import contextmanager
import pandas as pd

from simple_validation import normalize_scheme_code

مسیر_پایگاه = "funds_database.db"


# این مدیر زمینه، اتصال SQLite را باز می‌کند و پس از پایان کار آن را می‌بندد.
# اگر عملیات موفق باشد تغییرات ثبت می‌شوند؛ در صورت خطا همه تغییرات همان عملیات برگردانده می‌شوند.
# فعال بودن کلیدهای خارجی نیز از ثبت ارتباط نامعتبر بین صندوق و شاخص‌های آن جلوگیری می‌کند.
@contextmanager
def اتصال():
    پایگاه = sqlite3.connect(مسیر_پایگاه, timeout=30)
    پایگاه.execute("PRAGMA foreign_keys = ON")
    try:
        yield پایگاه
        پایگاه.commit()
    except Exception:
        پایگاه.rollback()
        raise
    finally:
        پایگاه.close()


# این تابع جدول‌های اصلی صندوق‌ها و شاخص‌های تاریخی را در صورت نبودن ایجاد می‌کند.
# اگر نسخه قدیمی پایگاه داده باز شود، ستون‌های جدید را بدون حذف اطلاعات قبلی اضافه می‌کند.
def آماده_سازی():
    with اتصال() as پایگاه:
        پایگاه.execute("""
            CREATE TABLE IF NOT EXISTS funds (
                scheme_code TEXT PRIMARY KEY,
                scheme_name TEXT NOT NULL,
                fund_group TEXT NOT NULL
            )
        """)

        پایگاه.execute("""
            CREATE TABLE IF NOT EXISTS fund_metrics (
                metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
                scheme_code TEXT NOT NULL,
                metrics_as_of TEXT NOT NULL,
                return_1w REAL,
                return_1m REAL,
                return_3m REAL,
                return_6m REAL,
                return_1y REAL,
                return_3y REAL,
                volatility REAL,
                max_drawdown REAL,
                sharpe REAL,
                sortino REAL,
                alpha REAL,
                beta REAL,
                aum_cr REAL,
                aum_as_of TEXT,
                return_score REAL,
                size_score REAL,
                risk_score REAL,
                quality_score REAL,
                conservative_score REAL,
                moderate_score REAL,
                growth_score REAL,
                aggressive_score REAL,
                data_coverage REAL,
                UNIQUE (scheme_code, metrics_as_of),
                FOREIGN KEY (scheme_code) REFERENCES funds(scheme_code)
            )
        """)

        # اگر پایگاه قدیمی باشد، ستون‌های جدید را بدون پاک کردن اطلاعات اضافه می‌کنیم.
        ستون_ها = {
            "return_score": "REAL",
            "risk_score": "REAL",
            "quality_score": "REAL",
            "aum_cr": "REAL",
            "aum_as_of": "TEXT",
            "size_score": "REAL",
            "conservative_score": "REAL",
            "moderate_score": "REAL",
            "growth_score": "REAL",
            "aggressive_score": "REAL",
            "data_coverage": "REAL"
        }
        ستون_های_فعلی = {
            ردیف[1] for ردیف in پایگاه.execute("PRAGMA table_info(fund_metrics)").fetchall()
        }

        for نام, نوع in ستون_ها.items():
            if نام not in ستون_های_فعلی:
                پایگاه.execute(
                    "ALTER TABLE fund_metrics ADD COLUMN " + نام + " " + نوع
                )


# توضیح: مقدار هر ستون را به شکلی تبدیل می‌کند که SQLite بتواند آن را ذخیره کند.
# داده خالی به NULL، تاریخ به متن و سایر شاخص‌ها به عدد تبدیل می‌شوند.
def _تبدیل_مقدار_برای_ذخیره(ردیف, ستون):
    مقدار = ردیف.get(ستون)

    if pd.isna(مقدار):
        return None

    if ستون in ("metrics_as_of", "aum_as_of"):
        return str(مقدار)

    return float(مقدار)


# اطلاعات هر صندوق و شاخص‌های محاسبه‌شده آن را در SQLite ذخیره یا به‌روزرسانی می‌کند.
# ورودی، یک جدول داده‌ای است؛ شناسه صندوق و تاریخ محاسبه، رکورد تکراری را مشخص می‌کنند.
# اگر آلفا یا بتای جدید خالی باشد، مقدار معتبر قبلی آن‌ها حفظ می‌شود.
def ذخیره_نتایج(جدول):
    آماده_سازی()
    if جدول.empty:
        return

    ستون_های_شاخص = [
        "metrics_as_of", "return_1w", "return_1m", "return_3m",
        "return_6m", "return_1y", "return_3y", "volatility",
        "max_drawdown", "sharpe", "sortino", "alpha", "beta",
        "aum_cr", "aum_as_of", "return_score", "risk_score", "quality_score", "size_score",
        "Conservative_score", "Moderate_score", "Growth_score",
        "Aggressive_score", "data_coverage"
    ]

    with اتصال() as پایگاه:
        for _, ردیف in جدول.iterrows():
            کد = normalize_scheme_code(ردیف["scheme_code"])
            نام = str(ردیف.get("scheme_name", "نامشخص"))
            گروه = str(ردیف.get("fund_group", "نامشخص"))

            پایگاه.execute("""
                INSERT INTO funds (scheme_code, scheme_name, fund_group)
                VALUES (?, ?, ?)
                ON CONFLICT(scheme_code) DO UPDATE SET
                    scheme_name = excluded.scheme_name,
                    fund_group = excluded.fund_group
            """, (کد, نام, گروه))

            # تبدیل همه شاخص‌ها به ترتیب ستون‌های تعریف‌شده
            مقادیر = [
                _تبدیل_مقدار_برای_ذخیره(ردیف, ستون)
                for ستون in ستون_های_شاخص
            ]

            پایگاه.execute("""
                INSERT INTO fund_metrics (
                    scheme_code, metrics_as_of, return_1w, return_1m, return_3m,
                    return_6m, return_1y, return_3y, volatility, max_drawdown,
                    sharpe, sortino, alpha, beta, aum_cr, aum_as_of,
                    return_score, risk_score, quality_score, size_score,
                    conservative_score, moderate_score, growth_score,
                    aggressive_score, data_coverage
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(scheme_code, metrics_as_of) DO UPDATE SET
                    return_1w=excluded.return_1w,
                    return_1m=excluded.return_1m,
                    return_3m=excluded.return_3m,
                    return_6m=excluded.return_6m,
                    return_1y=excluded.return_1y,
                    return_3y=excluded.return_3y,
                    volatility=excluded.volatility,
                    max_drawdown=excluded.max_drawdown,
                    sharpe=excluded.sharpe,
                    sortino=excluded.sortino,
                    alpha=COALESCE(excluded.alpha, fund_metrics.alpha),
                    beta=COALESCE(excluded.beta, fund_metrics.beta),
                    aum_cr=excluded.aum_cr,
                    aum_as_of=excluded.aum_as_of,
                    return_score=excluded.return_score,
                    risk_score=excluded.risk_score,
                    quality_score=excluded.quality_score,
                    size_score=excluded.size_score,
                    conservative_score=excluded.conservative_score,
                    moderate_score=excluded.moderate_score,
                    growth_score=excluded.growth_score,
                    aggressive_score=excluded.aggressive_score,
                    data_coverage=excluded.data_coverage
            """, (کد, *مقادیر))


# تعداد صندوق‌های ثبت‌شده و تعداد رکوردهای شاخص تاریخی را از پایگاه داده می‌خواند.
# خروجی، یک فرهنگ‌لغت شامل دو شمارنده است که برای نمایش وضعیت ذخیره‌سازی استفاده می‌شود.
def آمار_پایگاه_داده():
    آماده_سازی()
    with اتصال() as پایگاه:
        تعداد_صندوق = پایگاه.execute("SELECT COUNT(*) FROM funds").fetchone()[0]
        تعداد_شاخص = پایگاه.execute("SELECT COUNT(*) FROM fund_metrics").fetchone()[0]
    return {"funds": تعداد_صندوق, "metrics": تعداد_شاخص}
