"""Piezas compartidas por los casos de uso de recuperación de contraseña.

- Solo cuentas activas con el correo confirmado reciben el código.
- El código se guarda como HMAC-SHA256 con la clave del servidor, el id de
  la cuenta y un propósito propio: no sirve como código de verificación.
"""

from __future__ import annotations

import hmac

from modules.identity.application.ports import CodeHasher, UserRepository
from modules.identity.domain.codes import is_well_formed
from modules.identity.domain.entities import AppUser
from modules.identity.domain.rules import looks_like_email


def reset_hash(hasher: CodeHasher, user_id: int, code: str) -> str:
    return hasher.digest(f"password-reset:{user_id}:{code}")


def reset_account(users: UserRepository, email: str) -> AppUser | None:
    email = (email or "").strip()
    if not looks_like_email(email):
        return None
    user = users.find_by_email(email)
    if user is None or not user.email_verified or not user.activo:
        return None
    return user


def user_for_code(
    users: UserRepository, hasher: CodeHasher, email: str, code: str
) -> AppUser | None:
    """La cuenta, si el código tiene buen formato. `code` ya viene sin espacios."""
    user = reset_account(users, email)
    if user is None or not is_well_formed(code):
        # Mismo trabajo que un intento real: el tiempo no revela si existe la cuenta.
        hmac.compare_digest(reset_hash(hasher, 0, code or "0"), "0" * 64)
        return None
    return user
