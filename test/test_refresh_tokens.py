import pytest

from sqlalchemy import func, select, update

from app.models import RefreshToken, User
from test.conftest import TestSessionLocal

EMAIL = "refresh@test.com"
PASSWORD = "Str0ng-test-pass"


async def login(client):
    await client.post("/auth/register", json={"email": EMAIL, "password": PASSWORD})
    response = await client.post("/auth/jwt/login", data={"username": EMAIL, "password": PASSWORD})
    assert response.status_code == 200
    return response.json()


async def refresh(client, token):
    return await client.post("/auth/jwt/refresh", json={"refresh_token": token})


@pytest.mark.asyncio
async def test_login_returns_pair_and_refresh_rotates(client):
    first = await login(client)
    assert set(first) == {"access_token", "refresh_token", "token_type"}
    me = await client.get("/users/me", headers={"Authorization": f"Bearer {first['access_token']}"})
    assert me.status_code == 200

    second = await refresh(client, first["refresh_token"])
    assert second.status_code == 200
    second = second.json()
    assert second["refresh_token"] != first["refresh_token"]
    me = await client.get("/users/me", headers={"Authorization": f"Bearer {second['access_token']}"})
    assert me.status_code == 200

    # w bazie tylko hash, nie sam token
    async with TestSessionLocal() as session:
        hashes = set(await session.scalars(select(RefreshToken.token_hash)))
    assert first["refresh_token"] not in hashes and len(hashes) == 2


@pytest.mark.asyncio
async def test_reused_refresh_token_revokes_family(client):
    first = await login(client)
    second = (await refresh(client, first["refresh_token"])).json()

    # ktoś użył starego tokenu drugi raz: odmowa i unieważnienie całej rodziny
    reuse = await refresh(client, first["refresh_token"])
    assert reuse.status_code == 401
    assert reuse.json()["detail"] == "REFRESH_TOKEN_INVALID"
    assert (await refresh(client, second["refresh_token"])).status_code == 401

    # nowe logowanie = nowa rodzina, działa niezależnie
    third = await login(client)
    assert (await refresh(client, third["refresh_token"])).status_code == 200


@pytest.mark.asyncio
async def test_refresh_rejects_unknown_expired_and_inactive(client):
    assert (await refresh(client, "not-a-real-token")).status_code == 401

    expired = await login(client)
    async with TestSessionLocal() as session:
        await session.execute(update(RefreshToken).values(expires_at=func.now() - func.make_interval(0, 0, 0, 1)))
        await session.commit()
    assert (await refresh(client, expired["refresh_token"])).status_code == 401

    active = await login(client)
    async with TestSessionLocal() as session:
        await session.execute(update(User).where(User.email == EMAIL).values(is_active=False))
        await session.commit()
    assert (await refresh(client, active["refresh_token"])).status_code == 401


@pytest.mark.asyncio
async def test_bad_login_still_400(client):
    await login(client)
    response = await client.post("/auth/jwt/login", data={"username": EMAIL, "password": "Wrong-pass-123"})
    assert response.status_code == 400
    assert response.json()["detail"] == "LOGIN_BAD_CREDENTIALS"


@pytest.mark.asyncio
async def test_logout_revokes_only_this_device(client):
    phone = await login(client)
    laptop = await login(client)

    response = await client.post("/auth/jwt/logout", json={"refresh_token": phone["refresh_token"]})
    assert response.status_code == 204
    assert (await refresh(client, phone["refresh_token"])).status_code == 401
    assert (await refresh(client, laptop["refresh_token"])).status_code == 200
    # nieznany token: też 204, nic nie zdradzamy
    assert (await client.post("/auth/jwt/logout", json={"refresh_token": "nope"})).status_code == 204


@pytest.mark.asyncio
async def test_logout_all_revokes_every_device(client):
    phone = await login(client)
    laptop = await login(client)
    assert (await client.post("/auth/jwt/logout-all")).status_code == 401  # bez access tokenu

    headers = {"Authorization": f"Bearer {laptop['access_token']}"}
    assert (await client.post("/auth/jwt/logout-all", headers=headers)).status_code == 204
    assert (await refresh(client, phone["refresh_token"])).status_code == 401
    assert (await refresh(client, laptop["refresh_token"])).status_code == 401


@pytest.mark.asyncio
async def test_password_change_revokes_tokens(client):
    other = await login(client)
    current = await login(client)
    headers = {"Authorization": f"Bearer {current['access_token']}"}

    # zmiana innego pola nie wylogowuje
    assert (await client.patch("/users/me", json={"email": "refresh@test.com"}, headers=headers)).status_code == 200
    assert (await refresh(client, other["refresh_token"])).status_code == 200

    other = await login(client)
    assert (await client.patch("/users/me", json={"password": "N3w-strong-pass"}, headers=headers)).status_code == 200
    assert (await refresh(client, other["refresh_token"])).status_code == 401


@pytest.mark.asyncio
async def test_password_reset_revokes_tokens(client, monkeypatch):
    from app.users import UserManager

    captured = {}

    async def capture(self, user, token, request=None):
        captured["token"] = token

    monkeypatch.setattr(UserManager, "on_after_forgot_password", capture)
    session = await login(client)
    assert (await client.post("/auth/forgot-password", json={"email": EMAIL})).status_code == 202
    reset = await client.post("/auth/reset-password", json={"token": captured["token"], "password": "N3w-strong-pass"})
    assert reset.status_code == 200
    assert (await refresh(client, session["refresh_token"])).status_code == 401
