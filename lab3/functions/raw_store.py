import json
import os
from functools import cache

import boto3
from boto3.dynamodb.conditions import Key

from contract import utc_text


@cache
def _table():
    return boto3.resource("dynamodb").Table(os.environ["RAW_TABLE"])


def save(reading, at):
    table = _table()
    try:
        table.put_item(
            Item={
                "sensor_id": reading["sensor_id"],
                "measured_at": utc_text(at),
                "raw_json": json.dumps(reading, ensure_ascii=False, separators=(",", ":")),
            },
            ConditionExpression="attribute_not_exists(sensor_id)",
        )
        return reading
    except table.meta.client.exceptions.ConditionalCheckFailedException:
        existing = table.get_item(
            Key={"sensor_id": reading["sensor_id"], "measured_at": utc_text(at)},
            ConsistentRead=True,
        )
        return json.loads(existing["Item"]["raw_json"])


def history(sensor, start, end, limit):
    condition = Key("sensor_id").eq(sensor)
    if start is not None and end is not None:
        condition &= Key("measured_at").between(utc_text(start), utc_text(end))
    elif start is not None:
        condition &= Key("measured_at").gte(utc_text(start))
    elif end is not None:
        condition &= Key("measured_at").lte(utc_text(end))

    table = _table()
    rows = []
    options = {"KeyConditionExpression": condition, "ScanIndexForward": False, "ConsistentRead": True}
    while len(rows) < limit:
        page = table.query(**options, Limit=limit - len(rows))
        for item in page["Items"]:
            reading = json.loads(item["raw_json"])
            reading["measured_at"] = item["measured_at"]
            rows.append(reading)
        last_key = page.get("LastEvaluatedKey")
        if not last_key:
            break
        options["ExclusiveStartKey"] = last_key
    return rows
