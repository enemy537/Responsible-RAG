"""Reject requests that did not come through CloudFront (AWS mode only).

CloudFront adds a secret header; the default ``execute-api`` endpoint is public,
so the API checks it against the SSM ``origin_verify`` value. Fails closed when
the secret is missing. Local mode does not check.
"""

import hmac
import os

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from responsible_rag.api.secrets import origin_verify_secret
from responsible_rag.config import get_settings

DEFAULT_HEADER = "x-origin-verify"


class OriginVerifyMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._header = os.environ.get("ORIGIN_VERIFY_HEADER", DEFAULT_HEADER).lower().encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or get_settings().app_env != "aws":
            await self.app(scope, receive, send)
            return
        expected = origin_verify_secret().encode()
        supplied = dict(scope["headers"]).get(self._header, b"")
        if not expected or not hmac.compare_digest(supplied, expected):
            await JSONResponse({"detail": "Forbidden"}, status_code=403)(scope, receive, send)
            return
        await self.app(scope, receive, send)
