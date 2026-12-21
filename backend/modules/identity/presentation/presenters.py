"""Usuarios y sesiones → dicts con la forma exacta que hoy devuelve la API."""

from __future__ import annotations

from modules.identity.application.results import LoginResult
from modules.identity.domain.entities import AppUser
from shared.infrastructure.config import settings


def app_user(u: AppUser) -> dict:
    """Usuario para la API: nunca incluye hash ni secretos TOTP."""
    return {
        "id": u.id,
        "username": u.username,
        "rol": u.rol,
        "activo": u.activo,
        "created_at": u.created_at,
        "totp_enabled": u.totp_enabled,
        "email": u.email,
        "phone": u.phone,
        "email_verified": u.email_verified,
    }


def session_user(u: AppUser) -> dict:
    return {"id": u.id, "username": u.username, "rol": u.rol,
            "email": u.email, "totp_enabled": u.totp_enabled}


def session_payload(result: LoginResult) -> dict:
    return {
        "access_token": result.access_token,
        "refresh_token": result.refresh_token,
        "expires_in": settings().jwt_ttl_seconds,
        "token_type": "bearer",
        "user": session_user(result.user),
    }


def me(current: dict, user: AppUser | None) -> dict:
    """`current` viene de `get_current_user`; `user`, de la BD (puede faltar)."""
    return {"id": current["id"], "username": current["username"], "rol": current["rol"],
            "email": user.email if user else None,
            "totp_enabled": bool(user and user.totp_enabled)}
