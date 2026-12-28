"""Give every request an ID: taken from X-Request-ID or generated, logged, and returned."""

import re
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core import context

HEADER = "x-request-id"
# What a caller may send as an ID. Anything else is dropped, since the ID is written into log
# lines and into headers of calls this service makes.
_NOT_ALLOWED = re.compile(r"[^A-Za-z0-9._-]")


def _clean(incoming: bytes | None) -> str:
    cleaned = _NOT_ALLOWED.sub("", incoming.decode("latin-1"))[:64] if incoming else ""
    return cleaned or uuid4().hex


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _clean(dict(scope["headers"]).get(HEADER.encode()))
        token = context.request_id.set(request_id)

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            context.request_id.reset(token)
