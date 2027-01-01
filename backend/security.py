"""Access rules for an app that has no login and trusts only its own pages."""

import os
from pathlib import Path
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

LOOPBACK_HOSTS = ["localhost", "127.0.0.1"]


def allowed_hosts(allowed_origins: list[str]) -> list[str]:
    """Host names the app answers to: this computer, plus those of the allowed origins."""
    return LOOPBACK_HOSTS + [urlsplit(origin).hostname or "" for origin in allowed_origins]


def resolve_inside(root: Path, relative_path: str) -> Path | None:
    """Return the file at relative_path under root, or None if it is missing or outside root.

    Only the text of the path is normalized. Path.resolve() would touch the disk first,
    and on Windows a path such as //host/share makes the system connect to that host.
    """
    candidate = Path(os.path.normpath(root / relative_path))
    if candidate.is_relative_to(root) and candidate.is_file():
        return candidate
    return None


class ForeignSiteGuard:
    """Refuse requests and WebSockets that another website sends through the user's browser.

    CORS is not enough: it stops the other site from reading the answer, not from sending
    the request, and it does not apply to WebSockets. Clients that are not browsers send
    neither of the headers checked here and keep working.
    """

    def __init__(self, app: ASGIApp, allowed_origins: list[str]) -> None:
        self.app = app
        self.allowed_origins = allowed_origins

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket") or not self._is_foreign(scope):
            await self.app(scope, receive, send)
        elif scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            response = JSONResponse({"detail": "Request from another website refused"}, status_code=403)
            await response(scope, receive, send)

    def _is_foreign(self, scope: Scope) -> bool:
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin is not None:
            is_same_origin = origin.partition("://")[2] == headers.get("host")
            return not is_same_origin and origin not in self.allowed_origins
        # Image tags and plain links send no Origin. A link may open a page of the app, never an API route.
        return scope["path"].startswith("/api/") and headers.get("sec-fetch-site") == "cross-site"
