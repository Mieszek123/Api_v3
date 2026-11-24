import logging
from urllib.parse import parse_qs, urlparse

import pytest

import app.app
import app.users
from app.mail import Mail, send_mail

EMAIL = "mail@test.com"
PASSWORD = "Str0ng-test-pass"


@pytest.fixture
def outbox(monkeypatch):
    sent: list[Mail] = []

    async def capture(mail):
        sent.append(mail)

    monkeypatch.setattr(app.users, "send_mail", capture)
    return sent


def token_from(mail: Mail) -> str:
    link = next(word for word in mail.body.split() if word.startswith("http"))
    return parse_qs(urlparse(link).query)["token"][0]


async def login(client, password=PASSWORD):
    return await client.post("/auth/jwt/login", data={"username": EMAIL, "password": password})


@pytest.mark.asyncio
async def test_register_sends_verification_and_verify_works(client, outbox, monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", "https://testforge.pl/")
    await client.post("/auth/register", json={"email": EMAIL, "password": PASSWORD})
    assert len(outbox) == 1 and outbox[0].to == EMAIL
    assert "https://testforge.pl/verify-email?token=" in outbox[0].body

    response = await client.post("/auth/verify", json={"token": token_from(outbox[0])})
    assert response.status_code == 200 and response.json()["is_verified"] is True


@pytest.mark.asyncio
async def test_forgot_password_sends_reset_link(client, outbox):
    await client.post("/auth/register", json={"email": EMAIL, "password": PASSWORD})
    assert (await client.post("/auth/forgot-password", json={"email": EMAIL})).status_code == 202
    reset_mail = outbox[-1]
    assert "/reset-password?token=" in reset_mail.body

    new_password = "N3w-strong-pass"
    reset = await client.post("/auth/reset-password", json={"token": token_from(reset_mail), "password": new_password})
    assert reset.status_code == 200
    assert (await login(client, new_password)).status_code == 200
    # nieistniejący mail: ta sama odpowiedź 202, żadnego maila (nie zdradzamy, kto ma konto)
    count = len(outbox)
    assert (await client.post("/auth/forgot-password", json={"email": "ghost@test.com"})).status_code == 202
    assert len(outbox) == count


@pytest.mark.asyncio
async def test_require_verified_email_blocks_login_and_refresh(client, outbox, monkeypatch):
    await client.post("/auth/register", json={"email": EMAIL, "password": PASSWORD})
    tokens = (await login(client)).json()  # flaga wyłączona: niezweryfikowany loguje się

    monkeypatch.setenv("REQUIRE_VERIFIED_EMAIL", "1")
    blocked = await login(client)
    assert blocked.status_code == 400 and blocked.json()["detail"] == "LOGIN_USER_NOT_VERIFIED"
    refreshed = await client.post("/auth/jwt/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 401

    await client.post("/auth/verify", json={"token": token_from(outbox[0])})
    assert (await login(client)).status_code == 200


@pytest.mark.asyncio
async def test_mail_backends(monkeypatch, caplog):
    mail = Mail(to="a@test.com", subject="Temat", body="sekretny-token-123")
    caplog.set_level(logging.INFO, logger="app.mail")

    monkeypatch.delenv("MAIL_BACKEND", raising=False)  # domyślnie none
    await send_mail(mail)
    assert "sekretny-token-123" not in caplog.text and "not sent" in caplog.text

    monkeypatch.setenv("MAIL_BACKEND", "console")
    monkeypatch.setenv("MAIL_CONSOLE_ALLOWED", "1")
    await send_mail(mail)
    assert "sekretny-token-123" in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("backend", ["console", "smtp-typo"])  # console bez zgody
async def test_bad_mail_backend_stops_startup_and_sending(monkeypatch, caplog, backend):
    monkeypatch.setenv("MAIL_BACKEND", backend)
    monkeypatch.delenv("MAIL_CONSOLE_ALLOWED", raising=False)

    with pytest.raises(RuntimeError):
        async with app.app.app.router.lifespan_context(app.app.app):
            pass
    with pytest.raises(RuntimeError):
        await send_mail(Mail(to="a@test.com", subject="Temat", body="sekretny-token-123"))
    assert "sekretny-token-123" not in caplog.text
