# -*- coding: utf-8 -*-
"""Pure-stdlib loopback HTTP server with token, Host, Origin, and path-traversal protection."""

import errno
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import secrets
import sys
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

from guard_lib import BASE_DIR
from guard_lib.ui_server.api import handle_get, handle_post

_MAX_POST_BYTES = 64 * 1024
_DEFAULT_PORT = 17890
_PORT_RETRY_SPAN = 10

_CONTENT_TYPES: Dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}

_CSP_HEADER = (
    "default-src 'self'; "
    "style-src 'self'; "
    "script-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'"
)


class GuardUIHTTPServer(ThreadingHTTPServer):
    """Loopback ThreadingHTTPServer carrying auth token and UI static root."""

    allow_reuse_address = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        RequestHandlerClass: Any,
        guard_token: str,
        ui_dir: str,
        initial_repo: Optional[str] = None,
    ) -> None:
        self.guard_token = guard_token
        self.ui_dir = os.path.realpath(ui_dir)
        self.initial_repo = initial_repo
        super().__init__(server_address, RequestHandlerClass)
        self.bound_port = int(self.server_address[1])


class GuardUIHandler(BaseHTTPRequestHandler):
    """HTTP handler enforcing loopback Host, Origin, X-Guard-Token, and safe static serving."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        if os.environ.get("JAVA_GUARD_UI_DEBUG") == "1":
            sys.stderr.write(f"[guard-ui] {self.address_string()} - {format % args}\n")

    def _allowed_hosts(self) -> Tuple[str, str]:
        port = self.server.bound_port
        return (f"127.0.0.1:{port}", f"localhost:{port}")

    def _validate_host(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        return host in self._allowed_hosts()

    def _validate_origin(self) -> bool:
        origin = (self.headers.get("Origin") or "").strip().lower()
        if not origin:
            return True
        port = self.server.bound_port
        return origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def _validate_token(self) -> bool:
        provided = (self.headers.get("X-Guard-Token") or "").strip()
        expected = getattr(self.server, "guard_token", "")
        if not provided or not expected:
            return False
        return hmac.compare_digest(provided, expected)

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(raw)

    def _send_static_file(self, url_path: str) -> None:
        rel = unquote(url_path).lstrip("/")
        if not rel:
            rel = "index.html"

        ui_dir = self.server.ui_dir
        target = os.path.realpath(os.path.join(ui_dir, rel))
        if target != ui_dir and not target.startswith(ui_dir + os.sep):
            self._send_json(403, {"error": "Forbidden path"})
            return

        if os.path.isdir(target):
            target = os.path.realpath(os.path.join(target, "index.html"))
            if not target.startswith(ui_dir + os.sep):
                self._send_json(403, {"error": "Forbidden path"})
                return

        if not os.path.isfile(target):
            self._send_json(404, {"error": "Static asset not found"})
            return

        ext = os.path.splitext(target)[1].lower()
        ctype = _CONTENT_TYPES.get(ext, "application/octet-stream")
        try:
            with open(target, "rb") as fp:
                data = fp.read()
        except Exception:
            self._send_json(500, {"error": "Failed to read asset"})
            return

        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", _CSP_HEADER)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if not self._validate_host():
            self._send_json(403, {"error": "Forbidden Host header"})
            return

        parsed = urlparse(self.path)
        path = parsed.path or "/"

        if path.startswith("/api/"):
            if path != "/api/health" and not self._validate_token():
                self._send_json(401, {"error": "Unauthorized: invalid or missing X-Guard-Token"})
                return
            query = parse_qs(parsed.query, keep_blank_values=False)
            status, payload = handle_get(path, query, initial_repo=self.server.initial_repo)
            self._send_json(status, payload)
            return

        self._send_static_file(path)

    def do_POST(self) -> None:
        if not self._validate_host():
            self._send_json(403, {"error": "Forbidden Host header"})
            return
        if not self._validate_origin():
            self._send_json(403, {"error": "Forbidden Origin header"})
            return

        parsed = urlparse(self.path)
        path = parsed.path or "/"
        if not path.startswith("/api/"):
            self._send_json(404, {"error": "Not found"})
            return
        if not self._validate_token():
            self._send_json(401, {"error": "Unauthorized: invalid or missing X-Guard-Token"})
            return

        try:
            content_len = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length"})
            return

        if content_len < 0 or content_len > _MAX_POST_BYTES:
            self._send_json(413, {"error": f"Request body exceeds {_MAX_POST_BYTES} bytes limit"})
            return

        raw_body = self.rfile.read(content_len) if content_len > 0 else b"{}"
        try:
            body_obj = json.loads(raw_body.decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": "Invalid JSON body"})
            return
        if not isinstance(body_obj, dict):
            self._send_json(400, {"error": "JSON body must be an object"})
            return

        status, payload = handle_post(path, body_obj)
        self._send_json(status, payload)


def create_server(
    port: int = _DEFAULT_PORT,
    token: Optional[str] = None,
    allow_port_retry: bool = False,
    initial_repo: Optional[str] = None,
    ui_dir: Optional[str] = None,
) -> Tuple[GuardUIHTTPServer, str, int]:
    """Create and bind a loopback-only GuardUIHTTPServer."""
    resolved_token = token or secrets.token_urlsafe(24)
    resolved_ui_dir = ui_dir or os.path.join(BASE_DIR, "ui")
    attempts = _PORT_RETRY_SPAN if (allow_port_retry and port > 0) else 1

    last_err: Optional[OSError] = None
    for offset in range(attempts):
        cand_port = port + offset if port > 0 else 0
        try:
            srv = GuardUIHTTPServer(
                ("127.0.0.1", cand_port),
                GuardUIHandler,
                guard_token=resolved_token,
                ui_dir=resolved_ui_dir,
                initial_repo=initial_repo,
            )
            return srv, resolved_token, srv.bound_port
        except OSError as exc:
            last_err = exc
            if exc.errno != errno.EADDRINUSE or offset == attempts - 1:
                raise
    assert last_err is not None
    raise last_err
