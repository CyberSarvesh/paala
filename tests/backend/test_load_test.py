"""The load test must count honestly: wrong plans and throttled requests are never reported as successes."""
import json

import pytest

import load_test
from paala_api import api
from planner import config


def answer(store):
    """A sender that runs the real API code in memory."""
    def send(url, village):
        event = {"routeKey": "POST /villages/{id}/events", "pathParameters": {"id": village},
                 "queryStringParameters": {"night": load_test.NIGHT}, "body": json.dumps(load_test.CUT)}
        reply = api.dispatch(event, store)
        return reply["statusCode"], json.loads(reply["body"])
    return send


def test_replans_every_village_once_with_the_real_planner(store):
    out = load_test.run("http://x", villages=6, rate=1000, burst=3, send=answer(store))
    assert out["replanned"] == 6
    assert out["throttled"] == out["wrong"] == out["failed"] == 0
    assert out["different_plans"] == 1                      # the same night and cut must give the same plan
    assert len({pk for pk, _ in store.items}) == 6          # six separate villages, not one hit six times


def test_throttled_broken_and_wrong_answers_are_counted_apart():
    def broken():
        raise OSError("connection reset")

    answers = iter([lambda: (429, {}), lambda: (503, {}), broken, lambda: (200, {"duplicate": True, "plan": {}})])
    out = load_test.run("http://x", villages=4, rate=1000, burst=1, send=lambda url, village: next(answers)())
    assert (out["replanned"], out["throttled"], out["failed"], out["wrong"]) == (0, 1, 2, 1)
    assert out["why_failed"] == {"HTTP 503": 1, "connection reset": 1}
    assert out["p50_ms"] is None                            # no time is quoted without a good answer


def test_percentiles():
    times = [k / 1000 for k in range(1, 101)]
    assert [load_test.percentile(times, p) for p in (50, 95, 100)] == [50, 95, 100]


def test_stays_inside_the_api_limits_that_protect_the_budget():
    assert load_test.MAX_RATE < config.get("backend", "api_rate_per_s")
    assert load_test.MAX_BURST <= config.get("backend", "api_burst")
    with pytest.raises(SystemExit):
        load_test.main(["http://127.0.0.1:1", "--villages", "100000"])
