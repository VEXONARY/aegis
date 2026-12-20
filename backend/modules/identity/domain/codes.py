"""Códigos por correo (verificación y recuperación): límites y reglas puras.

- Los códigos tienen CODE_DIGITS dígitos y admiten MAX_CODE_ATTEMPTS intentos.
- Entre envíos hay RESEND_COOLDOWN_SECONDS de espera y como mucho
  MAX_SENDS_PER_WINDOW envíos por cuenta cada SEND_WINDOW_HOURS horas.
- Tras MAX_REQUESTS_BEFORE_BLOCK peticiones de recuperación seguidas para un
  mismo correo (separadas menos de BLOCK_MINUTES), las siguientes se rechazan
  durante BLOCK_MINUTES.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from shared.domain.errors import RateLimited

CODE_DIGITS = 6
MAX_CODE_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
MAX_SENDS_PER_WINDOW = 5
SEND_WINDOW_HOURS = 24
PENDING_ACCOUNT_TTL_HOURS = 24
MAX_REQUESTS_BEFORE_BLOCK = 3
BLOCK_MINUTES = 15


def is_well_formed(code: str) -> bool:
    return code.isdigit() and len(code) == CODE_DIGITS


def next_send(
    send_count: int, window_started_at: datetime, last_sent_at: datetime, now: datetime
) -> tuple[int, datetime] | None:
    """(envíos en la ventana, inicio de la ventana) tras enviar otro código, o
    None si toca esperar."""
    if now - last_sent_at < timedelta(seconds=RESEND_COOLDOWN_SECONDS):
        return None
    if now - window_started_at >= timedelta(hours=SEND_WINDOW_HOURS):
        window_started_at, send_count = now, 0
    if send_count >= MAX_SENDS_PER_WINDOW:
        return None
    return send_count + 1, window_started_at


def code_usable(attempts: int, expires_at: datetime, now: datetime) -> bool:
    return attempts < MAX_CODE_ATTEMPTS and expires_at > now


@dataclass(frozen=True, slots=True)
class ResetRequestCounter:
    """Una fila de `password_reset_requests` (sin la clave)."""

    request_count: int
    window_started_at: datetime
    blocked_until: datetime | None


def requests_blocked(retry_after_seconds: float) -> RateLimited:
    retry_after = max(1, int(retry_after_seconds))
    minutes = -(-retry_after // 60)
    return RateLimited(
        f"Pediste {MAX_REQUESTS_BEFORE_BLOCK} códigos seguidos. Por seguridad, las peticiones "
        f"se bloquean {BLOCK_MINUTES} minutos: podrás pedir otro en {minutes} min.",
        retry_after=retry_after,
    )


def count_reset_request(counter: ResetRequestCounter, now: datetime) -> ResetRequestCounter:
    """Cuenta una petición más; lanza RateLimited si el correo está bloqueado."""
    window = timedelta(minutes=BLOCK_MINUTES)
    blocked_until = counter.blocked_until
    if blocked_until is not None and blocked_until > now:
        raise requests_blocked((blocked_until - now).total_seconds())
    count, started = counter.request_count, counter.window_started_at
    if blocked_until is not None or now - started >= window:
        count, started = 0, now
    count += 1
    blocked = now + window if count >= MAX_REQUESTS_BEFORE_BLOCK else None
    return ResetRequestCounter(count, started if count > 1 else now, blocked)
