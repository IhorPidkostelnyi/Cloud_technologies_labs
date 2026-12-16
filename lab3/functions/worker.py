import logging

from botocore.exceptions import BotoCoreError, ClientError
import psycopg

from contract import InvalidRequest, measurement, parse_body, timestamp, utc_text
import database
import raw_store

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def process(reading):
    kind = reading["sensor_type"]
    value, unit = reading["value"], reading["unit"]
    anomaly = False
    if kind == "temperature":
        if unit == "F":
            value, unit = round((value - 32) * 5 / 9, 6), "C"
        anomaly = value < -50 or value > 60
    elif kind == "humidity":
        if not 0 <= value <= 100:
            raise InvalidRequest("Humidity must be within 0..100%")
    elif kind == "light":
        if value < 0:
            raise InvalidRequest("Light level cannot be negative")
        anomaly = value > 100_000
    return {"value": value, "unit": unit, "anomaly": anomaly}


def handler(event, context):
    failures = []
    conn = None
    try:
        for record in event["Records"]:
            message_id = record["messageId"]
            attempt = record.get("attributes", {}).get("ApproximateReceiveCount", "?")
            try:
                reading = measurement(parse_body(record))
                at = timestamp(reading["measured_at"], "measured_at", require_utc=True)
                reading = raw_store.save(reading, at)
                processed = process(reading)
                if conn is None:
                    conn = database.connect()
                _, inserted = database.save(conn, reading, at, processed)
                status = "inserted" if inserted else "duplicate"
                logger.info(
                    "%s sensor=%s type=%s measured_at=%s message_id=%s attempt=%s",
                    status, reading["sensor_id"], reading["sensor_type"], utc_text(at), message_id, attempt,
                )
            except InvalidRequest as error:
                failures.append({"itemIdentifier": message_id})
                logger.warning("rejected message_id=%s attempt=%s reason=%s", message_id, attempt, error)
            except (psycopg.Error, BotoCoreError, ClientError) as error:
                failures.append({"itemIdentifier": message_id})
                logger.error("retry message_id=%s attempt=%s error_type=%s", message_id, attempt, type(error).__name__)
                if isinstance(error, psycopg.Error) and conn is not None:
                    conn.close()
                    conn = None
    finally:
        if conn is not None:
            conn.close()
    return {"batchItemFailures": failures}
