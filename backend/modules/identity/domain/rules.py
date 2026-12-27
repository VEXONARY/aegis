"""Reglas de identidad sin dependencias."""

from __future__ import annotations

import re

from shared.domain.errors import InvalidInput

MIN_PASSWORD_LENGTH = 12
# Límite superior: PBKDF2 con contraseñas de megabytes es una vía de DoS.
MAX_PASSWORD_LENGTH = 256

USERNAME_PATTERN = re.compile(r"[A-Za-z0-9._-]{3,32}")

PASSWORD_COMPLEXITY = ("La contraseña debe incluir al menos una minúscula, una mayúscula, "
                       "un número y un carácter especial.")


def check_password_complexity(password: str) -> None:
    """Exige minúscula, mayúscula, número y un carácter especial (no cuenta el espacio)."""
    if not (any(c.islower() for c in password) and any(c.isupper() for c in password)
            and any(c.isdigit() for c in password)
            and any(not c.isalnum() and not c.isspace() for c in password)):
        raise InvalidInput(PASSWORD_COMPLEXITY)


def validate_username(username: str) -> str:
    username = (username or "").strip()
    if not username:
        raise InvalidInput("El nombre de usuario es obligatorio.")
    if not USERNAME_PATTERN.fullmatch(username):
        raise InvalidInput(
            "El nombre de usuario debe tener entre 3 y 32 caracteres: letras, números, "
            "punto, guion o guion bajo."
        )
    return username


def validate_new_password(password: str) -> None:
    """Valida la contraseña para un alta local o un cambio autenticado."""
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise InvalidInput(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise InvalidInput(f"La contraseña no puede superar {MAX_PASSWORD_LENGTH} caracteres.")
    check_password_complexity(password)
