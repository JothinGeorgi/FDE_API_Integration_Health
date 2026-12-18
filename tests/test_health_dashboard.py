import unittest
from datetime import datetime, timezone

from health_dashboard import build_report, classify_health
from starter_kit.integration_utils import compute_error_rate, percentile, summarize_integrations


def entry(integration, minute, status="success", latency=100):
    return {
        "integration": integration,
        "timestamp": f"2026-08-04T09:{minute:02d}:00",
        "_timestamp": datetime(2026, 8, 4, 9, minute, tzinfo=timezone.utc),
        "status": status,
        "latency_ms": latency,
    }


class IntegrationMetricsTests(unittest.TestCase):
    def test_timeout_is_counted_as_failure(self):
        self.assertAlmostEqual(compute_error_rate([
            {"status": "success"}, {"status": "timeout"}, {"status": "error"}
        ]), 200 / 3)

    def test_percentile_uses_nearest_rank(self):
        self.assertEqual(percentile([1, 2, 3, 4, 5], 95), 5)

    def test_summary_includes_timeout_and_status_breakdown(self):
        result = summarize_integrations([entry("ATS", 0), entry("ATS", 5, "timeout", 30000)])
        self.assertEqual(result["ATS"]["timeout_count"], 1)
        self.assertEqual(result["ATS"]["failure_count"], 1)
        self.assertEqual(result["ATS"]["status_breakdown"]["timeout"], 1)

    def test_health_classification(self):
        metrics = {"error_rate_pct": 30, "p95_latency_ms": 200}
        status, reasons = classify_health(metrics, 10, 25, 1000, 5000)
        self.assertEqual(status, "CRITICAL")
        self.assertTrue(reasons)

    def test_build_report_applies_window(self):
        logs = [entry("A", 0), entry("A", 30, "error"), entry("A", 55)]
        report = build_report(logs, window_minutes=30)
        self.assertEqual(report["totals"]["requests"], 2)


if __name__ == "__main__":
    unittest.main()
