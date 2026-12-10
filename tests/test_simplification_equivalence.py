# -*- coding: utf-8 -*-
"""حفظ امتیازدهی قبلی و کنترل خروجی منطق جدید ساخت سبد."""

import importlib.util
import json
import subprocess
import tempfile
from pathlib import Path

import pandas as pd

# نسخه مبنا برای اطمینان از اینکه فرمول امتیازدهی ناخواسته تغییر نکرده است.
BASE_COMMIT = "70a52e050f8bf3e08ab57fef92926b80e06ab2b0"
ROOT = Path(__file__).resolve().parents[1]
SCORING_SNAPSHOT_PATH = ROOT / "data" / "comparison_snapshot.json"
PORTFOLIO_SNAPSHOT_PATH = ROOT / "data" / "latest_snapshot.json"


def load_module_from_path(module_name, file_path):
    """یک فایل پایتون را بدون تغییر فایل اصلی بارگذاری می‌کند."""
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_before_version():
    """نسخه قبلی امتیازدهی را مستقیماً از تاریخچه Git می‌گیرد."""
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
    if not SCORING_SNAPSHOT_PATH.exists() or not PORTFOLIO_SNAPSHOT_PATH.exists():
        raise FileNotFoundError("فایل داده ثابت یا آخرین snapshot پیدا نشد.")

    scoring_payload = json.loads(SCORING_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    portfolio_payload = json.loads(PORTFOLIO_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    scoring_rows = scoring_payload.get("results", [])
    portfolio_rows = portfolio_payload.get("results", [])
    if not scoring_rows or not portfolio_rows:
        raise AssertionError("فایل‌های داده برای مقایسه نتیجه‌ای ندارند.")

    # امتیازدهی با داده ثابت قدیمی مقایسه می‌شود تا فرمول آن بدون تغییر بماند.
    scoring_source = pd.DataFrame(scoring_rows)
    # ساخت سبد با آخرین داده روزانه انجام می‌شود تا خروجی به وضعیت فعلی نزدیک باشد.
    portfolio_source = pd.DataFrame(portfolio_rows)
    before = load_before_version()
    after = load_module_from_path("ranking_after", ROOT / "simple_ranking.py")

    old_ranked = before.رتبه_بندی(scoring_source)
    new_ranked = after.رتبه_بندی(scoring_source)
    columns = [
        "scheme_code", "return_score", "risk_score", "quality_score",
        "size_score", "Conservative_score", "Moderate_score",
        "Growth_score", "Aggressive_score", "Conservative_rank",
        "Moderate_rank", "Growth_rank", "Aggressive_rank"
    ]
    columns = [column for column in columns if column in old_ranked.columns and column in new_ranked.columns]
    old_scores = old_ranked[columns].sort_values("scheme_code").reset_index(drop=True)
    new_scores = new_ranked[columns].sort_values("scheme_code").reset_index(drop=True)
    pd.testing.assert_frame_equal(old_scores, new_scores, check_exact=True)

    profiles = ["Conservative", "Moderate", "Growth", "Aggressive"]
    summary = []

    for profile in profiles:
        score_column = profile + "_score"
        eligible = portfolio_source.dropna(subset=[score_column]).copy()

        portfolio = after.انتخاب_صندوق_های_متنوع(
            eligible, score_column, تعداد=5, حداکثر_از_هر_گروه=1, پروفایل=profile
        ).reset_index(drop=True)
        portfolio = after.محاسبه_وزن_سبد(portfolio, profile).reset_index(drop=True)

        if len(portfolio) != 5:
            raise AssertionError(f"پروفایل {profile} دقیقاً پنج صندوق پیشنهاد نداده است.")

        total_weight = float(portfolio["portfolio_weight"].sum())
        maximum_weight = float(portfolio["portfolio_weight"].max())
        if abs(total_weight - 100.0) > 0.000001:
            raise AssertionError(f"مجموع وزن‌های {profile} برابر ۱۰۰ نیست: {total_weight}")
        if maximum_weight > 40.0:
            raise AssertionError(f"سقف ۴۰ درصد در پروفایل {profile} رعایت نشده است.")

        # اگر یک گروه هدف نامزد معتبر داشته باشد، باید در سبد نماینده داشته باشد.
        target_assets = {
            "Conservative": {"debt", "hybrid", "equity"},
            "Moderate": {"debt", "hybrid", "equity", "alternative"},
            "Growth": {"debt", "hybrid", "equity", "alternative"},
            "Aggressive": {"debt", "hybrid", "equity", "alternative"},
        }[profile]
        available_assets = set(eligible["fund_group"].map(after.دسته_دارایی))
        selected_assets = set(portfolio["fund_group"].map(after.دسته_دارایی))
        if not (target_assets & available_assets).issubset(selected_assets):
            raise AssertionError(f"پوشش گروه‌های هدف در پروفایل {profile} ناقص است.")

        # سقف وزن صندوق‌های بخشی و متمرکز کنترل می‌شود.
        if profile in ["Growth", "Aggressive"]:
            cap = 10.0 if profile == "Growth" else 15.0
            for _, fund in portfolio.iterrows():
                focused = (
                    str(fund.get("fund_group", "")) in ["Equity - Sectoral", "Equity - Thematic"]
                    or bool(after.صنعت_صندوق(fund.get("scheme_name", "")))
                )
                if focused and float(fund["portfolio_weight"]) > cap:
                    raise AssertionError(f"سقف تمرکز صنعتی در پروفایل {profile} رعایت نشده است.")

        summary.append({
            "profile": profile,
            "funds": portfolio["scheme_code"].astype(str).tolist(),
            "names": portfolio["scheme_name"].astype(str).tolist(),
            "groups": portfolio["fund_group"].astype(str).tolist(),
            "weights": portfolio["portfolio_weight"].astype(float).tolist(),
            "total_weight": total_weight,
            "maximum_weight": maximum_weight,
            "scoring_unchanged": True,
            "portfolio_logic_updated": True,
        })

    report = {
        "status": "success",
        "baseline_commit": BASE_COMMIT,
        "scoring_snapshot_date": scoring_payload.get("metrics_as_of"),
        "input_snapshot_date": portfolio_payload.get("metrics_as_of"),
        "input_rows": len(portfolio_source),
        "profiles_compared": len(profiles),
        "all_scoring_outputs_identical": True,
        "portfolio_outputs_intentionally_updated": True,
        "profiles": summary,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
