"""Health classification and aggregation for API integrations."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from starter_kit.integration_utils import percentile

DEFAULT_THRESHOLDS = {
    "degraded_failure_rate_pct": 5.0,
    "unhealthy_failure_rate_pct": 20.0,
    "degraded_p95_latency_ms": 1000.0,
    "unhealthy_timeout_rate_pct": 10.0,
    "minimum_requests": 5,
}


def _round(value: float | None, digits: int = 1) -> float | None:
    return round(value, digits) if value is not None else None


def analyze_integration(name: str, entries: list[dict[str, Any]], thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    limits = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    total = len(entries)
    successes = sum(e["status"] == "success" for e in entries)
    errors = sum(e["status"] == "error" for e in entries)
    timeouts = sum(e["status"] == "timeout" for e in entries)
    unknown = total - successes - errors - timeouts
    failures = total - successes
    failure_rate = failures / total * 100 if total else 0.0
    timeout_rate = timeouts / total * 100 if total else 0.0
    success_latencies = [float(e["latency_ms"]) for e in entries if e["status"] == "success"]
    avg_latency = sum(success_latencies) / len(success_latencies) if success_latencies else None
    p95_latency = percentile(success_latencies, 95)

    reasons: list[str] = []
    if total < limits["minimum_requests"]:
        status = "insufficient_data"
        reasons.append(f"Only {total} request(s); at least {limits['minimum_requests']} are required for a health classification.")
    else:
        unhealthy = False
        degraded = False
        if failure_rate >= limits["unhealthy_failure_rate_pct"]:
            unhealthy = True
            reasons.append(f"Failure rate is {failure_rate:.1f}% (unhealthy threshold: {limits['unhealthy_failure_rate_pct']:.1f}%).")
        elif failure_rate >= limits["degraded_failure_rate_pct"]:
            degraded = True
            reasons.append(f"Failure rate is {failure_rate:.1f}% (degraded threshold: {limits['degraded_failure_rate_pct']:.1f}%).")
        if timeout_rate >= limits["unhealthy_timeout_rate_pct"]:
            unhealthy = True
            reasons.append(f"Timeout rate is {timeout_rate:.1f}% (unhealthy threshold: {limits['unhealthy_timeout_rate_pct']:.1f}%).")
        if p95_latency is not None and p95_latency > limits["degraded_p95_latency_ms"]:
            degraded = True
            reasons.append(f"Successful-request p95 latency is {p95_latency:.0f} ms (degraded threshold: {limits['degraded_p95_latency_ms']:.0f} ms).")
        if unknown:
            degraded = True
            reasons.append(f"{unknown} request(s) have unrecognized status values and are counted as failures.")
        status = "unhealthy" if unhealthy else "degraded" if degraded else "healthy"
        if status == "healthy":
            reasons.append("No configured failure-rate, timeout-rate or latency threshold was breached.")

    return {
        "integration": name,
        "health": status,
        "request_count": total,
        "success_count": successes,
        "error_count": errors,
        "timeout_count": timeouts,
        "unknown_status_count": unknown,
        "failure_rate_pct": _round(failure_rate),
        "timeout_rate_pct": _round(timeout_rate),
        "avg_success_latency_ms": _round(avg_latency),
        "p95_success_latency_ms": _round(p95_latency),
        "last_seen": max((e["timestamp_parsed"] for e in entries), default=None).isoformat() if entries else None,
        "reasons": reasons,
    }


def build_health_report(logs: list[dict[str, Any]], window_minutes: int | None = None, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate, optionally window, and summarize all integration request logs."""
    from starter_kit.integration_utils import validate_log

    validated = [validate_log(entry, i) for i, entry in enumerate(logs)]
    if window_minutes is not None:
        if window_minutes <= 0:
            raise ValueError("window_minutes must be positive")
        newest = max((e["timestamp_parsed"] for e in validated), default=None)
        if newest is not None:
            cutoff = newest.timestamp() - window_minutes * 60
            validated = [e for e in validated if e["timestamp_parsed"].timestamp() >= cutoff]

    names = sorted({entry["integration"] for entry in validated})
    integrations = []
    for name in names:
        entries = [entry for entry in validated if entry["integration"] == name]
        integrations.append(analyze_integration(name, entries, thresholds))

    counts = {key: sum(item["health"] == key for item in integrations) for key in ("healthy", "degraded", "unhealthy", "insufficient_data")}
    total_requests = len(validated)
    total_successes = sum(e["status"] == "success" for e in validated)
    overall_failure_rate = (total_requests - total_successes) / total_requests * 100 if total_requests else 0.0
    if not integrations:
        overall = "insufficient_data"
    elif counts["unhealthy"]:
        overall = "unhealthy"
    elif counts["degraded"] or counts["insufficient_data"]:
        overall = "degraded"
    else:
        overall = "healthy"

    timestamps = [e["timestamp_parsed"] for e in validated]
    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "data_window": {
            "start": min(timestamps).isoformat() if timestamps else None,
            "end": max(timestamps).isoformat() if timestamps else None,
            "window_minutes": window_minutes,
        },
        "overall_health": overall,
        "integration_counts": counts,
        "total_requests": total_requests,
        "overall_failure_rate_pct": round(overall_failure_rate, 1),
        "thresholds": {**DEFAULT_THRESHOLDS, **(thresholds or {})},
        "integrations": integrations,
    }
