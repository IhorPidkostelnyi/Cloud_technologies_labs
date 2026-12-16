import os
from pathlib import Path
from functools import cache

import boto3
import certifi
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from contract import sensor_id, utc_text


@cache
def rds_client():
    return boto3.client("rds", region_name=os.environ["AWS_REGION"])


def connect():
    if "LOCAL_DATABASE_URL" in os.environ:
        return psycopg.connect(os.environ["LOCAL_DATABASE_URL"], row_factory=dict_row)
    host = os.environ["DB_HOST"]
    user = os.environ["DB_USER"]
    token = rds_client().generate_db_auth_token(
        DBHostname=host, Port=5432, DBUsername=user, Region=os.environ["AWS_REGION"]
    )
    return psycopg.connect(
        host=host,
        port=5432,
        user=user,
        dbname=os.environ["DB_NAME"],
        password=token,
        sslmode="verify-full",
        sslrootcert=certifi.where(),
        connect_timeout=4,
        prepare_threshold=None,
        row_factory=dict_row,
    )


def migrate(event, context):
    if event.get("mode") == "inspect":
        sensor = sensor_id(event.get("sensor_id"))
        rows = history(sensor, None, None, 10)
        for row in rows:
            row["measured_at"] = utc_text(row["measured_at"])
        return {"database": "PostgreSQL", "rows": rows}
    query = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with connect() as conn:
        conn.execute(query)
    return {"schema": "ready"}


def save(conn, reading, at, processed):
    key = (reading["sensor_id"], at)
    with conn.transaction():
        inserted = conn.execute(
            """
            INSERT INTO measurements (sensor_id, measured_at, sensor_type, value, unit,
                                      latitude, longitude, anomaly, raw)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (sensor_id, measured_at) DO NOTHING RETURNING raw
            """,
            (*key, reading["sensor_type"], processed["value"], processed["unit"],
             reading["location"]["lat"], reading["location"]["lon"], processed["anomaly"],
             Jsonb(reading)),
        ).fetchone()
        if inserted is not None:
            return inserted["raw"], True
        existing = conn.execute(
            "SELECT raw FROM measurements WHERE sensor_id = %s AND measured_at = %s", key
        ).fetchone()
        return existing["raw"], False


def history(sensor, start, end, limit):
    predicates = ["sensor_id = %s"]
    params = [sensor]
    if start is not None:
        predicates.append("measured_at >= %s")
        params.append(start)
    if end is not None:
        predicates.append("measured_at <= %s")
        params.append(end)
    params.append(limit)
    where = " AND ".join(predicates)
    with connect() as conn:
        return conn.execute(
            f"""
            SELECT sensor_id, sensor_type, measured_at, value, unit, anomaly,
                   jsonb_build_object('lat', latitude, 'lon', longitude) AS location
            FROM measurements WHERE {where} ORDER BY measured_at DESC LIMIT %s
            """,
            params,
        ).fetchall()
