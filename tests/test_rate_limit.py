from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app.middleware.rate_limit import RateLimitMiddleware


async def _ok(request):
    return PlainTextResponse("ok")


def _client(**options) -> TestClient:
    app = Starlette(
        routes=[
            Route("/api/v1/auth/signin", _ok, methods=["POST"]),
            Route("/api/v1/items", _ok, methods=["GET"]),
            Route("/api/v1/health", _ok, methods=["GET"]),
            Route("/api/v1/payments/webhook", _ok, methods=["POST"]),
        ]
    )
    # A frozen clock keeps every request inside one window, so the tests cannot flake.
    app.add_middleware(RateLimitMiddleware, enabled=True, clock=lambda: 1_000.0, **options)
    return TestClient(app)


def test_auth_posts_use_their_own_stricter_bucket():
    client = _client(default_limit=100, auth_limit=3, trust_proxy_headers=False)
    assert [client.post("/api/v1/auth/signin").status_code for _ in range(3)] == [200, 200, 200]

    blocked = client.post("/api/v1/auth/signin")
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "RATE_LIMITED"
    assert int(blocked.headers["Retry-After"]) >= 1
    assert client.get("/api/v1/items").status_code == 200


def test_default_bucket_is_limited_but_health_and_webhooks_are_exempt():
    client = _client(default_limit=2, auth_limit=3, trust_proxy_headers=False)
    assert client.get("/api/v1/items").status_code == 200
    assert client.get("/api/v1/items").status_code == 200
    assert client.get("/api/v1/items").status_code == 429

    for _ in range(5):
        assert client.get("/api/v1/health").status_code == 200
        assert client.post("/api/v1/payments/webhook").status_code == 200


def test_forwarded_for_is_ignored_unless_proxy_headers_are_trusted():
    client = _client(default_limit=1, auth_limit=3, trust_proxy_headers=False)
    assert client.get("/api/v1/items", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 200
    assert client.get("/api/v1/items", headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 429


def test_trusted_proxy_header_separates_clients():
    client = _client(default_limit=1, auth_limit=3, trust_proxy_headers=True)
    assert client.get("/api/v1/items", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 200
    assert client.get("/api/v1/items", headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 200
    assert client.get("/api/v1/items", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 429


def test_key_capacity_does_not_clear_active_limits(monkeypatch):
    monkeypatch.setattr("app.middleware.rate_limit.MAX_TRACKED_KEYS", 1)
    limiter = RateLimitMiddleware(Starlette(), enabled=True, clock=lambda: 1_000.0)

    assert limiter._hit(("default", "known-client"), 2) is None
    assert limiter._hit(("default", "new-client"), 2) == 20
    assert len(limiter._windows) == 1
    assert limiter._hit(("default", "known-client"), 2) is None
    assert limiter._hit(("default", "known-client"), 2) == 20
