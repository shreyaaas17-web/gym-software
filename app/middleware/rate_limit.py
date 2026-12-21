"""In-process request throttling: fixed one-minute windows, per client IP.

Counters live in this worker's memory, so limits apply per process. That is enough to
blunt credential stuffing and scraping on a single instance; move the counters to a
shared store (for example Redis) before running several workers.
"""
import json
import math
import time
from typing import Callable, Optional

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import settings

WINDOW_SECONDS = 60
MAX_TRACKED_KEYS = 50_000
AUTH_PREFIX = "/api/v1/auth/"
EXEMPT_PREFIXES = ("/site", "/api/v1/health")

_MESSAGE = "Too many requests. Please wait a moment and try again."
_BODY = json.dumps({"code": "RATE_LIMITED", "message": _MESSAGE, "details": None, "detail": _MESSAGE}).encode()


class RateLimitMiddleware:
    """Stricter bucket for POSTs under /api/v1/auth/, a general bucket for everything else.

    Static files, health checks, CORS preflights, WebSockets and provider webhooks are exempt.
    """

    def __init__(
        self,
        app: ASGIApp,
        default_limit: Optional[int] = None,
        auth_limit: Optional[int] = None,
        enabled: Optional[bool] = None,
        trust_proxy_headers: Optional[bool] = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.app = app
        self.default_limit = settings.RATE_LIMIT_DEFAULT_PER_MINUTE if default_limit is None else default_limit
        self.auth_limit = settings.RATE_LIMIT_AUTH_PER_MINUTE if auth_limit is None else auth_limit
        self.enabled = settings.RATE_LIMIT_ENABLED if enabled is None else enabled
        self.trust_proxy_headers = (
            settings.TRUST_PROXY_HEADERS if trust_proxy_headers is None else trust_proxy_headers
        )
        self.clock = clock
        self._windows: dict[tuple[str, str], tuple[int, int]] = {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.enabled or self._is_exempt(scope):
            await self.app(scope, receive, send)
            return

        bucket, limit = self._bucket(scope)
        retry_after = self._hit((bucket, self._client_ip(scope)), limit)
        if retry_after is None:
            await self.app(scope, receive, send)
            return

        await send(
            {
                "type": "http.response.start",
                "status": 429,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(_BODY)).encode()),
                    (b"retry-after", str(retry_after).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": _BODY})

    @staticmethod
    def _is_exempt(scope: Scope) -> bool:
        path = scope["path"]
        return scope["method"] == "OPTIONS" or path.startswith(EXEMPT_PREFIXES) or "/webhook" in path

    def _bucket(self, scope: Scope) -> tuple[str, int]:
        if scope["method"] == "POST" and scope["path"].startswith(AUTH_PREFIX):
            return "auth", self.auth_limit
        return "default", self.default_limit

    def _client_ip(self, scope: Scope) -> str:
        if self.trust_proxy_headers:
            # Assumes exactly one trusted proxy, which appends the address it saw as the last entry.
            for name, value in scope.get("headers", []):
                if name == b"x-forwarded-for":
                    last = value.decode("latin-1").split(",")[-1].strip()
                    if last:
                        return last
        client = scope.get("client")
        return str(client[0]) if client else "unknown"

    def _hit(self, key: tuple[str, str], limit: int) -> Optional[int]:
        """Count one request; return the seconds to wait if over the limit, else None."""
        now = self.clock()
        window = int(now // WINDOW_SECONDS)
        if key not in self._windows and len(self._windows) >= MAX_TRACKED_KEYS:
            self._prune(window)
            if len(self._windows) >= MAX_TRACKED_KEYS:
                return max(1, math.ceil((window + 1) * WINDOW_SECONDS - now))
        current, count = self._windows.get(key, (window, 0))
        if current != window:
            count = 0
        count += 1
        self._windows[key] = (window, count)
        if count <= limit:
            return None
        return max(1, math.ceil((window + 1) * WINDOW_SECONDS - now))

    def _prune(self, window: int) -> None:
        for key in [k for k, (w, _) in self._windows.items() if w != window]:
            del self._windows[key]
