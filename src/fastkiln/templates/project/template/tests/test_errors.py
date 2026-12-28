"""Whatever goes wrong, the answer has the same shape, and an unexpected error never shows its text."""

from collections.abc import AsyncGenerator

import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from core.app import create_app
from shared.errors import ConflictError

SECRET = "postgresql://user:hunter2@db/prod"


@pytest_asyncio.fixture
async def api() -> AsyncGenerator[AsyncClient]:
    app: FastAPI = create_app()

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError(f"could not connect to {SECRET}")

    @app.get("/taken")
    async def taken() -> None:
        raise ConflictError("That name is taken", details={"field": "name"})

    # The app re-raises an unexpected error after answering, for the server to log.
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


async def test_an_unexpected_error_is_a_500_that_says_nothing_about_the_cause(api: AsyncClient) -> None:
    response = await api.get("/boom")

    assert response.status_code == 500
    assert response.json() == {
        "success": False,
        "message": "Something went wrong",
        "data": None,
        "error": {"code": "internal_error", "details": None},
    }
    assert "hunter2" not in response.text
    assert "Traceback" not in response.text


async def test_an_app_error_carries_its_status_code_and_details(api: AsyncClient) -> None:
    response = await api.get("/taken")

    assert response.status_code == 409
    assert response.json()["message"] == "That name is taken"
    assert response.json()["error"] == {"code": "conflict", "details": {"field": "name"}}


async def test_a_request_id_is_kept_only_as_far_as_it_is_safe_to_log(api: AsyncClient) -> None:
    sent = b"abc-123\xff injected\tfield=1"

    response = await api.get("/health", headers={b"x-request-id": sent})

    assert response.status_code == 200
    assert response.headers["x-request-id"] == "abc-123injectedfield1"
