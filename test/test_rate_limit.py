import pytest

from app.rate_limit import AUTH_LIMITS, limiter


@pytest.mark.asyncio
async def test_login_rate_limited_per_ip(client):
    limiter.enabled = True
    limit, _ = AUTH_LIMITS["/auth/jwt/login"]
    form = {"username": "nobody@test.com", "password": "Wrong-pass-123"}
    for _ in range(limit):
        assert (await client.post("/auth/jwt/login", data=form)).status_code == 400
    response = await client.post("/auth/jwt/login", data=form)
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    # inne ścieżki mają osobny licznik
    register = await client.post("/auth/register", json={"email": "new@test.com", "password": "Str0ng-test-pass"})
    assert register.status_code == 201


def test_window_expires():
    limiter.enabled = True
    key = ("/x", "1.2.3.4")
    assert limiter.retry_after(key, 1, 60) is None
    assert limiter.retry_after(key, 1, 60) is not None
    limiter._hits[key][0] -= 61  # udajemy, że minęła minuta
    assert limiter.retry_after(key, 1, 60) is None
