# Brightline HR — API Integration Health

## Problem and v1 outcome

Brightline HR's Platform Ops team currently discovers third-party integration failures from customer support tickets. The v1 goal is a glanceable, explainable snapshot that converts request logs into a health state for each integration and shows the evidence behind that state. It is deliberately a batch report over the supplied JSON dataset, not a claim of live monitoring.

## Assumptions and health model

- A request with `status == success` is successful. Every other observed status (including `error`, `timeout`, and future non-success values) is a failed outcome for the failure-rate calculation. This fixes a material gap in the supplied helper, which excluded timeouts.
- The default analysis window is the most recent 60 minutes relative to the newest timestamp in the input. This makes the report deterministic for historical data and avoids depending on the machine clock. `--window-minutes 0` includes all records.
- **Healthy:** failure rate below 10% and p95 request latency below 1,000 ms.
- **Warning:** failure rate at least 10% or p95 latency at least 1,000 ms.
- **Critical:** failure rate at least 25% or p95 latency at least 5,000 ms. Critical takes precedence over warning.
- Failure rate uses all requests as its denominator. p95 latency uses every request with a recorded latency, including timeouts; successful-request average latency is shown separately to retain a useful baseline.
- These are initial operational guardrails, not universal SLOs. They should be tuned with historical baselines, customer impact, integration-specific contracts, and alert fatigue data.
- The overall picture is represented by counts of healthy, warning, and critical integrations. A single fleet-wide average could hide one failing integration, so v1 does not average away per-integration status.

## Architecture and data flow

`integration_logs.json` → validated loader → time-window filter → per-integration metrics → threshold classifier → HTML dashboard (+ optional JSON report).

The implementation uses Python's standard library only. `starter_kit/integration_utils.py` owns loading, validation, parsing, and reusable metrics. `health_dashboard.py` owns CLI configuration, windowing, classification, and HTML/JSON presentation. The browser renders a self-contained HTML file; there is no server, database, external API, credential, or runtime dependency. This is intentionally aligned with the small starter scaffold and the case study's timebox.

## Roadmap by module

| Phase / module | What and why | Existing files reused or changed | New files | Integration |
|---|---|---|---|---|
| 1. Data ingestion and metrics | Validate required fields, parse ISO timestamps, count all non-success outcomes, expose status breakdown and p95 latency. | Extend `starter_kit/integration_utils.py`; preserve `starter_kit/data/integration_logs.json`. | None | Supplies normalized events and metrics to reporting. |
| 2. Health policy | Apply configurable rolling-window and failure/latency thresholds; explain each breached threshold. | Reuse metrics helpers. | `health_dashboard.py` | Converts metrics to HEALTHY/WARNING/CRITICAL. |
| 3. Ops presentation | Generate a responsive, self-contained dashboard and optional machine-readable report. | Reuse seed data and utilities. | `health_dashboard.py` | Reads report model and emits HTML/JSON. |
| 4. Verification and handoff | Cover timeout handling, percentiles, classification, and window filtering; document operation and limitations. | Update starter README only if desired; root documentation is authoritative. | `tests/test_health_dashboard.py`, root `README.md`, this design doc. | Tests exercise utility and reporting layers. |

## Trade-offs

- **Static HTML vs. web application:** Static HTML is easy to run and share, has no service to operate, and fits the provided one-hour dataset. It does not auto-refresh or support concurrent users.
- **Simple thresholds vs. learned anomaly detection:** Fixed thresholds are explainable and easy for an ops team to challenge. They can miss slow drifts and need calibration per integration as more history becomes available.
- **p95 vs. average latency:** p95 surfaces tail degradation; successful-request average is retained as a supporting metric. Small sample sizes make p95 volatile, so counts are always shown.
- **All non-success outcomes vs. only HTTP errors:** Timeouts are customer-visible failures even without an HTTP status code. Unknown statuses are conservatively treated as failures until explicitly classified.
- **No database or LLM in v1:** The supplied logs are a static file and the bonus AI summary is not required. Adding infrastructure or an LLM would increase operational and privacy complexity without improving the core deterministic signal.

## Seed-data result

On the supplied 60-record dataset and default 60-minute window, Greenhouse ATS Sync is critical because timeout outcomes contribute to a 50% failure rate and the timeout latency tail is 30 seconds. ADP Payroll Sync and DocuSign Envelope API are also critical on failure rate. Slack Notifications and Workday Directory Sync remain healthy under the default 10% failure threshold. This is a snapshot of synthetic data, not a live service status.

## Next steps with more time, data, or budget

1. Ingest continuously from the production log pipeline and refresh the view on a defined cadence.
2. Persist time-series aggregates so the team can compare current health to a per-integration baseline and inspect trends.
3. Add minimum-volume guards, separate retryable/non-retryable outcomes, and integration-specific SLOs.
4. Add alert routing, ownership/runbooks, deduplication, and incident acknowledgement.
5. Add authentication and role-based access if hosted; protect log payloads and redact personal/customer data.
6. Validate thresholds with several weeks of production traffic and customer-impact labels before paging on them.
7. Consider an optional LLM-generated incident narrative only after deterministic metrics are established; constrain it to supplied metrics and retain links to evidence.
