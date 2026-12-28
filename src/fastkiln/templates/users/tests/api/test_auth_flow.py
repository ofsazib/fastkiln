import pytest
from httpx import AsyncClient

from shared.auth import passwords

URL = "/api/users/v1"
ACCOUNT = {"email": "Ada@Example.com", "password": "correct horse battery"}


async def register(client: AsyncClient) -> dict:
    response = await client.post(f"{URL}/register", json=ACCOUNT)
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def log_in(client: AsyncClient) -> dict:
    await register(client)
    response = await client.post(f"{URL}/login", json=ACCOUNT)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_register_creates_the_account_and_never_returns_the_password(client: AsyncClient) -> None:
    user = await register(client)

    assert user["email"] == "ada@example.com"
    assert user["roles"] == ["user"]
    assert not any("password" in key for key in user)


async def test_register_refuses_an_email_that_is_taken(client: AsyncClient) -> None:
    await register(client)

    response = await client.post(f"{URL}/register", json=ACCOUNT | {"email": "ada@example.com"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "users_email_taken"


async def test_register_refuses_a_short_password(client: AsyncClient) -> None:
    response = await client.post(f"{URL}/register", json=ACCOUNT | {"password": "short"})

    assert response.status_code == 422


async def test_log_in_then_read_your_own_account(client: AsyncClient) -> None:
    tokens = await log_in(client)

    response = await client.get(f"{URL}/me", headers=bearer(tokens["access_token"]))

    assert response.status_code == 200
    assert response.json()["data"]["email"] == "ada@example.com"


async def test_a_wrong_password_and_an_unknown_email_get_the_same_answer(client: AsyncClient) -> None:
    await register(client)

    wrong = await client.post(f"{URL}/login", json=ACCOUNT | {"password": "not the password"})
    unknown = await client.post(f"{URL}/login", json=ACCOUNT | {"email": "nobody@example.com"})

    assert wrong.status_code == unknown.status_code == 401
    assert (
        wrong.json()["error"]
        == unknown.json()["error"]
        == {"code": "users_invalid_credentials", "details": None}
    )


async def test_me_needs_a_valid_access_token(client: AsyncClient) -> None:
    tokens = await log_in(client)

    assert (await client.get(f"{URL}/me")).status_code == 401
    assert (await client.get(f"{URL}/me", headers=bearer("not-a-token"))).status_code == 401
    assert (await client.get(f"{URL}/me", headers=bearer(tokens["refresh_token"]))).status_code == 401


async def test_refresh_gives_a_working_access_token(client: AsyncClient) -> None:
    tokens = await log_in(client)

    response = await client.post(f"{URL}/refresh", json={"refresh_token": tokens["refresh_token"]})

    assert response.status_code == 200
    fresh = response.json()["data"]["access_token"]
    assert (await client.get(f"{URL}/me", headers=bearer(fresh))).status_code == 200


async def test_an_access_token_cannot_refresh(client: AsyncClient) -> None:
    tokens = await log_in(client)

    response = await client.post(f"{URL}/refresh", json={"refresh_token": tokens["access_token"]})

    assert response.status_code == 401


async def test_every_refused_sign_in_does_the_same_work(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """An unknown email must cost a password check too, or timing tells which emails have accounts."""
    await register(client)
    checked: list[str] = []
    verify = passwords._hasher.verify

    def counting(password_hash: str, password: str) -> bool:
        checked.append(password_hash)
        return verify(password_hash, password)

    monkeypatch.setattr(passwords, "_hasher", type("Hasher", (), {"verify": staticmethod(counting)})())

    await client.post(f"{URL}/login", json=ACCOUNT | {"password": "not the password"})
    await client.post(f"{URL}/login", json=ACCOUNT | {"email": "nobody@example.com"})

    assert len(checked) == 2
    assert checked[1] == passwords._DUMMY_HASH
