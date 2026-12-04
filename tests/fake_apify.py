"""A tiny local HTTP server that answers like the parts of the Apify API the client uses.

Tests script the answers per (method, path); every request is recorded so a test can
check the method, path, query string, headers and JSON body the client really sent.
Nothing here touches the network beyond 127.0.0.1.
"""

from __future__ import annotations

import json
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple

Response = Tuple[int, Dict[str, str], bytes]


def json_response(status: int, payload: Any, headers: Optional[Dict[str, str]] = None) -> Response:
    return status, dict(headers or {}), json.dumps(payload).encode("utf-8")


def apify_error(status: int, error_type: str, message: str) -> Response:
    return json_response(status, {"error": {"type": error_type, "message": message}})


def truncated_response(payload: Any) -> Response:
    """An HTTP 200 whose body stops short of its Content-Length (the connection drops mid-reply)."""
    return "TRUNCATED", {}, json.dumps(payload).encode("utf-8")  # type: ignore[return-value]


class Recorded:
    """One request as the server saw it (header names lower-cased)."""

    def __init__(self, method: str, path: str, query: Dict[str, str], headers: Dict[str, str], body: bytes):
        self.method = method
        self.path = path
        self.query = query
        self.headers = headers
        self.body = body
        self.raw_url = ""

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))


class FakeApify:
    def __init__(self) -> None:
        self.routes: Dict[Tuple[str, str], List[Response]] = {}
        self.requests: List[Recorded] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def _serve(self) -> None:
                parsed = urllib.parse.urlsplit(self.path)
                query = dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True))
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                record = Recorded(self.command, parsed.path, query, {k.lower(): v for k, v in self.headers.items()}, body)
                record.raw_url = self.path
                fake.requests.append(record)
                status, headers, payload = fake._next(self.command, parsed.path, query)
                declared_length = len(payload)
                if status == "TRUNCATED":  # promise more bytes than are sent, then hang up
                    status, declared_length = 200, len(payload) + 100
                    self.close_connection = True
                self.send_response(status)
                headers.setdefault("Content-Type", "application/json")
                for key, value in headers.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(declared_length))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = _serve
            do_POST = _serve

            def log_message(self, *args: Any) -> None:  # keep test output quiet
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)

    @property
    def base(self) -> str:
        return "http://127.0.0.1:%d/v2" % self.server.server_address[1]

    def add(self, method: str, path: str, *responses: Response) -> None:
        """Answer ``method path`` with ``responses`` in order; the last one repeats."""
        self.routes[(method, "/v2" + path)] = list(responses)

    def add_items(self, dataset_id: str, items: List[Dict[str, Any]]) -> None:
        """Serve a dataset's items with offset/limit paging and Apify's pagination headers."""
        self.routes[("GET", "/v2/datasets/%s/items" % dataset_id)] = [("ITEMS", {}, json.dumps(items).encode())]

    def _next(self, method: str, path: str, query: Dict[str, str]) -> Response:
        queue = self.routes.get((method, path))
        if not queue:
            return apify_error(404, "record-not-found", "No route for %s %s" % (method, path))
        status, headers, payload = queue[0] if len(queue) == 1 else queue.pop(0)
        if status == "ITEMS":  # dataset paging
            items = json.loads(payload.decode())
            offset = int(query.get("offset") or 0)
            limit = int(query.get("limit") or len(items) or 1)
            page = items[offset: offset + limit]
            return 200, {
                "X-Apify-Pagination-Offset": str(offset),
                "X-Apify-Pagination-Limit": str(limit),
                "X-Apify-Pagination-Count": str(len(page)),
                "X-Apify-Pagination-Total": str(len(items)),
            }, json.dumps(page).encode()
        return status, dict(headers), payload

    def calls(self, method: str, path: str) -> List[Recorded]:
        return [r for r in self.requests if r.method == method and r.path == "/v2" + path]

    def __enter__(self) -> "FakeApify":
        self.thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.server.shutdown()
        self.server.server_close()


def closed_port() -> int:
    """A local port nothing listens on (bound, then released)."""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def no_proxy_opener() -> urllib.request.OpenerDirector:
    """An opener that never routes 127.0.0.1 through a system or environment proxy."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def run_object(run_id: str = "RUN1", status: str = "SUCCEEDED", **extra: Any) -> Dict[str, Any]:
    run = {
        "id": run_id,
        "actId": "ACT1",
        "status": status,
        "statusMessage": "Done - 2 remote job(s) delivered.",
        "defaultDatasetId": "DS1",
        "defaultKeyValueStoreId": "KV1",
        "consoleUrl": "https://console.apify.com/view/runs/%s" % run_id,
    }
    run.update(extra)
    return run
