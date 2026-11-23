"""Wysyłka maili z wymiennym backendem (env MAIL_BACKEND).

- "none" (domyślnie): nic nie wysyła; w logu tylko adresat i temat, bez treści, bo treść zawiera token.
- "console": wypisuje cały mail do logu. Tylko lokalnie: link z tokenem w logach = przejęcie konta.

Prawdziwy dostawca (SMTP / Resend / ...) to nowa gałąź w send_mail, reszta kodu się nie zmienia.
"""

import logging
import os
from dataclasses import dataclass
from urllib.parse import urlencode

logger = logging.getLogger(__name__)


@dataclass
class Mail:
    to: str
    subject: str
    body: str


def frontend_link(path: str, **params: str) -> str:
    """Link do strony frontendu, np. /reset-password?token=... (FRONTEND_URL z env)."""
    base = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
    return f"{base}{path}?{urlencode(params)}"


async def send_mail(mail: Mail) -> None:
    # shortcut: wysyłka w trakcie żądania; przy prawdziwym dostawcy przenieść do BackgroundTasks / kolejki
    backend = os.getenv("MAIL_BACKEND", "none")
    if backend == "none":
        logger.info("Mail '%s' to %s not sent (MAIL_BACKEND=none)", mail.subject, mail.to)
    elif backend == "console":
        logger.warning("MAIL to=%s subject=%s\n%s", mail.to, mail.subject, mail.body)
    else:
        raise RuntimeError(f"Unknown MAIL_BACKEND: {backend}")


def reset_password_mail(email: str, token: str) -> Mail:
    link = frontend_link("/reset-password", token=token)
    return Mail(
        to=email,
        subject="Reset hasła — TestForge",
        body=f"Ktoś poprosił o reset hasła do Twojego konta.\n\nUstaw nowe hasło: {link}\n\n"
        "Jeśli to nie Ty, zignoruj tę wiadomość.",
    )


def verify_email_mail(email: str, token: str) -> Mail:
    link = frontend_link("/verify-email", token=token)
    return Mail(
        to=email,
        subject="Potwierdź adres e-mail — TestForge",
        body=f"Potwierdź swój adres e-mail: {link}\n\nJeśli nie zakładałeś konta, zignoruj tę wiadomość.",
    )
