import base64
import binascii
import hmac
import json
import math
import os
import re
from datetime import datetime, timezone

UNITS = {"temperature": {"C", "F"}, "humidity": {"%"}, "light": {"lx"}}
SENSOR_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
ISO_TIME = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})"
)


class InvalidRequest(ValueError):
    pass


def response(status, body):
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8", "cache-control": "no-store"},
        "body": json.dumps(body, ensure_ascii=False, default=str, allow_nan=False),
    }


def authorized(event):
    headers = {key.lower(): value for key, value in (event.get("headers") or {}).items()}
    value = headers.get("x-api-key")
    expected = os.environ["API_KEY"]
    return isinstance(value, str) and hmac.compare_digest(value.encode(), expected.encode())


def _reject_constant(value):
    raise InvalidRequest(f"{value} is not a JSON number")


def parse_body(event):
    body = event.get("body")
    if not isinstance(body, str) or len(body) > 8192:
        raise InvalidRequest("Expected a JSON object up to 8 KiB")
    try:
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body, validate=True).decode("utf-8")
        if len(body.encode("utf-8")) > 8192:
            raise InvalidRequest("Expected a JSON object up to 8 KiB")
        content = json.loads(body, parse_constant=_reject_constant)
    except InvalidRequest:
        raise
    except (ValueError, UnicodeError, binascii.Error, RecursionError) as error:
        raise InvalidRequest("Invalid JSON body") from error
    if not isinstance(content, dict):
        raise InvalidRequest("Body must be a JSON object")
    return content


def sensor_id(value):
    if not isinstance(value, str) or not SENSOR_ID.fullmatch(value):
        raise InvalidRequest("sensor_id must have 1-64 letters, digits, underscores or hyphens")
    return value


def timestamp(value, field, require_utc=False):
    if not isinstance(value, str) or not ISO_TIME.fullmatch(value):
        raise InvalidRequest(f"{field} must be ISO 8601 with a timezone and up to 6 fractional digits")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        normalized = parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError) as error:
        raise InvalidRequest(f"{field} is not a valid timestamp") from error
    if require_utc and parsed.utcoffset().total_seconds() != 0:
        raise InvalidRequest(f"{field} must be in UTC")
    return normalized


def utc_text(value):
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _number(value, field):
    if type(value) not in (int, float) or abs(value) > 1e12 or not math.isfinite(value):
        raise InvalidRequest(f"{field} must be a finite JSON number with magnitude at most 1e12")
    return value


def measurement(data):
    sensor = sensor_id(data.get("sensor_id"))
    kind = data.get("sensor_type")
    if not isinstance(kind, str) or kind not in UNITS:
        raise InvalidRequest("sensor_type must be temperature, humidity or light")
    unit = data.get("unit")
    if not isinstance(unit, str) or unit not in UNITS[kind]:
        raise InvalidRequest(f"unit for {kind}: {', '.join(sorted(UNITS[kind]))}")
    value = _number(data.get("value"), "value")
    location = data.get("location")
    if not isinstance(location, dict):
        raise InvalidRequest("location must contain lat and lon")
    lat = _number(location.get("lat"), "location.lat")
    lon = _number(location.get("lon"), "location.lon")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise InvalidRequest("location.lat must be -90..90; location.lon must be -180..180")
    timestamp(data.get("measured_at"), "measured_at", require_utc=True)

    expected = {"sensor_id", "sensor_type", "value", "unit", "location", "measured_at"}
    if set(data) != expected or set(location) != {"lat", "lon"}:
        raise InvalidRequest("Unexpected or missing measurement fields")
    return data
