import json
import tempfile
import unittest
from pathlib import Path

from health_monitor import build_health_report
from starter_kit.integration_utils import compute_error_rate, load_logs, validate_log

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "starter_kit" / "data" / "integration_logs.json"


class HealthMonitorTests(unittest.TestCase):
    def test_seed_dataset_has_expected_volume_and_integrations(self):
        logs = load_logs(DATA)
        self.assertEqual(len(logs), 60)
        report = build_health_report(logs)
        self.assertEqual(len(report["integrations"]), 5)

    def test_timeouts_count_as_failures(self):
        self.assertAlmostEqual(compute_error_rate([{"status": "success"}, {"status": "timeout"}]), 50.0)

    def test_seed_health_classifications(self):
        report = build_health_report(load_logs(DATA))
        by_name = {item["integration"]: item for item in report["integrations"]}
        self.assertEqual(by_name["Slack Notifications"]["health"], "degraded")
        self.assertEqual(by_name["ADP Payroll Sync"]["health"], "unhealthy")
        self.assertEqual(by_name["DocuSign Envelope API"]["health"], "unhealthy")
        self.assertEqual(by_name["Workday Directory Sync"]["health"], "degraded")
        self.assertEqual(by_name["Greenhouse ATS Sync"]["health"], "unhealthy")
        self.assertEqual(report["overall_health"], "unhealthy")

    def test_unknown_status_is_counted_as_failure_and_explained(self):
        logs = [{"integration":"X","timestamp":"2026-01-01T00:00:00","status":"success","latency_ms":10} for _ in range(4)]
        logs.append({"integration":"X","timestamp":"2026-01-01T00:01:00","status":"queued","latency_ms":20})
        result = build_health_report(logs)["integrations"][0]
        self.assertEqual(result["unknown_status_count"], 1)
        self.assertEqual(result["failure_rate_pct"], 20.0)
        self.assertEqual(result["health"], "unhealthy")

    def test_insufficient_data(self):
        log = {"integration":"X","timestamp":"2026-01-01T00:00:00","status":"success","latency_ms":1}
        self.assertEqual(build_health_report([log])["integrations"][0]["health"], "insufficient_data")

    def test_bad_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            validate_log({"integration":"X","timestamp":"bad","status":"success","latency_ms":1}, 0)

    def test_optional_window_uses_latest_log_timestamp(self):
        logs = [
            {"integration":"X","timestamp":"2026-01-01T00:00:00","status":"error","latency_ms":1},
            {"integration":"X","timestamp":"2026-01-01T00:55:00","status":"success","latency_ms":1},
        ]
        report = build_health_report(logs, window_minutes=10)
        self.assertEqual(report["total_requests"], 1)
        self.assertEqual(report["integrations"][0]["health"], "insufficient_data")


if __name__ == "__main__":
    unittest.main()
