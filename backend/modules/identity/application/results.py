"""Resultados que devuelven los casos de uso de sesión."""

from __future__ import annotations

from dataclasses import dataclass

from modules.identity.domain.entities import AppUser


@dataclass(frozen=True, slots=True)
class LoginResult:
    """Sesión abierta o renovada: el usuario, su access token (JWT) y su
    refresh token."""

    user: AppUser
    access_token: str
    refresh_token: str
