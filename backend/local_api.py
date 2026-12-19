"""The API Lambda on this computer, for rehearsing the power cut without AWS. Data lives in memory.

Run:  .venv/Scripts/python backend/local_api.py      then, for the map:  VITE_API_URL=http://127.0.0.1:8787
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

from paala_api import api  # noqa: E402
from paala_api.store import MemoryStore  # noqa: E402

STORE = MemoryStore()


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body):
        data = body.encode("utf-8")
        self.send_response(status)
        for name, value in (("access-control-allow-origin", "*"), ("access-control-allow-headers", "content-type"),
                            ("content-type", "application/json"), ("content-length", str(len(data)))):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self._send(204, "")

    def _handle(self):
        url = urlsplit(self.path)
        parts = url.path.strip("/").split("/")
        route, params = url.path, {}
        if len(parts) == 3 and parts[0] == "villages" and parts[2] in ("plan", "events"):
            route, params = f"/villages/{{id}}/{parts[2]}", {"id": parts[1]}
        elif len(parts) == 4 and parts[0] == "villages" and parts[2] == "fields":
            route, params = "/villages/{id}/fields/{field_id}", {"id": parts[1], "field_id": parts[3]}
        length = int(self.headers.get("content-length") or 0)
        event = {"routeKey": f"{self.command} {route}", "pathParameters": params,
                 "queryStringParameters": dict(parse_qsl(url.query)) or None,
                 "body": self.rfile.read(length).decode("utf-8") if length else None}
        reply = api.dispatch(event, STORE)
        self._send(reply["statusCode"], reply["body"])

    do_GET = do_POST = _handle


if __name__ == "__main__":
    print("local API on http://127.0.0.1:8787 (Ctrl+C to stop)")
    ThreadingHTTPServer.request_queue_size = 128   # the default of 5 refuses callers during load_test.py
    ThreadingHTTPServer(("127.0.0.1", 8787), Handler).serve_forever()
