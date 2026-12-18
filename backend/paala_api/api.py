"""API Gateway HTTP API (payload 2.0) Lambda for the three calls in plan section 5."""
import json
import logging
import os

from planner import config
from paala_api import service

log = logging.getLogger()
log.setLevel(logging.INFO)
MAX_BODY = config.get("backend", "max_body_bytes")
_STORE = None
_VOICE = None


def _store():
    global _STORE
    if _STORE is None:
        import boto3

        from paala_api.store import DynamoStore

        _STORE = DynamoStore(os.environ["TABLE_NAME"], boto3.client("dynamodb"))
    return _STORE


def _voice():
    global _VOICE
    if _VOICE is None:
        import boto3
        from botocore.config import Config

        from paala_api.voice import Voice

        region = os.environ["AWS_REGION"]
        # the regional endpoint, so a signed audio link works straight away on a new bucket
        s3 = boto3.client("s3", region_name=region, endpoint_url=f"https://s3.{region}.amazonaws.com",
                          config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
        _VOICE = Voice(boto3.client("polly"), s3, os.environ["BUCKET_NAME"])
    return _VOICE


def _reply(status, body):
    return {"statusCode": status, "headers": {"content-type": "application/json"},
            "body": json.dumps(body, ensure_ascii=False)}


def _body(event):
    raw = event.get("body")
    if raw is None:
        raise service.BadRequest('a JSON body is required, like {"type":"power_cut","start_min":300,"end_min":390}')
    if event.get("isBase64Encoded"):
        import base64

        raw = base64.b64decode(raw).decode("utf-8", errors="replace")
    if len(raw.encode("utf-8")) > MAX_BODY:
        raise service.BadRequest(f"body is larger than {MAX_BODY} bytes")
    try:
        return json.loads(raw)
    except ValueError:
        raise service.BadRequest("body is not valid JSON") from None


def dispatch(event, store, voice=None):
    route = event.get("routeKey", "")
    path = event.get("pathParameters") or {}
    query = event.get("queryStringParameters") or {}
    try:
        if route == "GET /villages/{id}/plan":
            return _reply(200, service.get_plan(store, path.get("id"), query.get("night")))
        if route == "GET /villages/{id}/fields/{field_id}":
            return _reply(200, service.get_field(store, path.get("id"), path.get("field_id"), query.get("night"), voice))
        if route == "POST /villages/{id}/events":
            service.check_village(path.get("id"))
            return _reply(200, service.add_event(store, path.get("id"), query.get("night"), _body(event)))
        return _reply(404, {"message": f"no such route: {route}"})
    except (service.BadRequest, service.NotFound) as e:
        return _reply(e.status, {"message": str(e)})
    except Exception:
        log.exception("unhandled error for %s", route)
        return _reply(500, {"message": "internal error, please try again"})


def handler(event, context):
    return dispatch(event, _store(), _voice())
