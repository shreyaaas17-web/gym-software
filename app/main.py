from fastapi import FastAPI
from app.api.health import router as health_router
from app.api.v1.auth import router as auth_router
from app.api.v1.gyms import router as gym_router
from app.api.v1.users import router as user_router
from app.api.v1.payments import router as payment_router
from app.api.v1.dieticians import router as dietician_router
from app.api.v1.member import router as member_router
from app.api.v1.owner import router as owner_router
from app.api.v1.planner import router as planner_router
from app.api.v1.fitness import router as fitness_router
from app.api.v1.subscription import router as subscription_router
from app.api.v1.messaging import router as messaging_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.admin_payouts import router as admin_payouts_router
from app.api.v1.admin_audit_logs import router as admin_audit_logs_router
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
from app.api.v1.gymflow import router as gymflow_router, seed_default_plans
from app.core.database import engine, SessionLocal
from app.models import memberships as _memberships
from app.api.ws.chat import websocket_endpoint
from app.middleware.request_context import RequestContextMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from pathlib import Path
from fastapi import Request
from fastapi.responses import JSONResponse
import traceback
from app.core.config import settings

app = FastAPI(
    title="Gym Software API",
    version="1.0",
    docs_url="/docs",
)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1:8001",
        "http://localhost:8001",
    ],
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
    """Return the real error as JSON (dev only) instead of a blank 500."""
    traceback.print_exc()
    if settings.ENVIRONMENT == "dev":
        first_line = (str(exc).splitlines() or [""])[0][:300]
        detail = f"Server error - {type(exc).__name__}: {first_line}"
    else:
        detail = "Internal server error"
    return JSONResponse(status_code=500, content={"detail": detail})

base = "/api/v1"

app.include_router(health_router, prefix=base + "/health")
app.include_router(dietician_router, prefix=base + "/dieticians")
app.include_router(auth_router, prefix=base + "/auth")
app.include_router(gym_router, prefix=base + "/gyms")
app.include_router(member_router, prefix=base + "/member")
app.include_router(owner_router, prefix=base + "/owner")
app.include_router(planner_router, prefix=base + "/planner")
app.include_router(fitness_router, prefix=base + "/fitness")
app.include_router(user_router, prefix=base + "/users")
app.include_router(payment_router, prefix=base + "/payments")
app.include_router(subscription_router, prefix=base + "/subscription-plans")
app.include_router(notifications_router, prefix=base + "/notifications")
app.include_router(messaging_router, prefix=base + "/messages")
app.include_router(admin_payouts_router, prefix=base + "/admin/payouts")
app.include_router(admin_audit_logs_router, prefix=base + "/admin/audit-logs")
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

# New tables for gym plans / memberships / approvals (existing tables are untouched).
_memberships.Base.metadata.create_all(
    bind=engine,
    tables=[
        _memberships.GymPlan.__table__,
        _memberships.GymMembership.__table__,
        _memberships.GymApproval.__table__,
    ],
)


@app.on_event("startup")
def _seed_gym_plans():
    try:
        seed_default_plans(SessionLocal)
    except Exception:
        traceback.print_exc()

app.add_api_websocket_route("/ws/chat", websocket_endpoint, name="websocket_messages")


@app.get("/", include_in_schema=False)
def root_redirect():
    return RedirectResponse(url="/site/")

# Frontend website -> http://127.0.0.1:8000/site/
_frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if _frontend_dir.exists():
    app.mount("/site", StaticFiles(directory=_frontend_dir, html=True), name="site")
