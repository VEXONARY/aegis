"""Envío de correo transaccional con la API de Brevo.

Solo se usa para mensajes de la cuenta (códigos de verificación y avisos).
La clave viaja en la cabecera `api-key` y nunca aparece en errores ni logs.
"""

from __future__ import annotations

import logging

import httpx

from shared.application.ports import EMAIL_UNAVAILABLE
from shared.domain.errors import Unavailable
from shared.infrastructure.config import settings

logger = logging.getLogger(__name__)

# Las pruebas inyectan aquí un httpx.MockTransport para no usar la red.
_transport: httpx.BaseTransport | None = None
TIMEOUT_SECONDS = 10.0


class EmailDeliveryError(Exception):
    """No se pudo entregar el correo a Brevo (sin detalles sensibles)."""


def is_configured() -> bool:
    return settings().email_enabled


def deliver(to_email: str, to_name: str, subject: str, html: str, text: str) -> None:
    """Envía un correo; lanza EmailDeliveryError si Brevo no lo acepta."""
    cfg = settings()
    if not cfg.email_enabled:
        raise EmailDeliveryError("El envío de correos no está configurado (BREVO_API_KEY).")
    payload = {
        "sender": {"email": cfg.email_sender_address, "name": cfg.email_sender_name},
        "to": [{"email": to_email, "name": to_name or to_email}],
        "subject": subject,
        "htmlContent": html,
        "textContent": text,
    }
    headers = {
        "api-key": cfg.brevo_api_key,
        "accept": "application/json",
        "content-type": "application/json",
    }
    try:
        with httpx.Client(transport=_transport, timeout=TIMEOUT_SECONDS,
                          follow_redirects=False) as client:
            response = client.post(f"{cfg.brevo_api_url}/smtp/email",
                                   json=payload, headers=headers)
    except httpx.HTTPError as exc:
        logger.warning("Brevo no respondió: %s", type(exc).__name__)
        raise EmailDeliveryError("No se pudo conectar con Brevo.") from None
    if response.status_code >= 300:
        code = ""
        try:
            code = str(response.json().get("code", ""))[:40]
        except ValueError:
            pass
        logger.warning("Brevo rechazó el correo: HTTP %s %s", response.status_code, code)
        raise EmailDeliveryError(f"Brevo rechazó el envío (HTTP {response.status_code}).")


class BrevoEmailSender:
    """Adaptador del puerto `EmailSender`."""

    def is_configured(self) -> bool:
        return is_configured()

    def send(self, to_email, to_name, subject, html, text) -> None:
        # `deliver` se busca en el módulo en cada llamada: las pruebas lo sustituyen.
        try:
            deliver(to_email, to_name, subject, html, text)
        except EmailDeliveryError:
            raise Unavailable(EMAIL_UNAVAILABLE) from None
