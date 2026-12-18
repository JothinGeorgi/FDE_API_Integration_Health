"""Generate a self-contained HTML health dashboard from integration request logs."""
from __future__ import annotations

import argparse
import html
import json
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

from starter_kit.integration_utils import load_logs, summarize_integrations

DEFAULT_DATA = Path(__file__).parent / "starter_kit" / "data" / "integration_logs.json"


def classify_health(metrics: dict[str, Any], warning_error_pct: float,
                    critical_error_pct: float, warning_p95_ms: float,
                    critical_p95_ms: float) -> tuple[str, list[str]]:
    reasons: list[str] = []
    error_rate = metrics["error_rate_pct"]
    p95 = metrics["p95_latency_ms"]
    if error_rate >= critical_error_pct:
        reasons.append(f"Failure rate {error_rate:.1f}% is at/above {critical_error_pct:g}% critical threshold")
    elif error_rate >= warning_error_pct:
        reasons.append(f"Failure rate {error_rate:.1f}% is at/above {warning_error_pct:g}% warning threshold")
    if p95 is not None and p95 >= critical_p95_ms:
        reasons.append(f"p95 latency {p95:,.0f} ms is at/above {critical_p95_ms:,.0f} ms critical threshold")
    elif p95 is not None and p95 >= warning_p95_ms:
        reasons.append(f"p95 latency {p95:,.0f} ms is at/above {warning_p95_ms:,.0f} ms warning threshold")

    if error_rate >= critical_error_pct or (p95 is not None and p95 >= critical_p95_ms):
        return "CRITICAL", reasons
    if error_rate >= warning_error_pct or (p95 is not None and p95 >= warning_p95_ms):
        return "WARNING", reasons
    return "HEALTHY", ["No configured failure-rate or latency threshold breached"]


def build_report(logs: list[dict[str, Any]], window_minutes: int | None = None,
                 warning_error_pct: float = 10.0, critical_error_pct: float = 25.0,
                 warning_p95_ms: float = 1000.0, critical_p95_ms: float = 5000.0) -> dict[str, Any]:
    if not logs:
        raise ValueError("No request logs found")
    if window_minutes is not None:
        newest = max(entry["_timestamp"] for entry in logs)
        cutoff = newest - timedelta(minutes=window_minutes)
        logs = [entry for entry in logs if entry["_timestamp"] >= cutoff]
    if not logs:
        raise ValueError("No request logs fall within the selected time window")

    summaries = summarize_integrations(logs)
    integrations = []
    for name, metrics in summaries.items():
        health, reasons = classify_health(metrics, warning_error_pct, critical_error_pct,
                                          warning_p95_ms, critical_p95_ms)
        integrations.append({"name": name, **metrics, "health": health, "reasons": reasons})

    totals = {
        "requests": len(logs),
        "successes": sum(entry["status"] == "success" for entry in logs),
        "failures": sum(entry["status"] != "success" for entry in logs),
        "integrations": len(integrations),
        "healthy": sum(item["health"] == "HEALTHY" for item in integrations),
        "warning": sum(item["health"] == "WARNING" for item in integrations),
        "critical": sum(item["health"] == "CRITICAL" for item in integrations),
    }
    timestamps = [entry["_timestamp"] for entry in logs]
    return {
        "generated_at": max(timestamps).isoformat(),
        "period_start": min(timestamps).isoformat(),
        "period_end": max(timestamps).isoformat(),
        "window_minutes": window_minutes,
        "thresholds": {"warning_error_pct": warning_error_pct,
                       "critical_error_pct": critical_error_pct,
                       "warning_p95_ms": warning_p95_ms,
                       "critical_p95_ms": critical_p95_ms},
        "totals": totals,
        "integrations": integrations,
    }


