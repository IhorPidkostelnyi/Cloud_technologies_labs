import logging
import re

from botocore.exceptions import BotoCoreError, ClientError
import psycopg

from contract import InvalidRequest, authorized, response, sensor_id, timestamp, utc_text
import database
import raw_store

logger = logging.getLogger()


def handler(event, context):
    if not authorized(event):
        return response(403, {"error": "Invalid or missing x-api-key"})
    try:
        sensor = sensor_id((event.get("pathParameters") or {}).get("sensor_id"))
        params = event.get("queryStringParameters") or {}
        if set(params) - {"from", "to", "limit", "source"}:
            raise InvalidRequest("Supported parameters: from, to, limit, source")
        start = timestamp(params["from"], "from") if "from" in params else None
        end = timestamp(params["to"], "to") if "to" in params else None
        if start is not None and end is not None and start > end:
            raise InvalidRequest("from must be earlier than or equal to to")
        limit = params.get("limit", "20")
        if not re.fullmatch(r"[0-9]{1,3}", limit) or not 1 <= int(limit) <= 100:
            raise InvalidRequest("limit must be an integer between 1 and 100")
        source = params.get("source", "postgres")
        if source not in {"postgres", "dynamodb"}:
            raise InvalidRequest("source must be postgres or dynamodb")
    except InvalidRequest as error:
        return response(400, {"error": str(error)})
    try:
        if source == "postgres":
            rows = database.history(sensor, start, end, int(limit))
            for row in rows:
                row["measured_at"] = utc_text(row["measured_at"])
        else:
            rows = raw_store.history(sensor, start, end, int(limit))

        return response(200, rows)
    except (psycopg.Error, BotoCoreError, ClientError) as error:
        logger.error("History source=%s error_type=%s", source, type(error).__name__)
        return response(503, {"error": "History temporarily unavailable"})
