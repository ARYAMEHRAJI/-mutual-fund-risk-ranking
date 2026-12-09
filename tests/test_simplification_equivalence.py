# -*- coding: utf-8 -*-
"""مقایسه خروجی رتبه‌بندی نسخه قبل و بعد از ساده‌سازی با ورودی کاملاً یکسان."""

import importlib.util
import json
import subprocess
import tempfile
from pathlib import Path

import pandas as pd

# این شناسه، نسخه مبنا قبل از شروع ساده‌سازی واقعی کدهاست.
BASE_COMMIT = "70a52e050f8bf3e08ab57fef92926b80e06ab2b0"
ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT_PATH = ROOT / "data" / "comparison_snapshot.json"


def load_module_from_path(module_name, file_path):
    """یک فایل پایتون را بدون تغییر فایل اصلی بارگذاری می‌کند."""
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_before_version():
    """نسخه قبلی تابع‌های رتبه‌بندی را مستقیماً از تاریخچه Git می‌گیرد."""
    result = subprocess.run(
        ["git", "show", f"{BASE_COMMIT}:simple_ranking.py"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    temporary_file = Path(tempfile.gettempdir()) / "simple_ranking_before.py"
    temporary_file.write_text(result.stdout, encoding="utf-8")
    return load_module_from_path("ranking_before", temporary_file)


def main():
    if not SNAPSHOT_PATH.exists():
        raise FileNotFoundError("فایل داده ثابت برای مقایسه پیدا نشد.")

    payload = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    rows = payload.get("results", [])
    if not rows:
        raise AssertionError("فایل داده ثابت، نتیجه‌ای برای مقایسه ندارد.")

    # هر دو نسخه دقیقاً همین ۱۰۱۰ ردیف و همین مقادیر را دریافت می‌کنند.
    source = pd.DataFrame(rows)
    before = load_before_version()
    after = load_module_from_path("ranking_after", ROOT / "simple_ranking.py")

    profiles = ["Conservative", "Moderate", "Growth", "Aggressive"]
    summary = []

    for profile in profiles:
        score_column = profile + "_score"
        if score_column not in source.columns:
            raise AssertionError(f"ستون امتیاز {profile} در داده ورودی وجود ندارد.")

        eligible = source.dropna(subset=[score_column]).copy()

        old_selection = before.انتخاب_صندوق_های_متنوع(
            eligible, score_column, تعداد=5, حداکثر_از_هر_گروه=1, پروفایل=profile
        ).reset_index(drop=True)
        new_selection = after.انتخاب_صندوق_های_متنوع(
            eligible, score_column, تعداد=5, حداکثر_از_هر_گروه=1, پروفایل=profile
        ).reset_index(drop=True)

        old_portfolio = before.محاسبه_وزن_سبد(old_selection, profile).reset_index(drop=True)
        new_portfolio = after.محاسبه_وزن_سبد(new_selection, profile).reset_index(drop=True)

        # مقایسه دقیق همه ستون‌ها، ترتیب صندوق‌ها، امتیازها و وزن‌ها.
        pd.testing.assert_frame_equal(old_portfolio, new_portfolio, check_exact=True)

        if len(new_portfolio) != 5:
            raise AssertionError(f"پروفایل {profile} دقیقاً پنج صندوق پیشنهاد نداده است.")

        total_weight = float(new_portfolio["portfolio_weight"].sum())
        maximum_weight = float(new_portfolio["portfolio_weight"].max())
        if abs(total_weight - 100.0) > 0.000001:
            raise AssertionError(f"مجموع وزن‌های {profile} برابر ۱۰۰ نیست: {total_weight}")
        if maximum_weight > 40.0:
            raise AssertionError(f"سقف ۴۰ درصد در پروفایل {profile} رعایت نشده است.")

        summary.append({
            "profile": profile,
            "funds": new_portfolio["scheme_code"].astype(str).tolist(),
            "names": new_portfolio["scheme_name"].astype(str).tolist(),
            "groups": new_portfolio["fund_group"].astype(str).tolist(),
            "weights": new_portfolio["portfolio_weight"].astype(float).tolist(),
            "total_weight": total_weight,
            "maximum_weight": maximum_weight,
            "identical_before_after": True,
        })

    report = {
        "status": "success",
        "baseline_commit": BASE_COMMIT,
        "input_snapshot_date": payload.get("metrics_as_of"),
        "input_rows": len(source),
        "profiles_compared": len(profiles),
        "all_outputs_identical": True,
        "profiles": summary,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