def render_html(report: dict[str, Any]) -> str:
    totals = report["totals"]
    card_parts = []
    for item in report["integrations"]:
        avg_latency = "—" if item["avg_latency_ms"] is None else f"{item['avg_latency_ms']:,.0f} ms"
        card_parts.append(
            f'<article class="card {item["health"].lower()}">'
            f'<div class="card-top"><h2>{html.escape(item["name"])}</h2>'
            f'<span class="pill">{item["health"]}</span></div>'
            f'<div class="metrics"><div><strong>{item["error_rate_pct"]:.1f}%</strong><small>Failure rate</small></div>'
            f'<div><strong>{item["p95_latency_ms"]:,.0f} ms</strong><small>p95 latency</small></div>'
            f'<div><strong>{item["count"]}</strong><small>Requests</small></div>'
            f'<div><strong>{item["timeout_count"]}</strong><small>Timeouts</small></div></div>'
            f'<p class="reason">{html.escape("; ".join(item["reasons"]))}</p>'
            f'<details><summary>Request breakdown</summary><p>{html.escape(json.dumps(item["status_breakdown"]))}</p>'
            f'<p>Successful-request average latency: {avg_latency}</p></details>'
            '</article>'
        )
    cards = "".join(card_parts)
    start = html.escape(report["period_start"])
    end = html.escape(report["period_end"])
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Brightline HR · Integration Health</title>
<style>
:root{{--bg:#f4f6fa;--ink:#182230;--muted:#667085;--line:#e4e7ec;--green:#16804a;--amber:#a15c00;--red:#c43232}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}}
main{{max-width:1100px;margin:40px auto;padding:0 22px}}header{{margin-bottom:25px}}h1{{font-size:30px;margin:0}}.sub{{color:var(--muted);margin:5px 0}}
.overview{{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin:22px 0}}
.stat,.card{{background:white;border:1px solid var(--line);border-radius:13px;padding:17px;box-shadow:0 2px 8px #10182808}}
.stat strong{{display:block;font-size:25px}}.stat span,small{{color:var(--muted)}}.cards{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}}
.card{{border-left:5px solid var(--green)}}.card.warning{{border-left-color:#e49a24}}.card.critical{{border-left-color:var(--red)}}
.card-top{{display:flex;justify-content:space-between;gap:10px;align-items:center}}h2{{font-size:18px;margin:0}}.pill{{font-size:11px;font-weight:800;letter-spacing:.04em;padding:4px 9px;border-radius:99px;background:#e7f6ed;color:var(--green)}}
.warning .pill{{background:#fff2d9;color:var(--amber)}}.critical .pill{{background:#fde8e8;color:var(--red)}}
.metrics{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:9px;margin:19px 0 12px}}.metrics strong{{display:block;font-size:19px}}.metrics small{{font-size:11px}}
.reason{{min-height:45px;margin:10px 0;color:#475467}}details{{border-top:1px solid var(--line);padding-top:10px;color:var(--muted);font-size:13px}}summary{{cursor:pointer;font-weight:600}}
footer{{color:var(--muted);font-size:12px;margin:22px 0}}@media(max-width:760px){{.overview{{grid-template-columns:repeat(2,1fr)}}.cards{{grid-template-columns:1fr}}}}
</style></head><body><main>
<header><h1>Integration health</h1><p class="sub">Brightline HR · Request-log snapshot · {start} — {end}</p></header>
<section class="overview">
<div class="stat"><strong>{totals["integrations"]}</strong><span>Integrations</span></div>
<div class="stat"><strong>{totals["requests"]}</strong><span>Requests observed</span></div>
<div class="stat"><strong>{totals["successes"]}</strong><span>Successful</span></div>
<div class="stat"><strong>{totals["failures"]}</strong><span>Failed / timed out</span></div>
<div class="stat"><strong>{totals["critical"]}</strong><span>Critical integrations</span></div>
</section><section class="cards">{cards}</section>
<footer>Generated from the supplied request logs. Failure rate counts every non-success status, including timeouts. Latency p95 includes all requests with a recorded latency. This is a batch snapshot, not live monitoring.</footer>
</main></body></html>'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a Brightline HR integration health report")
    parser.add_argument("--input", type=Path, default=DEFAULT_DATA, help="Path to integration request-log JSON")
    parser.add_argument("--output", type=Path, default=Path("integration-health.html"), help="HTML dashboard output")
    parser.add_argument("--json-output", type=Path, default=None, help="Optional machine-readable JSON report")
    parser.add_argument("--window-minutes", type=int, default=60, help="Rolling window relative to newest log (0 disables filtering)")
    parser.add_argument("--warning-error-pct", type=float, default=10.0)
    parser.add_argument("--critical-error-pct", type=float, default=25.0)
    parser.add_argument("--warning-p95-ms", type=float, default=1000.0)
    parser.add_argument("--critical-p95-ms", type=float, default=5000.0)
    args = parser.parse_args()
    if args.window_minutes < 0:
        parser.error("--window-minutes must be zero or greater")
    if not (0 <= args.warning_error_pct < args.critical_error_pct <= 100):
        parser.error("Error-rate thresholds must satisfy 0 <= warning < critical <= 100")
    if not (0 <= args.warning_p95_ms < args.critical_p95_ms):
        parser.error("Latency thresholds must satisfy 0 <= warning < critical")
    return args


def main() -> int:
    args = parse_args()
    try:
        logs = load_logs(args.input)
        report = build_report(logs, None if args.window_minutes == 0 else args.window_minutes,
                              args.warning_error_pct, args.critical_error_pct,
                              args.warning_p95_ms, args.critical_p95_ms)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_html(report), encoding="utf-8")
        if args.json_output:
            args.json_output.parent.mkdir(parents=True, exist_ok=True)
            args.json_output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Health dashboard written to: {args.output.resolve()}")
        print(f"Observed {report['totals']['requests']} requests across {report['totals']['integrations']} integrations")
        for item in report["integrations"]:
            print(f"{item['health']:8} {item['name']}: {item['error_rate_pct']:.1f}% failures, "
                  f"p95 {item['p95_latency_ms']:,.0f} ms")
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
