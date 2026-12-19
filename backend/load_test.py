"""Load test: the power fails in many villages at once, and each one needs a new plan.

Every request cuts the power in its own simulated village (a private copy of the -2 C what-if night, deleted
by DynamoDB after a day), runs the real planner and saves a new plan version. The first requests go out
together, the rest at a steady rate below the API's own limit, which protects the budget on a public URL.
Nothing is retried here, so the numbers are the service's first answers.

Run:  .venv/Scripts/python backend/load_test.py https://....execute-api.ap-south-1.amazonaws.com
"""
import argparse
import json
import math
import secrets
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

NIGHT = "2023-01-15"
CUT = {"type": "power_cut", "start_min": 300, "end_min": 390}
FIELDS = 24
MAX_VILLAGES, MAX_RATE, MAX_BURST = 500, 8, 20   # the API allows 10 a second and bursts of 20
TIMEOUT_S = 25


def send_cut(url, village):
    req = urllib.request.Request(f"{url}/villages/{village}/events?night={NIGHT}", method="POST",
                                 data=json.dumps(CUT).encode(), headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, {}


def percentile(seconds, p):
    """Nearest-rank percentile, in whole milliseconds."""
    if not seconds:
        return None
    return round(sorted(seconds)[max(0, math.ceil(p / 100 * len(seconds)) - 1)] * 1000)


def one(url, send):
    """(kind, seconds, detail): detail is the pump turns of a good plan, or why the request failed."""
    village = f"sim-m2-x{secrets.token_hex(4)}"
    began = time.perf_counter()
    try:
        status, body = send(url, village)
    except (OSError, ValueError) as e:   # no connection, a timeout, or an answer that is not JSON
        return "failed", None, str(getattr(e, "reason", e))
    took = time.perf_counter() - began
    if status == 429:
        return "throttled", None, None
    if status != 200:
        return "failed", None, f"HTTP {status}"
    plan = body.get("plan", {})
    if body.get("duplicate") or plan.get("version") != 2 or len(plan.get("fields", [])) != FIELDS:
        return "wrong", None, None
    turns = json.dumps([[f["field_id"], f["status"], f["start_min"], f["end_min"]] for f in plan["fields"]])
    return "replanned", took, turns


def run(url, villages, rate, burst, send=send_cut):
    began = time.perf_counter()
    with ThreadPoolExecutor(max_workers=MAX_BURST * 2) as pool:
        jobs = []
        for i in range(villages):
            due = began + max(0, i - burst + 1) / rate
            time.sleep(max(0, due - time.perf_counter()))
            jobs.append(pool.submit(one, url, send))
        results = [j.result() for j in jobs]
    times = [took for _, took, _ in results if took is not None]
    out = {"villages": villages, "total_s": round(time.perf_counter() - began, 1)}
    for kind in ("replanned", "throttled", "failed", "wrong"):
        out[kind] = sum(k == kind for k, _, _ in results)
    out["different_plans"] = len({turns for kind, _, turns in results if kind == "replanned"})
    out["why_failed"] = dict(Counter(why for kind, _, why in results if kind == "failed"))
    out.update(p50_ms=percentile(times, 50), p95_ms=percentile(times, 95), max_ms=percentile(times, 100))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Cut the power in many simulated villages and time the new plans.")
    ap.add_argument("url", help="the ApiUrl that deploy.ps1 prints")
    ap.add_argument("--villages", type=int, default=200)
    ap.add_argument("--at-once", type=int, default=MAX_BURST, help="how many start together, 1 to %(default)s")
    args = ap.parse_args(argv)
    if not 1 <= args.villages <= MAX_VILLAGES:
        ap.error(f"--villages must be 1 to {MAX_VILLAGES}")
    if not 1 <= args.at_once <= MAX_BURST:
        ap.error(f"--at-once must be 1 to {MAX_BURST}")
    print(f"Power cut in {args.villages} simulated villages, {args.villages * FIELDS} plots: "
          f"{min(args.at_once, args.villages)} at once, then {MAX_RATE} a second")
    r = run(args.url.rstrip("/"), args.villages, MAX_RATE, args.at_once)
    print(f"  replanned correctly   {r['replanned']} of {r['villages']} in {r['total_s']} s")
    print(f"  turned away (429)     {r['throttled']}")
    print(f"  failed                {r['failed']}")
    for why, n in r["why_failed"].items():
        print(f"      {n} x {why}")
    print(f"  wrong answers         {r['wrong']}")
    print(f"  different plans       {r['different_plans']}  (1 is right: every village had the same night)")
    if r["replanned"]:
        print(f"  time for one new plan p50 {r['p50_ms']} ms, p95 {r['p95_ms']} ms, slowest {r['max_ms']} ms")
    return 0 if r["replanned"] == r["villages"] and r["different_plans"] == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
