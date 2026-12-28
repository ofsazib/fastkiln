from httpx import AsyncClient


async def test_live(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert response.headers["x-request-id"]


async def test_ready_reaches_the_database(client: AsyncClient) -> None:
    response = await client.get("/health/ready")

    assert response.status_code == 200


async def test_unknown_route_answers_with_the_envelope(client: AsyncClient) -> None:
    response = await client.get("/nope")

    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "message": "Not Found",
        "data": None,
        "error": {"code": "http_404", "details": None},
    }
