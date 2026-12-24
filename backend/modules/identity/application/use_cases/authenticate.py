"""Caso de uso: validar nombre de usuario o correo junto con la contraseña."""

from __future__ import annotations

import secrets

from modules.identity.application.ports import PasswordHasher, UserRepository
from modules.identity.domain.entities import AppUser
from modules.identity.domain.rules import MAX_PASSWORD_LENGTH, looks_like_email


class Authenticate:
    """No comprueba si el correo está verificado ni el segundo factor."""

    def __init__(self, users: UserRepository, hasher: PasswordHasher):
        self._users = users
        self._hasher = hasher
        # Hash ficticio para igualar el tiempo de respuesta cuando la cuenta no
        # existe: sin él, una respuesta más rápida revelaría qué usuarios existen.
        self._dummy: str | None = None

    def execute(self, identifier: str, password: str) -> AppUser | None:
        if not password or len(password) > MAX_PASSWORD_LENGTH:
            return None
        user = find_by_identifier(self._users, identifier)
        if user is None or not user.activo:
            self._hasher.verify(password, self._dummy_hash())
            return None
        if not self._hasher.verify(password, user.password_hash):
            return None
        # Migración progresiva: si el hash usa menos iteraciones que las actuales,
        # se recalcula al vuelo con el estándar y se actualiza en la BD.
        if self._hasher.needs_rehash(user.password_hash):
            self._users.set_password_hash(user.id, self._hasher.hash(password))
        return user

    def _dummy_hash(self) -> str:
        if self._dummy is None:
            self._dummy = self._hasher.hash(secrets.token_urlsafe(16))
        return self._dummy


def find_by_identifier(users: UserRepository, identifier: str) -> AppUser | None:
    """Busca la cuenta por nombre de usuario o por correo, sin distinguir mayúsculas."""
    identifier = (identifier or "").strip()
    if not identifier:
        return None
    if looks_like_email(identifier):
        return users.find_by_email(identifier)
    return users.find_by_username(identifier)


def lockout_key(users: UserRepository, identifier: str) -> str:
    """Clave del contador de fallos: el usuario real si existe.

    Así el contador no depende de mayúsculas ni de cómo se escriba el correo.
    """
    user = find_by_identifier(users, identifier)
    if user is not None:
        return user.username.lower()
    return (identifier or "").strip().lower()
