import unittest
from datetime import datetime, timezone

import pandas as pd

from simple_validation import (
    validate_fund_metadata,
    validate_nav_data,
    validate_nav_against_amfi,
    validate_aum_data,
    validate_snapshot_payload,
    india_today,
)


class TestMetadataValidation(unittest.TestCase):
    def test_rejects_duplicate_scheme_code_with_conflicting_names(self):
        data = pd.DataFrame([
            {"scheme_code": "101", "scheme_name": "Fund A", "is_active": True,
             "scheme_plan": "Direct", "scheme_option": "Growth",
             "scheme_type": "Open Ended Schemes", "first_date": "2020-01-01"},
            {"scheme_code": "101", "scheme_name": "Fund B", "is_active": True,
             "scheme_plan": "Direct", "scheme_option": "Growth",
             "scheme_type": "Open Ended Schemes", "first_date": "2020-01-01"},
        ])
        with self.assertRaises(ValueError):
            validate_fund_metadata(data)

    def test_normalizes_codes_and_deduplicates_identical_records(self):
        row = {"scheme_code": "101.0", "scheme_name": "Fund A", "is_active": True,
               "scheme_plan": "Direct", "scheme_option": "Growth",
               "scheme_type": "Open Ended Schemes", "first_date": "2020-01-01"}
        result = validate_fund_metadata(pd.DataFrame([row, row]))
        self.assertEqual(len(result), 1)
        self.assertEqual(result.loc[0, "scheme_code"], "101")


class TestNavValidation(unittest.TestCase):
    def test_removes_future_invalid_unexpected_and_stale_rows(self):
        today = india_today()
        fresh = today - pd.Timedelta(days=1)
        old = today - pd.Timedelta(days=20)
        data = pd.DataFrame([
            {"scheme_code": "101", "scheme_name": "Fund A", "date": fresh, "nav": 100},
            {"scheme_code": "101", "scheme_name": "Fund A", "date": today + pd.Timedelta(days=1), "nav": 101},
            {"scheme_code": "101", "scheme_name": "Fund A", "date": fresh, "nav": -1},
            {"scheme_code": "202", "scheme_name": "Fund B", "date": old, "nav": 50},
            {"scheme_code": "999", "scheme_name": "Unexpected", "date": fresh, "nav": 10},
        ])
        result, report = validate_nav_data(data, expected_codes=["101", "202"])
        self.assertEqual(set(result["scheme_code"]), {"101"})
        self.assertEqual(report["future_rows_removed"], 1)
        self.assertIn("999", report["unexpected_scheme_codes"])
        self.assertIn("202", report["stale_scheme_codes"])

    def test_matches_latest_nav_with_official_amfi_file(self):
        today = india_today()
        source = pd.DataFrame([
            {"scheme_code": "101", "scheme_name": "Fund A", "date": today, "nav": 100.1234},
            {"scheme_code": "101", "scheme_name": "Fund A", "date": today - pd.Timedelta(days=1), "nav": 100.0},
            {"scheme_code": "202", "scheme_name": "Fund B", "date": today, "nav": 50.0},
        ])
        official = pd.DataFrame([
            {"scheme_code": "101", "date": today, "nav": 100.1234},
            {"scheme_code": "202", "date": today, "nav": 51.0},
        ])
        result, report = validate_nav_against_amfi(
            source, official, expected_codes=["101", "202"],
            minimum_match_ratio=0.5
        )
        self.assertEqual(set(result["scheme_code"]), {"101"})
        self.assertEqual(report["matched_funds"], 1)
        self.assertEqual(report["mismatched_funds"], 1)

    def test_stops_when_amfi_match_coverage_is_too_low(self):
        today = india_today()
        source = pd.DataFrame([
            {"scheme_code": "101", "date": today, "nav": 100.0},
        ])
        official = pd.DataFrame([
            {"scheme_code": "202", "date": today, "nav": 50.0},
        ])
        with self.assertRaises(ValueError):
            validate_nav_against_amfi(
                source, official, expected_codes=["101", "202"],
                minimum_match_ratio=0.95
            )

    def test_quarantines_conflicting_duplicate_nav_rows(self):
        today = india_today()
        data = pd.DataFrame([
            {"scheme_code": "101", "scheme_name": "Fund A", "date": today - pd.Timedelta(days=1), "nav": 100},
            {"scheme_code": "101", "scheme_name": "Fund A", "date": today - pd.Timedelta(days=1), "nav": 120},
            {"scheme_code": "202", "scheme_name": "Fund B", "date": today - pd.Timedelta(days=1), "nav": 80},
        ])
        result, report = validate_nav_data(data)
        self.assertEqual(set(result["scheme_code"]), {"202"})
        self.assertEqual(report["conflicting_duplicate_scheme_codes"], ["101"])

    def test_quarantines_suspicious_large_daily_jump(self):
        today = india_today()
        dates = [today - pd.Timedelta(days=3), today - pd.Timedelta(days=2),
                 today - pd.Timedelta(days=1)]
        data = pd.DataFrame([
            {"scheme_code": "101", "scheme_name": "Fund A", "date": dates[0], "nav": 100},
            {"scheme_code": "101", "scheme_name": "Fund A", "date": dates[1], "nav": 180},
            {"scheme_code": "101", "scheme_name": "Fund A", "date": dates[2], "nav": 181},
            {"scheme_code": "202", "scheme_name": "Fund B", "date": dates[0], "nav": 100},
            {"scheme_code": "202", "scheme_name": "Fund B", "date": dates[1], "nav": 101},
            {"scheme_code": "202", "scheme_name": "Fund B", "date": dates[2], "nav": 102},
        ])
        result, report = validate_nav_data(data)
        self.assertEqual(set(result["scheme_code"]), {"202"})
        self.assertEqual(report["suspicious_jump_scheme_codes"], ["101"])



