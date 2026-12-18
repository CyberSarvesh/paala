"""DynamoStore against a small fake of the low-level DynamoDB client calls it uses.

The fake copies DynamoDB's documented behaviour for exactly these calls: conditional put with
attribute_not_exists, query on pk with begins_with on sk, sorted by sk, and update_item SET.
"""
import pytest
from botocore.exceptions import ClientError

from paala_api.store import Conflict, DynamoStore


class FakeDynamo:
    def __init__(self):
        self.items = {}

    def _key(self, item):
        return item["pk"]["S"], item["sk"]["S"]

    def put_item(self, TableName, Item, ConditionExpression=None):
        k = self._key(Item)
        if ConditionExpression is not None:
            assert ConditionExpression == "attribute_not_exists(sk)"
            if k in self.items:
                raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem")
        self.items[k] = dict(Item)

    def get_item(self, TableName, Key, ConsistentRead=False):
        item = self.items.get(self._key(Key))
        return {"Item": item} if item else {}

    def query(self, TableName, KeyConditionExpression, ExpressionAttributeValues,
              ScanIndexForward=True, Limit=None, ConsistentRead=False):
        assert KeyConditionExpression == "pk = :pk AND begins_with(sk, :prefix)"
        pk, prefix = ExpressionAttributeValues[":pk"]["S"], ExpressionAttributeValues[":prefix"]["S"]
        hits = sorted((k for k in self.items if k[0] == pk and k[1].startswith(prefix)),
                      key=lambda k: k[1], reverse=not ScanIndexForward)
        if Limit:
            hits = hits[:Limit]
        return {"Items": [self.items[k] for k in hits]}

    def update_item(self, TableName, Key, UpdateExpression, ExpressionAttributeNames,
                    ExpressionAttributeValues, ConditionExpression):
        assert ConditionExpression == "attribute_exists(sk)"
        k = self._key(Key)
        if k not in self.items:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
        pairs = [p.strip().split(" = ") for p in UpdateExpression.removeprefix("SET ").split(",")]
        for name_ref, value_ref in pairs:
            self.items[k][ExpressionAttributeNames[name_ref]] = ExpressionAttributeValues[value_ref]


def record(version, night="2023-01-15", now_min=0):
    return {"plan": {"version": version, "night": night, "fields": []}, "temps": [[1.0]], "now_min": now_min,
            "stale": False, "stale_reason": None}


@pytest.fixture
def db():
    return DynamoStore("t", FakeDynamo())


def test_fields_round_trip(db):
    assert db.get_fields("demo") is None
    db.put_fields("demo", [{"field_id": "F01", "area_m2": 2000.5}])
    assert db.get_fields("demo") == [{"field_id": "F01", "area_m2": 2000.5}]


def test_latest_plan_is_the_highest_version(db):
    for v in (1, 2, 10):
        db.put_plan("demo", "2023-01-15", v, record(v, now_min=v))
    rec = db.latest_plan("demo", "2023-01-15")
    assert rec["plan"]["version"] == 10
    assert rec["now_min"] == 10


def test_same_version_twice_is_a_conflict(db):
    db.put_plan("demo", "2023-01-15", 1, record(1))
    with pytest.raises(Conflict):
        db.put_plan("demo", "2023-01-15", 1, record(1))


def test_latest_without_night_is_the_latest_night_not_an_event(db):
    db.put_plan("demo", "2023-01-14", 5, record(5, "2023-01-14"))
    db.put_plan("demo", "2023-01-15", 1, record(1, "2023-01-15"))
    db.put_event("demo", "2023-01-15", "power_cut#300#390", {"type": "power_cut"})
    assert db.latest_plan("demo")["plan"]["night"] == "2023-01-15"
    assert db.latest_plan("other") is None


def test_events_are_saved_once(db):
    assert db.put_event("demo", "2023-01-15", "k", {"type": "power_cut", "start_min": 1}) is True
    assert db.put_event("demo", "2023-01-15", "k", {"type": "power_cut", "start_min": 1}) is False
    assert db.get_event("demo", "2023-01-15", "k")["applied_version"] is None
    db.set_event_applied("demo", "2023-01-15", "k", 4)
    assert db.get_event("demo", "2023-01-15", "k")["applied_version"] == 4
    assert db.get_event("demo", "2023-01-15", "missing") is None


def test_mark_stale(db):
    db.put_plan("demo", "2023-01-15", 1, record(1))
    db.mark_stale("demo", "2023-01-15", 1, "ForecastUnavailable: reset", "2026-12-17T16:00:00+05:30")
    rec = db.latest_plan("demo", "2023-01-15")
    assert rec["stale"] is True
    assert rec["stale_reason"] == "ForecastUnavailable: reset"
    assert rec["stale_since"] == "2026-12-17T16:00:00+05:30"


def test_get_plan_reads_one_version_or_none(db):
    db.put_plan("demo", "2023-01-15", 1, record(1))
    db.put_plan("demo", "2023-01-15", 2, record(2))
    assert db.get_plan("demo", "2023-01-15", 1)["version"] == 1
    assert db.get_plan("demo", "2023-01-15", 3) is None


def test_farmer_hears_the_new_turn_after_a_cut_on_dynamo(db):
    from paala_api import service

    service.add_event(db, "sim-m2-x0a1b2c3d", "2023-01-15", {"type": "power_cut", "start_min": 300, "end_min": 390})
    field = service.get_field(db, "sim-m2-x0a1b2c3d", "F16")["field"]
    assert field["start_min"] == 390 and "नई बारी" in field["message_hi"]
