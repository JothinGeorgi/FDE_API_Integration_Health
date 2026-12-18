"""Utilities for loading and summarizing API integration request logs.

The input format is intentionally small and dependency-free. Unknown statuses
are retained in the denominator so they cannot silently improve availability.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

KNOWN_STATUSES = {"success", "error", "timeout"}


def load_logs(path: str | Path) -> list[dict[str, Any]]:
    """Load and validate the top-level shape of a JSON request-log file."""
    with Path(path).open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or not isinstance(data.get("logs"), list):
        raise ValueError("Expected a JSON object containing a 'logs' array")
    return data["logs"]


def validate_log(log: dict[str, Any], index: int = 0) -> dict[str, Any]:
    """Validate a log entry and return a normalized copy."""
    if not isinstance(log, dict):
        raise ValueError(f"Log entry {index} must be an object")
    required = ("integration", "timestamp", "status", "latency_ms")
    missing = [key for key in required if key not in log]
    if missing:
        raise ValueError(f"Log entry {index} is missing: {', '.join(missing)}")
    if not isinstance(log["integration"], str) or not log["integration"].strip():
        raise ValueError(f"Log entry {index} has an invalid integration name")
    if not isinstance(log["status"], str) or not log["status"].strip():
        raise ValueError(f"Log entry {index} has an invalid status")
    try:
        timestamp = datetime.fromisoformat(log["timestamp"])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Log entry {index} has an invalid ISO timestamp") from exc
    latency = log["latency_ms"]
    if isinstance(latency, bool) or not isinstance(latency, (int, float)) or latency < 0:
        raise ValueError(f"Log entry {index} has an invalid latency_ms")
    normalized = dict(log)
    normalized["timestamp_parsed"] = timestamp
    normalized["status"] = log["status"].strip().lower()
    return normalized


def logs_for_integration(logs: list[dict[str, Any]], integration_name: str) -> list[dict[str, Any]]:
    return [entry for entry in logs if entry["integration"] == integration_name]


def compute_error_rate(logs: list[dict[str, Any]]) -> float:
    """Return failure percentage; errors, timeouts and unknown statuses fail."""
    if not logs:
        return 0.0
    failures = sum(1 for entry in logs if entry.get("status", "").lower() != "success")
    return failures / len(logs) * 100


def percentile(values: list[float], percentile_value: float) -> float | None:
    """Compute an interpolated percentile without third-party dependencies."""
    if not values:
        return None
    if not 0 <= percentile_value <= 100:
        raise ValueError("percentile_value must be between 0 and 100")
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile_value / 100
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def average_latency_ms(logs: list[dict[str, Any]]) -> float | None:
    """Average latency of successful requests only (timeouts distort averages)."""
    values = [float(entry["latency_ms"]) for entry in logs if entry.get("status", "").lower() == "success"]
    return sum(values) / len(values) if values else None


def summarize_integrations(logs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Return simple per-integration metrics, preserving the starter API."""
    integrations = sorted({entry["integration"] for entry in logs})
    summary: dict[str, dict[str, Any]] = {}
    for name in integrations:
        entries = logs_for_integration(logs, name)
        successful = [float(e["latency_ms"]) for e in entries if e.get("status", "").lower() == "success"]
        summary[name] = {
            "error_rate_pct": compute_error_rate(entries),
            "avg_latency_ms": average_latency_ms(entries),
            "p95_latency_ms": percentile(successful, 95),
            "count": len(entries),
            "success_count": sum(e.get("status", "").lower() == "success" for e in entries),
            "error_count": sum(e.get("status", "").lower() == "error" for e in entries),
            "timeout_count": sum(e.get("status", "").lower() == "timeout" for e in entries),
            "unknown_count": sum(e.get("status", "").lower() not in KNOWN_STATUSES for e in entries),
        }
    return summary
