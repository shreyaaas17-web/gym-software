from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from app.api.health import router as health_router
from app.api.v1.auth import router as auth_router
from app.api.v1.gyms import router as gym_router
from app.api.v1.users import router as user_router
from app.api.v1.payments import router as payment_router
from app.api.v1.dieticians import router as dietician_router
from app.api.v1.member import router as member_router
from app.api.v1.member_profile import router as member_profile_router
from app.api.v1.owner import router as owner_router
from app.api.v1.planner import router as planner_router
from app.api.v1.fitness import router as fitness_router
from app.api.v1.subscription import router as subscription_router
from app.api.v1.messaging import router as messaging_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.admin_payouts import router as admin_payouts_router
from app.api.v1.admin_payout_requests import router as admin_payout_requests_router
from app.api.v1.admin_audit_logs import router as admin_audit_logs_router
from app.api.v1.admin_support import router as admin_support_router
from app.api.v1.admin_verifications import router as admin_verifications_router
from app.api.v1.admin_invites import router as admin_invites_router
from app.api.v1.admin_users import router as admin_users_router
from app.api.v1.admin_platform_announcements import router as admin_platform_announcements_router
from app.api.v1.admin_platform_notifications import router as admin_platform_notifications_router
from app.api.v1.admin_gyms import router as admin_gyms_router
from app.api.v1.admin_dieticians import router as admin_dieticians_router
from app.api.v1.admin_reconciliation import router as admin_reconciliation_router
from app.api.v1.admin_payments import router as admin_payments_router
from app.api.v1.admin_subscriptions import router as admin_subscriptions_router
from app.api.v1.paystack_webhook import router as paystack_webhook_router
from app.api.v1.gymflow import router as gymflow_router
from app.api.v1.events import router as events_router
from app.api.v1.support import router as support_router
from app.core.database import engine
from app.api.ws.chat import websocket_endpoint
from app.middleware.request_context import RequestContextMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from pathlib import Path
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.core.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(
    title="Gym Software API",
    version="1.0",
    docs_url="/docs",
    lifespan=lifespan,
)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.ALLOWED_HOSTS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title="Gym Software API",
        version="1.0",
        routes=app.routes,
    )

    if "tags" not in openapi_schema:
        openapi_schema["tags"] = []

    openapi_schema["tags"].append({
        "name": "WebSocket",
        "description": "Real-time messaging via WebSocket (use Postman or WebSocket client to test)"
    })

    openapi_schema["components"]["schemas"]["WebSocketConnection"] = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "example": "ws://localhost:8000/ws/chat?token=JWT_TOKEN"
            },
            "description": {
                "type": "string",
                "description": "Connect to WebSocket for real-time messages"
            }
        }
    }

    openapi_schema["paths"]["/ws/chat"] = {
        "get": {
            "tags": ["WebSocket"],
            "summary": "WebSocket Connection for Real-Time Messaging",
            "description": (
                "## Real-Time Messaging WebSocket\n\n"
                "Connect to this WebSocket endpoint to receive real-time messages.\n\n"
                "### Authentication\n"
                "Pass your JWT token as a query parameter: `?token=<your_jwt>`\n\n"
                "### Message Types You Can Send:\n\n"
                "**1. Send a message**\n"
                "```json\n"
                "{\n"
                '    "type": "message",\n'
                '    "payload": {\n'
                '        "receiver_id": "user-uuid",\n'
                '        "content": "Hello!"\n'
                "    }\n"
                "}\n"
                "```\n\n"
                "**2. Keep alive (ping)**\n"
                "```json\n"
                '{"type": "ping"}\n'
                "```\n\n"
                "### Messages You Will Receive:\n\n"
                "**1. New message from someone**\n"
                "```json\n"
                "{\n"
                '    "type": "message",\n'
                '    "payload": {\n'
                '        "message_id": "uuid",\n'
                '        "sender_id": "uuid",\n'
                '        "sender_type": "gym_user",\n'
                '        "receiver_id": "uuid",\n'
                '        "receiver_type": "gym_owner",\n'
                '        "content": "Hello!",\n'
                '        "file_id": null,\n'
                '        "created_at": "2024-01-01T00:00:00"\n'
                "    }\n"
                "}\n"
                "```\n\n"
                "**2. Message sent confirmation**\n"
                "```json\n"
                "{\n"
                '    "type": "sent",\n'
                '    "payload": {\n'
                '        "message_id": "uuid",\n'
                '        "created_at": "2024-01-01T00:00:00"\n'
                "    }\n"
                "}\n"
                "```\n\n"
                "**3. Pong response**\n"
                "```json\n"
                '{"type": "pong"}\n'
                "```\n\n"
                "### Error Responses\n"
                "```json\n"
                '{"type": "error", "message": "Error description"}\n'
                "```"
            ),
            "parameters": [
                {
                    "name": "token",
                    "in": "query",
                    "required": True,
                    "schema": {"type": "string"},
                    "description": "JWT access token (obtained from /api/v1/auth/signin)"
                }
            ],
            "responses": {
                "101": {
                    "description": "Switching Protocols - WebSocket connection established"
                },
                "403": {
                    "description": "Forbidden - Invalid or expired token"
                }
            }
        }
    }

    app.openapi_schema = openapi_schema
    return app.openapi_schema


