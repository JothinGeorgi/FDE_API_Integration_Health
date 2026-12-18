"""Utilities for loading and summarising third-party integration request logs.

The starter implementation intentionally stays dependency-free. All non-success
outcomes (including timeouts) are treated as failed requests for health scoring.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def parse_timestamp(value: str) -> datetime:
    """Parse an ISO-8601 timestamp; naive values are interpreted as UTC."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def load_logs(path: str | Path) -> list[dict[str, Any]]:
    """Load and validate the JSON log file."""
    with open(path, encoding="utf-8") as file:
        payload = json.load(file)
    if not isinstance(payload, dict) or not isinstance(payload.get("logs"), list):
        raise ValueError("Input must be a JSON object containing a 'logs' array")

    logs: list[dict[str, Any]] = []
    required = ("integration", "timestamp", "status")
    for index, item in enumerate(payload["logs"]):
        if not isinstance(item, dict):
            raise ValueError(f"Log entry {index} must be an object")
        missing = [field for field in required if not item.get(field)]
        if missing:
            raise ValueError(f"Log entry {index} is missing: {', '.join(missing)}")
        try:
            timestamp = parse_timestamp(str(item["timestamp"]))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Log entry {index} has an invalid timestamp") from exc
        latency = item.get("latency_ms")
        if latency is not None and (not isinstance(latency, (int, float)) or latency < 0):
            raise ValueError(f"Log entry {index} has an invalid latency_ms")
        normalized = dict(item)
        normalized["_timestamp"] = timestamp
        normalized["status"] = str(item["status"]).strip().lower()
        logs.append(normalized)
    return logs


def logs_for_integration(logs: Iterable[dict[str, Any]], integration_name: str) -> list[dict[str, Any]]:
    return [entry for entry in logs if entry["integration"] == integration_name]


def compute_error_rate(logs: Iterable[dict[str, Any]]) -> float:
    """Return non-success outcomes / all outcomes as a percentage."""
    entries = list(logs)
    if not entries:
        return 0.0
    failures = sum(entry.get("status") != "success" for entry in entries)
    return failures / len(entries) * 100


def percentile(values: list[float], percentile_value: float) -> float | None:
    """Nearest-rank percentile (p95 is stable and easy to explain operationally)."""
    if not values:
        return None
    if not 0 < percentile_value <= 100:
        raise ValueError("percentile_value must be in (0, 100]")
    ordered = sorted(values)
    rank = max(1, int((percentile_value / 100) * len(ordered) + 0.999999))
    return float(ordered[rank - 1])


def average_latency_ms(logs: Iterable[dict[str, Any]]) -> float | None:
    latencies = [float(entry["latency_ms"]) for entry in logs
                 if entry.get("status") == "success" and entry.get("latency_ms") is not None]
    return sum(latencies) / len(latencies) if latencies else None


def summarize_integrations(logs: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Return outcome counts and latency metrics for each integration."""
    entries = list(logs)
    summary: dict[str, dict[str, Any]] = {}
    for name in sorted({entry["integration"] for entry in entries}):
        group = logs_for_integration(entries, name)
        statuses = Counter(entry["status"] for entry in group)
        all_latencies = [float(entry["latency_ms"]) for entry in group
                         if entry.get("latency_ms") is not None]
        success_latencies = [float(entry["latency_ms"]) for entry in group
                             if entry["status"] == "success" and entry.get("latency_ms") is not None]
        summary[name] = {
            "count": len(group),
            "success_count": statuses.get("success", 0),
            "failure_count": len(group) - statuses.get("success", 0),
            "timeout_count": statuses.get("timeout", 0),
            "error_rate_pct": compute_error_rate(group),
            "status_breakdown": dict(sorted(statuses.items())),
            "avg_latency_ms": average_latency_ms(group),
            "p95_latency_ms": percentile(all_latencies, 95),
            "last_seen": max(entry["_timestamp"] for entry in group).isoformat(),
        }
    return summary
