"""Entidades del contexto de identidad."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class AppUser:
    """Una fila de `app_users`. Los secretos no salen en `repr` ni en presenters."""

    id: int
    username: str
    rol: str
    activo: bool
    email: str | None
    phone: str | None
    email_verified: bool
    totp_enabled: bool
    created_at: object
    password_hash: str = field(repr=False)
    totp_secret: str | None = field(repr=False)
    totp_pending_secret: str | None = field(repr=False)


@dataclass(frozen=True, slots=True)
class Session:
    """Sesión de refresh: el usuario y el rol con que se abrió."""

    user_id: int
    username: str
    rol: str