class TestAumValidation(unittest.TestCase):
    def test_quarantines_conflicting_aum_for_same_date(self):
        today = india_today()
        data = pd.DataFrame([
            {"scheme_code": "101", "aum_cr": 125.0, "aum_as_of": today - pd.Timedelta(days=1)},
            {"scheme_code": "101", "aum_cr": 140.0, "aum_as_of": today - pd.Timedelta(days=1)},
            {"scheme_code": "202", "aum_cr": 80.0, "aum_as_of": today - pd.Timedelta(days=1)},
        ])
        result, report = validate_aum_data(data)
        self.assertEqual(set(result["scheme_code"]), {"202"})
        self.assertEqual(report["conflicting_aum_funds"], ["101"])

    def test_keeps_only_fresh_positive_finite_aum(self):
        today = india_today()
        data = pd.DataFrame([
            {"scheme_code": "101", "aum_cr": 125.0, "aum_as_of": today - pd.Timedelta(days=1)},
            {"scheme_code": "202", "aum_cr": -5.0, "aum_as_of": today - pd.Timedelta(days=1)},
            {"scheme_code": "303", "aum_cr": 80.0, "aum_as_of": today - pd.Timedelta(days=20)},
        ])
        result, report = validate_aum_data(data, expected_codes=["101", "202", "303"])
        self.assertEqual(set(result["scheme_code"]), {"101"})
        self.assertEqual(report["valid_aum_funds"], 1)
        self.assertIn("303", report["stale_aum_funds"])

class TestSnapshotValidation(unittest.TestCase):
    def make_snapshot(self):
        today = india_today().strftime("%Y-%m-%d")
        return {
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "metrics_as_of": today,
            "source_funds": 10,
            "eligible_funds": 5,
            "analyzed_funds": 1,
            "results": [{
                "scheme_code": "101",
                "scheme_name": "Fund A",
                "fund_group": "Equity - Large Cap",
                "metrics_as_of": today,
                "volatility": 0.15,
                "max_drawdown": -0.20,
                "Moderate_score": 75.0,
            }],
        }

    def test_accepts_valid_snapshot(self):
        self.assertIsNotNone(validate_snapshot_payload(self.make_snapshot()))

    def test_rejects_duplicate_fund_codes(self):
        payload = self.make_snapshot()
        payload["results"].append(dict(payload["results"][0]))
        payload["analyzed_funds"] = 2
        with self.assertRaises(ValueError):
            validate_snapshot_payload(payload)

    def test_rejects_impossible_drawdown_and_score(self):
        payload = self.make_snapshot()
        payload["results"][0]["max_drawdown"] = 0.15
        with self.assertRaises(ValueError):
            validate_snapshot_payload(payload)
        payload = self.make_snapshot()
        payload["results"][0]["Moderate_score"] = 130
        with self.assertRaises(ValueError):
            validate_snapshot_payload(payload)


if __name__ == "__main__":
    unittest.main()
