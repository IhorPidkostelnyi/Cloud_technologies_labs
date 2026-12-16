import argparse
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import HTTPException
import math
import os
import random
import re
import threading
import time
from urllib.parse import urlsplit

from http_client import HTTP

DATA = {
    "temperature": ("C", 16, 32, "TEMP_INTERVAL_MS", "80"),
    "humidity": ("%", 32, 76, "HUMIDITY_INTERVAL_MS", "85"),
    "light": ("lx", 150, 1400, "LIGHT_INTERVAL_MS", "90"),
}


@dataclass
class Counts:
    sent: int = 0
    errors: int = 0
    retries: int = 0
    failed: int = 0
    skipped: int = 0
    last_error: str = "-"


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def sample(sensor, kind, value, unit):
    return {
        "sensor_id": sensor,
        "sensor_type": kind,
        "value": value,
        "unit": unit,
        "location": {"lat": 50.4501, "lon": 30.5234},
        "measured_at": timestamp(),
    }


def interval(name, default, minimum, maximum):
    value = int(os.getenv(name, default))
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be in {minimum}..{maximum}")
    return value


def send_reading(client, sensor, kind, args):
    unit, low, high, _, _ = DATA[kind]
    reading = sample(sensor, kind, round(random.uniform(low, high), 2), unit)
    for attempt in range(3):
        try:
            status, result = client.json("POST", args.base + "/measurements", args.key, reading)
            if status == 202 and result.get("message_id"):
                return None, attempt, attempt
            error = f"ingest HTTP {status}"
            if status not in {429, 503}:
                return error, attempt, attempt + 1
        except (OSError, HTTPException, ValueError, KeyError, AttributeError) as failure:
            error = type(failure).__name__
        if attempt == 2:
            return error, attempt, attempt + 1
        time.sleep(0.1 * (attempt + 1) + random.uniform(0, 0.05))


def collect(completed, pending, free, count):
    for future in completed:
        free.append(pending.pop(future))
        error, retries, errors = future.result()
        count.retries += retries
        count.errors += errors
        if error is None:
            count.sent += 1
        else:
            count.failed += 1
            count.last_error = error


def send_loop(kind, period, args, count, stop):
    workers = args.in_flight
    clients = args.clients[kind]
    free = clients.copy()
    pending = {}
    sensor = f"{args.prefix}-{kind}"
    next_run = time.monotonic()
    try:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            while not stop.wait(max(0, next_run - time.monotonic())):
                completed = [future for future in pending if future.done()]
                collect(completed, pending, free, count)
                dispatched_at = time.monotonic()
                if free:
                    client = free.pop()
                    future = executor.submit(send_reading, client, sensor, kind, args)
                    pending[future] = client
                else:
                    count.skipped += 1
                next_run = max(next_run + period, dispatched_at + 0.020)
                missed = max(0, math.ceil((time.monotonic() - next_run) / period))
                next_run += missed * period
                count.skipped += missed
            collect(wait(pending).done, pending, free, count)
    finally:
        for client in clients:
            client.close()


def show(counts, label):
    for sensor, count in counts.items():
        print(
            f"{label} {sensor:<11} sent={count.sent:<6} errors={count.errors:<4} "
            f"retries={count.retries:<4} failed={count.failed:<4} skipped={count.skipped:<5} last_error={count.last_error}",
            flush=True,
        )


def main():
    parser = argparse.ArgumentParser(description="Sends one HTTP request for each sensor measurement.")
    parser.add_argument("--duration", type=int, default=300, help="seconds, 1-600 (default: 300)")
    parser.add_argument("--sensor-prefix", dest="prefix", default=os.getenv("SENSOR_PREFIX", "demo"))
    args = parser.parse_args()
    try:
        if not 1 <= args.duration <= 600:
            raise ValueError("--duration must be 1..600 seconds")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}", args.prefix):
            raise ValueError("--sensor-prefix must be 1..48 letters, digits, underscores or hyphens")
        args.base = os.environ["API_BASE_URL"].rstrip("/")
        origin = urlsplit(args.base)
        if origin.scheme not in {"http", "https"} or not origin.netloc or origin.query or origin.fragment:
            raise ValueError("API_BASE_URL must be an HTTP(S) base URL")
        args.key = os.environ["API_KEY"]
        if not args.key:
            raise ValueError("API_KEY must be set")
        args.in_flight = interval("MAX_IN_FLIGHT_PER_SENSOR", "3", 1, 64)
        periods = {kind: interval(spec[3], spec[4], 20, 100) / 1000 for kind, spec in DATA.items()}
    except (KeyError, ValueError, OSError) as error:
        parser.error(str(error))

    args.clients = {kind: [HTTP() for _ in range(args.in_flight)] for kind in periods}
    try:
        for clients in args.clients.values():
            for client in clients:
                status, _ = client.json("POST", args.base + "/measurements", args.key, {})
                if status not in {202, 400}:
                    raise ValueError("Receiver preflight failed")
    except (OSError, HTTPException, ValueError) as error:
        for clients in args.clients.values():
            for client in clients:
                client.close()
        parser.error(type(error).__name__)
    counts = {kind: Counts() for kind in periods}
    stop = threading.Event()
    threads = [
        threading.Thread(target=send_loop, args=(kind, period, args, counts[kind], stop))
        for kind, period in periods.items()
    ]
    print(f"target={origin.scheme}://{origin.hostname} duration={args.duration}s sensor_prefix={args.prefix}")
    print("intervals " + " ".join(f"{kind}={period:.3f}s" for kind, period in periods.items()), flush=True)
    for thread in threads:
        thread.start()
    until = time.monotonic() + args.duration
    try:
        while time.monotonic() < until:
            stop.wait(max(0, min(5, until - time.monotonic())))
            if time.monotonic() < until:
                show(counts, "progress")
    except KeyboardInterrupt:
        print("Stopping sensors.", flush=True)
    finally:
        stop.set()
        for thread in threads:
            thread.join()
    show(counts, "final")
    return int(any(count.failed or count.skipped or not count.sent for count in counts.values()))


if __name__ == "__main__":
    raise SystemExit(main())
