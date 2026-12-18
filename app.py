"""Dependency-free HTTP dashboard and JSON API for integration health."""
from __future__ import annotations

import argparse
import json
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from health_monitor import build_health_report
from starter_kit.integration_utils import load_logs

ROOT = Path(__file__).resolve().parent
DEFAULT_DATA = ROOT / "starter_kit" / "data" / "integration_logs.json"
LOG = logging.getLogger("integration-health")


def create_report(data_path: Path, window_minutes: int | None = None) -> dict:
    return build_health_report(load_logs(data_path), window_minutes=window_minutes)


class Handler(BaseHTTPRequestHandler):
    server_version = "IntegrationHealth/1.0"

    def _send(self, status: int, content: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/health":
                report = create_report(self.server.data_path, self.server.window_minutes)
                payload = json.dumps(report, indent=2).encode("utf-8")
                self._send(200, payload, "application/json; charset=utf-8")
            elif parsed.path in ("/", "/index.html"):
                content = (ROOT / "static" / "index.html").read_bytes()
                self._send(200, content, "text/html; charset=utf-8")
            elif parsed.path == "/healthz":
                self._send(200, b'{"status":"ok"}', "application/json; charset=utf-8")
            else:
                self._send(404, b'{"error":"Not found"}', "application/json; charset=utf-8")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            LOG.exception("Request failed while building health report")
            message = json.dumps({"error": "Unable to build health report", "detail": str(exc)}).encode()
            self._send(500, message, "application/json; charset=utf-8")

    def log_message(self, fmt: str, *args) -> None:
        LOG.info("%s - %s", self.address_string(), fmt % args)


def main() -> None:
    parser = argparse.ArgumentParser(description="API integration health dashboard")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="Path to request-log JSON")
    parser.add_argument("--host", default=os.getenv("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8000")))
    parser.add_argument("--window-minutes", type=int, default=None, help="Optional trailing window relative to newest log timestamp")
    parser.add_argument("--json", action="store_true", help="Print a report to stdout and exit")
    args = parser.parse_args()
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")
    if not args.data.is_file():
        parser.error(f"Data file does not exist: {args.data}")
    if args.window_minutes is not None and args.window_minutes <= 0:
        parser.error("--window-minutes must be positive")
    if args.json:
        print(json.dumps(create_report(args.data, args.window_minutes), indent=2))
        return
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.data_path = args.data
    server.window_minutes = args.window_minutes
    LOG.info("Dashboard listening on http://%s:%s", args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOG.info("Shutting down")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
