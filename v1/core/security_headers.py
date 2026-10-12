"""No page of this app may be shown inside another site's frame, unless it says otherwise.

Without this, any website could load the signed-in app in an invisible frame and trick an
owner into clicking "Approve" or "Delete" (clickjacking). The one page that is meant to be
framed, the business's chat page inside its own website widget, sets its own
frame-ancestors list (routers/public.py, frame_ancestors), and this leaves it alone.

Plain ASGI rather than BaseHTTPMiddleware, so streamed responses (the campaign chat's
server-sent events) pass through untouched: only the response's opening headers change.
"""

from __future__ import annotations

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class FrameGuard:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if "content-security-policy" not in headers:
                    headers["Content-Security-Policy"] = "frame-ancestors 'none'"
                    headers["X-Frame-Options"] = "DENY"
            await send(message)

        await self.app(scope, receive, send_with_headers)
