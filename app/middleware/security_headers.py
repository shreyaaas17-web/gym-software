from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings

# Single source of truth for response security headers (RequestContextMiddleware
# only handles request ids). The CSP is enforced and matches the CDNs index.html loads.
CSP_POLICY = (
    "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
    "form-action 'self'; script-src 'self' 'wasm-unsafe-eval' https://unpkg.com https://ajax.googleapis.com "
    "https://cdn.jsdelivr.net https://checkout.razorpay.com; "
    "worker-src 'self' blob:; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com "
    "https://use.fontawesome.com https://cdn.jsdelivr.net https://unpkg.com; "
    "font-src 'self' data: https://fonts.gstatic.com https://use.fontawesome.com "
    "https://cdn.jsdelivr.net; img-src 'self' data: blob: https:; "
    "connect-src 'self' blob: https: wss: https://api.razorpay.com; "
    "frame-src 'self' https://api.razorpay.com https://checkout.razorpay.com"
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(self), geolocation=(self), microphone=()",
    # Razorpay opens bank pages in a popup, so the page must keep a handle to it.
    "Cross-Origin-Opener-Policy": "same-origin-allow-popups",
    "Content-Security-Policy": CSP_POLICY,
}
HSTS_VALUE = "max-age=31536000; includeSubDomains"


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.is_production = settings.ENVIRONMENT == "prod"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
                if self.is_production:
                    headers.setdefault("Strict-Transport-Security", HSTS_VALUE)
            await send(message)

        await self.app(scope, receive, send_with_headers)
