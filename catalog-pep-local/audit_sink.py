"""Minimal local HTTP sink for MinIO audit logs inside the CATALOG-PEP compose network."""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

LOG_PATH = Path("/var/log/minio-audit/events.jsonl")
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            obj = json.loads(body)
            line = json.dumps(obj, separators=(",", ":"))
        except json.JSONDecodeError:
            line = json.dumps({"raw": body})
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        self.send_response(200)
        self.end_headers()

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stderr.write(f"audit-sink: {fmt % args}\n")


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
