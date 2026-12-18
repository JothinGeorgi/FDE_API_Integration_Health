# Solution Design — API Integration Health

## Problem and intended users

Brightline HR's Platform Operations team currently learns about third-party integration failures from customer support tickets. The v1 solution turns request logs into a compact operational view that identifies which integrations need attention and explains the signals behind each classification. The primary user is an operations engineer or platform operator reviewing the integrations at the start of the day.

## Scope and assumptions

- The supplied JSON file is the source of truth for v1. It contains 60 synthetic records across five integrations, not a live production feed.
- A request is successful only when `status` is `success`. `error`, `timeout`, and any unrecognized status count as failures. Unknown statuses are separately surfaced rather than discarded.
- Health is evaluated over the records supplied (or an optional trailing window relative to the newest timestamp in that file). The sample spans roughly one hour; it is too small to establish statistically robust production SLOs.
- A minimum of five requests is required to classify an integration. Below that, the result is `insufficient_data` rather than a potentially misleading green state.
- Thresholds are initial operational defaults, not customer-agreed SLAs: degraded at a failure rate of 5%; unhealthy at 20%; unhealthy when timeout rate reaches 10%; degraded when p95 successful-request latency exceeds 1,000 ms.
- Latency percentiles use successful requests only. Timeout latency is a configured/request timeout duration and is tracked separately, not mixed into normal response-time percentiles.
- The overall status is the worst integration status. This is intentionally conservative: one unhealthy integration should not be hidden by several healthy ones.

## Proposed implementation

The solution stays with Python's standard library to keep setup simple and avoid introducing a framework for a small take-home exercise.

1. **Input and validation** — `starter_kit/integration_utils.py` loads the existing JSON and validates required fields, timestamps, and non-negative numeric latency. The existing utility module is retained and improved.
2. **Health engine** — `health_monitor.py` calculates request counts, failure/timeout rates, average and p95 successful latency, status classifications, and human-readable reasons. Thresholds are centralized and can be overridden in code.
3. **Backend/API** — `app.py` exposes `/api/health` as JSON and `/healthz` for a basic process health check. It also serves the dashboard. A CLI JSON mode supports scripts and quick inspection.
4. **Operations dashboard** — `static/index.html` consumes the API and presents overall health, summary counts, per-integration metrics, classification reasons, and the analyzed data range. Refresh reloads the snapshot.
5. **Tests** — `tests/test_health_monitor.py` covers the seed data, timeout handling, unknown statuses, insufficient data, invalid timestamps, and time-window behavior.

## Health classification and trade-offs

A single composite score can be easy to read but difficult to explain and tune. V1 therefore uses explicit rules with reasons. Failure rate is calculated across all requests, so timeouts cannot disappear from the denominator. The 5% degraded and 20% unhealthy boundaries provide a useful starting signal for the synthetic dataset; the 10% timeout threshold separately catches severe timeout behavior. A p95 latency threshold is included to identify slow integrations even when requests succeed.

The overall state uses the worst integration rather than averaging health. This avoids masking a critical payroll or recruiting integration behind healthy notification traffic. The trade-off is that the aggregate may remain red because of one isolated integration; the per-integration table provides the context needed to triage it.

## Architecture and data flow

`integration_logs.json` → loader/validator → health aggregation/classification → `/api/health` JSON → browser dashboard. The browser does not calculate health itself; it renders the backend's canonical metrics and reasons. No database is introduced because the brief supplies a static snapshot and does not require historical persistence.

## Security, reliability, and operations

The implementation uses no credentials and makes no outbound network calls. It validates input before aggregation, returns structured error responses, logs server errors, sets basic response headers, and binds to localhost by default. For deployment beyond a local demo, put it behind an authenticated production web server, restrict access to operational users, add TLS, configure trusted data ingestion, and avoid exposing raw logs containing personal or payroll data. The built-in HTTP server is intended for this exercise, not production internet-facing hosting.

## Next steps with more time/data/budget

- Confirm thresholds with Marcus and integration owners using historical incident and support-ticket data; define per-integration SLOs and business criticality.
- Ingest logs continuously from a durable source, store time-series aggregates, and calculate rolling 5-minute/1-hour/24-hour windows.
- Add alert routing, deduplication, recovery notifications, and maintenance windows.
- Track volume anomalies, retry rates, HTTP status-code families, and latency distributions by endpoint/tenant.
- Add authentication/authorization, deployment configuration, structured observability, and integration/API contract tests.
- Consider an LLM-generated incident narrative only after deterministic metrics are trusted; any generated summary should cite the underlying metrics and never determine health status.

## Known limitations

This is a snapshot analyzer, not a monitoring agent: it cannot detect a failure that occurs after the last record or prove a third-party service is currently reachable. The supplied data is synthetic and small. There is no persistent database, scheduler, alert delivery, authentication, tenant segmentation, or live log connector. Thresholds need customer validation before production use.
