"""The base every client for another service builds on.

One place for what every outgoing call needs: a timeout, retries for calls that are safe to
repeat, this service's internal key, the request ID of the request being served, and errors
turned into this app's own.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, ClassVar

import httpx

from core import context
from core.config import get_settings
from shared.auth.internal import HEADER as INTERNAL_KEY_HEADER
from shared.errors import AppError
from shared.middleware.request_id import HEADER as REQUEST_ID_HEADER

logger = logging.getLogger(__name__)

# Repeating these changes nothing on the other side. POST and PATCH are never retried: a retry
# could charge, send or create twice.
IDEMPOTENT = frozenset({"GET", "HEAD", "PUT", "DELETE", "OPTIONS"})
RETRY_STATUSES = frozenset({502, 503, 504})


def _path(url: str) -> str:
    """A URL without its query string, which may hold values that don't belong in a log."""
    return url.split("?", 1)[0]


class UpstreamError(AppError):
    """Another service refused the call or failed.

    `service` and `upstream_status` say which and how, for the code that catches this. They are
    not part of the response: a caller of this service has no business knowing what is behind it.
    """

    service: str | None = None
    upstream_status: int | None = None

    status_code = 502
    code = "upstream_error"
    message = "A service this one depends on failed"


class UpstreamTimeoutError(UpstreamError):
    status_code = 504
    code = "upstream_timeout"
    message = "A service this one depends on did not answer in time"


class ServiceClient:
    """An HTTP client for one other service. Subclass it and add one method per call you make."""

    _open: ClassVar[list[ServiceClient]] = []

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 5.0,
        retries: int = 2,
        backoff: float = 0.2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name = type(self).__name__
        self.retries = retries
        self.backoff = backoff
        # Redirects are not followed: one could carry the internal key to another host.
        self._http = httpx.AsyncClient(
            base_url=base_url, timeout=timeout, transport=transport, follow_redirects=False
        )
        ServiceClient._open.append(self)

    async def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        """Send one call. Returns a 2xx or 3xx response; anything else is an `UpstreamError`."""
        # Only a path on this client's own service: anything else could send the internal key elsewhere.
        if not url.startswith("/") or url.startswith("//") or ".." in url or "://" in url:
            raise ValueError(f"{self.name} takes a path such as '/api/v1/things', not {url!r}")
        headers = {INTERNAL_KEY_HEADER: get_settings().INTERNAL_API_KEY, **kwargs.pop("headers", {})}
        if request_id := context.request_id.get():
            headers[REQUEST_ID_HEADER] = request_id
        attempts = 1 + (self.retries if method.upper() in IDEMPOTENT else 0)

        for attempt in range(1, attempts + 1):
            last = attempt == attempts
            try:
                response = await self._http.request(method, url, headers=headers, **kwargs)
            except httpx.TimeoutException as error:
                if last:
                    raise self._failure(UpstreamTimeoutError, method, url, "timed out") from error
            except httpx.TransportError as error:
                if last:
                    raise self._failure(UpstreamError, method, url, "could not be reached") from error
            else:
                if response.status_code not in RETRY_STATUSES or last:
                    return self._checked(response)
            logger.warning("%s %s %s failed, retrying (attempt %d)", self.name, method, _path(url), attempt)
            await asyncio.sleep(self.backoff * 2 ** (attempt - 1))
        raise AssertionError("unreachable")  # pragma: no cover

    def _checked(self, response: httpx.Response) -> httpx.Response:
        if response.status_code >= 400:
            request = response.request
            raise self._failure(
                UpstreamError,
                request.method,
                request.url.path,
                f"answered {response.status_code}",
                response.status_code,
            )
        return response

    def _failure(
        self, kind: type[UpstreamError], method: str, url: str, what: str, status: int | None = None
    ) -> UpstreamError:
        """An error for the caller of this service: which service failed is logged, never sent to them."""
        logger.error("%s %s %s %s", self.name, method, _path(url), what)
        error = kind()
        error.service, error.upstream_status = self.name, status
        return error

    async def aclose(self) -> None:
        await self._http.aclose()


async def close_clients() -> None:
    """Close every client's connections. Called once, when the process shuts down."""
    while ServiceClient._open:
        await ServiceClient._open.pop().aclose()
