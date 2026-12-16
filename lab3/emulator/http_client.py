from http.client import HTTPConnection, HTTPException, HTTPSConnection
import json
from urllib.parse import urlsplit


class HTTP:
    def __init__(self):
        self.connection = None
        self.origin = None

    def close(self):
        if self.connection is not None:
            self.connection.close()
        self.connection = None

    def request(self, method, url, body=None, headers=None):
        parts = urlsplit(url)
        origin = (parts.scheme, parts.hostname, parts.port)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError("URL must use http or https")
        target = parts.path or "/"
        if parts.query:
            target += "?" + parts.query
        attempts = 2 if method == "GET" else 1
        for attempt in range(attempts):
            if self.connection is None or self.origin != origin:
                self.close()
                transport = HTTPSConnection if parts.scheme == "https" else HTTPConnection
                self.connection = transport(parts.hostname, parts.port, timeout=8)
                self.origin = origin
            try:
                self.connection.request(method, target, body=body, headers=headers or {})
                reply = self.connection.getresponse()
                return reply.status, reply.read()
            except (OSError, HTTPException):
                self.close()
                if attempt + 1 == attempts:
                    raise

    def json(self, method, url, key, data=None):
        body = json.dumps(data).encode("utf-8") if data is not None else None
        status, result = self.request(method, url, body, {"x-api-key": key, "content-type": "application/json"})
        return status, json.loads(result)
