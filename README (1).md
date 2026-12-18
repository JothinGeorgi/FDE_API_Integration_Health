# Brightline HR — API Integration Health

A small, dependency-free Python application that turns third-party API request logs into an operational health dashboard. It is built on the supplied case-study starter kit and sample dataset.

## Requirements

- Python 3.10 or newer
- No third-party Python packages required

## Run the dashboard

From the project root:

```bash
python app.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The dashboard fetches its metrics from `/api/health`.

Useful endpoints:

- `/` — browser dashboard
- `/api/health` — complete health report as JSON
- `/healthz` — basic process health check

## CLI report

```bash
python app.py --json
```

Use a different JSON log file:

```bash
python app.py --data path/to/integration_logs.json --json
```

Optionally analyze a trailing window relative to the newest timestamp in the dataset:

```bash
python app.py --window-minutes 30 --json
```

Start on a different interface/port (use a production server and security controls before exposing beyond localhost):

```bash
python app.py --host 127.0.0.1 --port 8080
```

## Health rules

- **Healthy:** failure rate below 5%, timeout rate below 10%, successful-request p95 latency at or below 1,000 ms, no unknown statuses, and at least five requests.
- **Degraded:** failure rate at least 5% but below 20%, or successful-request p95 latency above 1,000 ms, or an unknown status is present.
- **Unhealthy:** failure rate at least 20% or timeout rate at least 10%.
- **Insufficient data:** fewer than five requests.

Failure rate includes `error`, `timeout`, and unrecognized statuses. Successful-request latency excludes failed requests and timeouts. The overall status is the worst integration status. These are proposed v1 defaults, not agreed customer SLAs.

## Test

```bash
python -m unittest discover -s tests -v
```

## Project structure

```text
.
├── README.md
├── SOLUTION_DESIGN.md
├── case-study-brief.md
├── app.py
├── health_monitor.py
├── starter_kit/
│   ├── README.md
│   ├── integration_utils.py
│   └── data/integration_logs.json
├── static/index.html
└── tests/test_health_monitor.py
```

## Known limitations

- The app analyzes a supplied snapshot; it does not continuously ingest logs or probe vendors.
- The sample dataset is synthetic and only covers a short time window.
- There is no database, scheduler, alert delivery, authentication, tenant-level breakdown, or persistent history.
- Thresholds require validation against Brightline HR's production traffic and incident history.
- The Python standard-library HTTP server is suitable for a local demo, not production internet-facing deployment.

See [SOLUTION_DESIGN.md](SOLUTION_DESIGN.md) for assumptions, architecture, trade-offs, and recommended next steps.
