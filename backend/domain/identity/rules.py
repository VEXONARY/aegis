"""Reglas de identidad sin dependencias."""

from __future__ import annotations

MIN_PASSWORD_LENGTH = 12
# Límite superior: PBKDF2 con contraseñas de megabytes es una vía de DoS.
MAX_PASSWORD_LENGTH = 256


def looks_like_email(value: str) -> bool:
    value = (value or "").strip()
    local, at, domain = value.partition("@")
    return bool(at and local and "." in domain and not any(c.isspace() for c in value))
