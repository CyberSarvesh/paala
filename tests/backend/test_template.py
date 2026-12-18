"""Static checks on backend/template.yaml, the Lambda bundle and the saved demo plan."""
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

from planner import config

BACKEND = Path(__file__).resolve().parents[2] / "backend"


class CfnLoader(yaml.SafeLoader):
    pass


def _tag(loader, suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return {suffix: loader.construct_scalar(node)}
    if isinstance(node, yaml.SequenceNode):
        return {suffix: loader.construct_sequence(node, deep=True)}
    return {suffix: loader.construct_mapping(node, deep=True)}


CfnLoader.add_multi_constructor("!", _tag)


@pytest.fixture(scope="module")
def tpl():
    return yaml.load((BACKEND / "template.yaml").read_text(encoding="utf-8"), Loader=CfnLoader)


def of_type(tpl, kind):
    return {k: v for k, v in tpl["Resources"].items() if v["Type"] == kind}


def test_runtime_is_python_3_13_everywhere(tpl):
    assert tpl["Globals"]["Function"]["Runtime"] == "python3.13"
    for name, fn in of_type(tpl, "AWS::Serverless::Function").items():
        assert fn["Properties"].get("Runtime", "python3.13") == "python3.13", name


def test_no_reserved_concurrency(tpl):
    assert "ReservedConcurrentExecutions" not in (BACKEND / "template.yaml").read_text(encoding="utf-8")


def test_region_is_ap_south_1():
    cfg = tomllib.loads((BACKEND / "samconfig.toml").read_text(encoding="utf-8"))
    assert cfg["default"]["deploy"]["parameters"]["region"] == "ap-south-1"
    assert cfg["default"]["deploy"]["parameters"]["confirm_changeset"] is True


def test_api_routes_match_section_5(tpl):
    routes = set()
    for fn in of_type(tpl, "AWS::Serverless::Function").values():
        for ev in fn["Properties"].get("Events", {}).values():
            if ev["Type"] == "HttpApi":
                routes.add((ev["Properties"]["Method"].upper(), ev["Properties"]["Path"]))
    assert routes == {("GET", "/villages/{id}/plan"), ("POST", "/villages/{id}/events"),
                      ("GET", "/villages/{id}/fields/{field_id}")}


def test_api_throttle_matches_assumptions(tpl):
    api, = of_type(tpl, "AWS::Serverless::HttpApi").values()
    s = api["Properties"]["DefaultRouteSettings"]
    assert s["ThrottlingRateLimit"] == config.get("backend", "api_rate_per_s")
    assert s["ThrottlingBurstLimit"] == config.get("backend", "api_burst")


def test_dynamodb_is_on_demand(tpl):
    table, = of_type(tpl, "AWS::DynamoDB::Table").values()
    assert table["Properties"]["BillingMode"] == "PAY_PER_REQUEST"


def test_bucket_is_private(tpl):
    bucket, = of_type(tpl, "AWS::S3::Bucket").values()
    block = bucket["Properties"]["PublicAccessBlockConfiguration"]
    assert all(block[k] is True for k in ("BlockPublicAcls", "BlockPublicPolicy", "IgnorePublicAcls",
                                          "RestrictPublicBuckets"))


def test_schedule_runs_15_00_then_hourly_to_23_00_ist(tpl):
    sm, = of_type(tpl, "AWS::Serverless::StateMachine").values()
    ev, = sm["Properties"]["Events"].values()
    assert ev["Type"] == "ScheduleV2"
    assert ev["Properties"]["ScheduleExpression"] == config.get("backend", "schedule_cron")
    assert ev["Properties"]["ScheduleExpressionTimezone"] == config.get("backend", "schedule_timezone")
    assert json.loads(ev["Properties"]["Input"]) == {"village_id": config.get("backend", "live_village_id"),
                                                      "mode": "live"}


def test_state_machine_retries_the_forecast_then_marks_stale(tpl):
    sm, = of_type(tpl, "AWS::Serverless::StateMachine").values()
    d = sm["Properties"]["Definition"]
    assert d["StartAt"] == "FetchForecast"
    states = d["States"]
    assert [states["FetchForecast"]["Next"], states["FrostModel"]["Next"]] == ["FrostModel", "PlanAndPublish"]
    retry, = states["FetchForecast"]["Retry"]
    assert "ForecastUnavailable" in retry["ErrorEquals"]
    assert retry["MaxAttempts"] == config.get("backend", "forecast_retries")
    assert retry["IntervalSeconds"] == config.get("backend", "forecast_retry_wait_s")
    for name in ("FetchForecast", "FrostModel", "PlanAndPublish"):
        catch, = states[name]["Catch"]
        assert catch["Next"] == "MarkStale"
        assert catch["ResultPath"] == "$.error"
    assert states["MarkStale"]["Next"] == "Failed"
    assert states["Failed"]["Type"] == "Fail"


def test_saved_demo_plan_is_what_the_planner_makes_today():
    sys.path.insert(0, str(BACKEND))
    import make_seed

    saved = json.loads((BACKEND / "paala_api" / "seed" / "demo.json").read_text(encoding="utf-8"))
    assert saved == json.loads(json.dumps(make_seed.seed()))


def test_bundle_contains_planner_config_and_frost_and_imports(tmp_path):
    sys.path.insert(0, str(BACKEND))
    import build

    out = tmp_path / "bundle"
    build.stage(out)
    for rel in ("paala_api/api.py", "paala_api/pipeline.py", "paala_api/seed/demo.json",
                "paala_api/village_data/kotputli.geojson", "planner/plan.py", "planner/config.py",
                "science/__init__.py", "science/frost.py", "config/assumptions.yaml", "requirements.txt"):
        assert (out / rel).is_file(), rel
    assert not (out / "science" / "forecast.py").exists()
    code = ("import paala_api.api, paala_api.pipeline, planner.config as c, paala_api.villages as v;"
            "print(c._PATH); print(len(v.fields('kotputli')))")
    res = subprocess.run([sys.executable, "-c", code], cwd=out, capture_output=True, text=True,
                         env={"PYTHONPATH": str(out), "SYSTEMROOT": "C:\\Windows", "PATH": ""})
    assert res.returncode == 0, res.stderr
    path, n = res.stdout.split()
    assert Path(path).resolve() == (out / "config" / "assumptions.yaml").resolve()
    assert n == "24"


def test_visitor_copies_are_deleted_by_dynamodb(tpl):
    spec = tpl["Resources"]["Table"]["Properties"]["TimeToLiveSpecification"]
    assert spec == {"AttributeName": "expires", "Enabled": True}


def test_replan_lambda_has_room_to_answer_quickly(tpl):
    assert tpl["Resources"]["ApiFunction"]["Properties"]["MemorySize"] == config.get("backend", "api_memory_mb")


def test_api_lambda_can_make_and_serve_voice_clips(tpl):
    props = tpl["Resources"]["ApiFunction"]["Properties"]
    assert "BUCKET_NAME" in props["Environment"]["Variables"]
    text = str(props["Policies"])
    assert "polly:SynthesizeSpeech" in text and "S3CrudPolicy" in text