app.openapi = custom_openapi


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", None)
    logger.exception(
        "Unhandled request failure request_id=%s exception_type=%s",
        request_id,
        type(exc).__name__,
    )
    return JSONResponse(
        status_code=500,
        content={
            "code": "INTERNAL_SERVER_ERROR",
            "message": "Internal server error",
            "details": None,
            "detail": "Internal server error",
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    details = None if isinstance(exc.detail, str) else exc.detail
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": f"HTTP_{exc.status_code}",
            "message": message,
            "details": details,
            "detail": exc.detail,
        },
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(request: Request, exc: RequestValidationError):
    details = [
        {
            "loc": list(error.get("loc", ())),
            "msg": error.get("msg", "Invalid value"),
            "type": error.get("type", "value_error"),
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "code": "VALIDATION_ERROR",
            "message": "Request validation failed",
            "details": details,
            "detail": details,
        },
    )

base = "/api/v1"

app.include_router(health_router, prefix=base + "/health")
app.include_router(dietician_router, prefix=base + "/dieticians")
app.include_router(auth_router, prefix=base + "/auth")
app.include_router(gym_router, prefix=base + "/gyms")
app.include_router(member_router, prefix=base + "/member")
app.include_router(member_profile_router, prefix=base + "/member/profile")
app.include_router(owner_router, prefix=base + "/owner")
app.include_router(planner_router, prefix=base + "/planner")
app.include_router(fitness_router, prefix=base + "/fitness")
app.include_router(user_router, prefix=base + "/users")
app.include_router(payment_router, prefix=base + "/payments")
app.include_router(subscription_router, prefix=base + "/subscription-plans")
app.include_router(notifications_router, prefix=base + "/notifications")
app.include_router(messaging_router, prefix=base + "/messages")
app.include_router(admin_payouts_router, prefix=base + "/admin/payouts")
app.include_router(admin_payout_requests_router, prefix=base + "/admin/payout-requests")
app.include_router(admin_audit_logs_router, prefix=base + "/admin/audit-logs")
app.include_router(admin_support_router, prefix=base + "/admin/support/requests")
app.include_router(admin_verifications_router, prefix=base + "/admin/verifications")
app.include_router(admin_invites_router, prefix=base + "/admin/admin-invites")
app.include_router(admin_users_router, prefix=base + "/admin/users")
app.include_router(admin_platform_announcements_router, prefix=base + "/admin/platform/announcements")
app.include_router(admin_platform_notifications_router, prefix=base + "/admin/platform/notifications")
app.include_router(admin_gyms_router, prefix=base + "/admin/gyms")
app.include_router(admin_dieticians_router, prefix=base + "/admin/dieticians")
app.include_router(admin_reconciliation_router, prefix=base + "/admin/payments/reconciliation-events")
app.include_router(admin_payments_router, prefix=base + "/admin/payments")
app.include_router(admin_subscriptions_router, prefix=base + "/admin/subscriptions")
app.include_router(paystack_webhook_router, prefix=base + "/paystack")
app.include_router(gymflow_router, prefix=base + "/gymflow")
app.include_router(events_router, prefix=base + "/events")
app.include_router(support_router, prefix=base + "/support")

app.add_api_websocket_route("/ws/chat", websocket_endpoint, name="websocket_messages")


@app.get("/", include_in_schema=False)
def root_redirect():
    return RedirectResponse(url="/site/")

# Frontend website -> http://127.0.0.1:8000/site/
_frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if _frontend_dir.exists():
    app.mount("/site", StaticFiles(directory=_frontend_dir, html=True), name="site")
