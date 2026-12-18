# Brightline HR — Integration Health Dashboard

A dependency-free Python utility that turns third-party API request logs into an explainable per-integration health dashboard. It is built on the supplied case-study starter kit and uses the provided synthetic dataset.

## Requirements

- Python 3.9+
- No third-party packages required

## Run

From the project root:

```bash
python health_dashboard.py
```

This reads `starter_kit/data/integration_logs.json` and writes `integration-health.html` in the current directory. Open that file in a browser.

Useful options:

```bash
# Include all records instead of the default 60-minute window
python health_dashboard.py --window-minutes 0

# Also write a machine-readable JSON report
python health_dashboard.py --json-output integration-health.json

# Use a different input file and output location
python health_dashboard.py --input path/to/logs.json --output reports/health.html

# Tune the initial health thresholds
python health_dashboard.py --warning-error-pct 8 --critical-error-pct 20 \
  --warning-p95-ms 800 --critical-p95-ms 4000
```

The default rolling window is measured backwards from the newest timestamp in the input data, not from the current system time. This is intentional so the historical seed dataset produces a reproducible report. A window of `0` disables filtering.

## Health rules

| State | Rule |
|---|---|
| Healthy | Failure rate below 10% **and** p95 latency below 1,000 ms |
| Warning | Failure rate at least 10% **or** p95 latency at least 1,000 ms |
| Critical | Failure rate at least 25% **or** p95 latency at least 5,000 ms |

Critical takes precedence over warning. Failure rate counts every non-success status, including timeouts, divided by all requests. p95 latency includes all requests with a recorded latency; successful-request average latency is shown separately. Thresholds are configurable via CLI arguments.

## Test

```bash
python -m unittest discover -s tests -v
```

## Project structure

```text
case-study-4-api-integration-health/
├── README.md
├── SOLUTION_DESIGN.md
├── health_dashboard.py
├── starter_kit/
│   ├── README.md
│   ├── integration_utils.py
│   └── data/integration_logs.json
└── tests/test_health_dashboard.py
```

## Known limitations

- This is a batch snapshot over a JSON file, not a live monitoring service. It does not poll APIs, refresh automatically, or send alerts.
- The seed dataset is synthetic and spans approximately one hour; thresholds are starting assumptions, not validated production SLOs.
- p95 can be noisy at low request volumes. The dashboard shows request counts but does not yet apply a minimum-sample guard.
- The current schema expects `integration`, `timestamp`, and `status`; `latency_ms` is optional. Timestamps are ISO-8601; naive timestamps are interpreted as UTC.
- Unknown non-success statuses count as failures by design. Production systems may need explicit treatment for cancellations, retries, rate limits, and client-side errors.
- There is no authentication because the output is a local static file. Do not publish real customer logs without appropriate access controls and data redaction.

See [SOLUTION_DESIGN.md](SOLUTION_DESIGN.md) for assumptions, architecture, roadmap, trade-offs, seed-data findings, and recommended next steps.
