"""Storage for fields, plans and events. One DynamoDB table, keyed pk + sk.

pk = VILLAGE#<id>
sk = FIELDS                               the village's fields (contract properties)
     NIGHT#<night>#PLAN#<version:06d>      one plan version, never overwritten
     NIGHT#<night>#EVENT#<event key>       one saved event, written once

Dates and zero-padded versions sort as text, so a descending query on "NIGHT#" returns the latest
night's highest plan version first ("PLAN" sorts after "EVENT").

A record is {"plan", "temps", "now_min", "stale", "stale_reason", "stale_since"}. "temps" are the
unrounded hours x fields temperatures, kept so a replan uses the same numbers as the first plan.
"""
import json
import time

from botocore.exceptions import ClientError

from paala_api import villages


class Conflict(Exception):
    """Another writer saved this plan version first."""


def _pk(village):
    return f"VILLAGE#{village}"


def _plan_sk(night, version):
    return f"NIGHT#{night}#PLAN#{version:06d}"


def _event_sk(night, key):
    return f"NIGHT#{night}#EVENT#{key}"


def _record(plan, temps, now_min, stale=False, stale_reason=None, stale_since=None):
    return {"plan": plan, "temps": temps, "now_min": now_min, "stale": stale,
            "stale_reason": stale_reason, "stale_since": stale_since}


class MemoryStore:
    """Same behaviour as DynamoStore, in memory. Used by tests and local runs."""

    def __init__(self):
        self.items = {}

    def get_fields(self, village):
        item = self.items.get((_pk(village), "FIELDS"))
        return json.loads(item["doc"]) if item else None

    def put_fields(self, village, fields):
        self.items[(_pk(village), "FIELDS")] = {"doc": json.dumps(fields)}

    def latest_plan(self, village, night=None):
        prefix = f"NIGHT#{night}#PLAN#" if night else "NIGHT#"
        keys = sorted(sk for pk, sk in self.items if pk == _pk(village) and sk.startswith(prefix))
        if not keys or "#PLAN#" not in keys[-1]:
            return None
        return json.loads(json.dumps(self.items[(_pk(village), keys[-1])]))

    def get_plan(self, village, night, version):
        item = self.items.get((_pk(village), _plan_sk(night, version)))
        return json.loads(json.dumps(item["plan"])) if item else None

    def put_plan(self, village, night, version, record):
        k = (_pk(village), _plan_sk(night, version))
        if k in self.items:
            raise Conflict(k)
        self.items[k] = json.loads(json.dumps(_record(**record)))

    def put_event(self, village, night, key, event):
        k = (_pk(village), _event_sk(night, key))
        if k in self.items:
            return False
        self.items[k] = {"event": dict(event), "applied_version": None}
        return True

    def get_event(self, village, night, key):
        item = self.items.get((_pk(village), _event_sk(night, key)))
        return dict(item["event"], applied_version=item["applied_version"]) if item else None

    def set_event_applied(self, village, night, key, version):
        self.items[(_pk(village), _event_sk(night, key))]["applied_version"] = version

    def mark_stale(self, village, night, version, reason, since):
        item = self.items[(_pk(village), _plan_sk(night, version))]
        item.update(stale=True, stale_reason=reason, stale_since=since)


class DynamoStore:
    """Low-level DynamoDB client calls only, so no Decimal conversion is needed."""

    def __init__(self, table, client, clock=time.time):
        self.table = table
        self.db = client
        self.clock = clock

    def _item(self, village, sk, attributes):
        item = {**self._key(village, sk), **attributes}
        if villages.is_copy(village):   # DynamoDB deletes visitor copies after a day
            item["expires"] = {"N": str(int(self.clock()) + villages.COPY_SECONDS)}
        return item

    def _key(self, village, sk):
        return {"pk": {"S": _pk(village)}, "sk": {"S": sk}}

    def get_fields(self, village):
        item = self.db.get_item(TableName=self.table, Key=self._key(village, "FIELDS"),
                                ConsistentRead=True).get("Item")
        return json.loads(item["doc"]["S"]) if item else None

    def put_fields(self, village, fields):
        self.db.put_item(TableName=self.table, Item=self._item(village, "FIELDS", {"doc": {"S": json.dumps(fields)}}))

    def latest_plan(self, village, night=None):
        prefix = f"NIGHT#{night}#PLAN#" if night else "NIGHT#"
        items = self.db.query(
            TableName=self.table,
            KeyConditionExpression="pk = :pk AND begins_with(sk, :prefix)",
            ExpressionAttributeValues={":pk": {"S": _pk(village)}, ":prefix": {"S": prefix}},
            ScanIndexForward=False, Limit=1, ConsistentRead=True,
        )["Items"]
        if not items or "#PLAN#" not in items[0]["sk"]["S"]:
            return None
        it = items[0]
        doc = json.loads(it["doc"]["S"])
        return _record(doc["plan"], doc["temps"], int(it["now_min"]["N"]),
                       stale=it.get("stale", {}).get("BOOL", False),
                       stale_reason=it.get("stale_reason", {}).get("S"),
                       stale_since=it.get("stale_since", {}).get("S"))

    def get_plan(self, village, night, version):
        item = self.db.get_item(TableName=self.table, Key=self._key(village, _plan_sk(night, version)),
                                ConsistentRead=True).get("Item")
        return json.loads(item["doc"]["S"])["plan"] if item else None

    def put_plan(self, village, night, version, record):
        item = self._item(village, _plan_sk(night, version), {
            "doc": {"S": json.dumps({"plan": record["plan"], "temps": record["temps"]})},
            "now_min": {"N": str(int(record["now_min"]))},
            "stale": {"BOOL": bool(record.get("stale", False))}})
        try:
            self.db.put_item(TableName=self.table, Item=item, ConditionExpression="attribute_not_exists(sk)")
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise Conflict(f"{village} {night} v{version}") from e
            raise

    def put_event(self, village, night, key, event):
        item = self._item(village, _event_sk(night, key), {"doc": {"S": json.dumps(event)}})
        try:
            self.db.put_item(TableName=self.table, Item=item, ConditionExpression="attribute_not_exists(sk)")
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def get_event(self, village, night, key):
        item = self.db.get_item(TableName=self.table, Key=self._key(village, _event_sk(night, key)),
                                ConsistentRead=True).get("Item")
        if not item:
            return None
        applied = item.get("applied_version", {}).get("N")
        return dict(json.loads(item["doc"]["S"]), applied_version=int(applied) if applied else None)

    def _update(self, village, sk, values):
        self.db.update_item(
            TableName=self.table, Key=self._key(village, sk),
            # names go through ExpressionAttributeNames so DynamoDB reserved words can never clash
            UpdateExpression="SET " + ", ".join(f"#{name} = :{name}" for name in values),
            ExpressionAttributeNames={f"#{name}": name for name in values},
            ExpressionAttributeValues={f":{name}": v for name, v in values.items()},
            ConditionExpression="attribute_exists(sk)",
        )

    def set_event_applied(self, village, night, key, version):
        self._update(village, _event_sk(night, key), {"applied_version": {"N": str(version)}})

    def mark_stale(self, village, night, version, reason, since):
        self._update(village, _plan_sk(night, version), {
            "stale": {"BOOL": True}, "stale_reason": {"S": reason}, "stale_since": {"S": since}})
