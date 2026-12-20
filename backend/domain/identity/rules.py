"""Reglas de identidad sin dependencias."""

from __future__ import annotations

import re

from domain.shared.errors import InvalidInput

MIN_PASSWORD_LENGTH = 12
# Límite superior: PBKDF2 con contraseñas de megabytes es una vía de DoS.
MAX_PASSWORD_LENGTH = 256

# Correo razonable: algo@dominio.tld, sin espacios. La comprobación real la
# hace el código de verificación que llega al buzón.
EMAIL_PATTERN = re.compile(r"[^@\s]{1,64}@[^@\s]+\.[A-Za-z]{2,}")
USERNAME_PATTERN = re.compile(r"[A-Za-z0-9._-]{3,32}")
PHONE_PATTERN = re.compile(r"\+?[0-9]{7,15}")
MAX_EMAIL_LENGTH = 254


def looks_like_email(value: str) -> bool:
    value = (value or "").strip()
    local, at, domain = value.partition("@")
    return bool(at and local and "." in domain and not any(c.isspace() for c in value))


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


def normalize_phone(phone: str | None) -> str | None:
    raw = re.sub(r"[\s\-().]", "", phone or "")
    if not raw:
        return None
    if not PHONE_PATTERN.fullmatch(raw):
        raise InvalidInput("El celular debe tener entre 7 y 15 dígitos (puedes empezar con +).")
    return raw


def validate_registration(
    username: str, email: str, password: str, phone: str | None
) -> tuple[str, str, str | None]:
    """Valida los datos de alta y devuelve (usuario, correo, celular) normalizados."""
    username = (username or "").strip()
    email = normalize_email(email)
    if not username:
        raise InvalidInput("El nombre de usuario es obligatorio.")
    if not USERNAME_PATTERN.fullmatch(username):
        raise InvalidInput(
            "El nombre de usuario debe tener entre 3 y 32 caracteres: letras, números, "
            "punto, guion o guion bajo."
        )
    if not email:
        raise InvalidInput("El correo es obligatorio.")
    if len(email) > MAX_EMAIL_LENGTH or not EMAIL_PATTERN.fullmatch(email):
        raise InvalidInput("Escribe un correo válido, por ejemplo ana@ejemplo.com.")
    if not password:
        raise InvalidInput("La contraseña es obligatoria.")
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise InvalidInput(
            f"La contraseña debe tener entre {MIN_PASSWORD_LENGTH} y "
            f"{MAX_PASSWORD_LENGTH} caracteres."
        )
    return username, email, normalize_phone(phone)


def validate_new_password(password: str) -> None:
    """Contraseña nueva al restablecerla."""
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise InvalidInput(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise InvalidInput(f"La contraseña no puede superar {MAX_PASSWORD_LENGTH} caracteres.")
