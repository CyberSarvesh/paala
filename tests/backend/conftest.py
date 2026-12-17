import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "backend"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from paala_api.store import MemoryStore  # noqa: E402


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def call(store):
    """Send one HTTP API (payload v2) request to the API Lambda, return (status, body)."""
    from paala_api import api

    def _call(method, path, query=None, body=None, raw_body=None):
        route, params = _route(path)
        event = {
            "version": "2.0",
            "routeKey": f"{method} {route}",
            "rawPath": path,
            "pathParameters": params,
            "queryStringParameters": query,
            "body": raw_body if raw_body is not None else (None if body is None else json.dumps(body)),
            "isBase64Encoded": False,
        }
        resp = api.dispatch(event, store)
        return resp["statusCode"], json.loads(resp["body"])

    return _call


def _route(path):
    parts = path.strip("/").split("/")
    if len(parts) == 3 and parts[0] == "villages" and parts[2] in ("plan", "events"):
        return f"/villages/{{id}}/{parts[2]}", {"id": parts[1]}
    if len(parts) == 4 and parts[0] == "villages" and parts[2] == "fields":
        return "/villages/{id}/fields/{field_id}", {"id": parts[1], "field_id": parts[3]}
    return path, {}
