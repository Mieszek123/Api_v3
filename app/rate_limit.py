import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse

# ścieżka POST -> (max prób, okno w sekundach), liczone osobno dla każdego IP
AUTH_LIMITS = {
    "/auth/jwt/login": (10, 60),
    "/auth/jwt/refresh": (30, 60),
    "/auth/jwt/logout": (30, 60),
    "/auth/register": (5, 60),
    "/auth/forgot-password": (5, 60),
    "/auth/reset-password": (10, 60),
    "/auth/request-verify-token": (5, 60),
    "/auth/verify": (10, 60),
}


class RateLimiter:
    """Przesuwane okno w pamięci procesu.

    shortcut: stan w pamięci jednego procesu uvicorn; przy kilku workerach/instancjach przenieść do Redis albo na proxy.
    """

    def __init__(self) -> None:
        self.enabled = True
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def retry_after(self, key: tuple[str, str], limit: int, window: int) -> int | None:
        """Rejestruje próbę; zwraca ile sekund czekać, jeśli limit przekroczony, inaczej None."""
        now = time.monotonic()
        if len(self._hits) > 10_000:  # sprzątanie IP, które dawno nic nie wysłały, żeby słownik nie rósł bez końca
            self._hits = defaultdict(deque, {k: v for k, v in self._hits.items() if v and v[-1] > now - window})
        hits = self._hits[key]
        while hits and hits[0] <= now - window:
            hits.popleft()
        if len(hits) >= limit:
            return int(hits[0] + window - now) + 1
        hits.append(now)
        return None

    def reset(self) -> None:
        self._hits.clear()


limiter = RateLimiter()


async def auth_rate_limit(request: Request, call_next):
    rule = AUTH_LIMITS.get(request.url.path) if request.method == "POST" else None
    if rule and limiter.enabled:
        # request.client.host to IP klienta; za reverse proxy uvicorn musi mieć --forwarded-allow-ips na IP proxy
        ip = request.client.host if request.client else "unknown"
        wait = limiter.retry_after((request.url.path, ip), *rule)
        if wait is not None:
            return JSONResponse(
                {"detail": "Too many requests, try again later"}, status_code=429, headers={"Retry-After": str(wait)}
            )
    return await call_next(request)
