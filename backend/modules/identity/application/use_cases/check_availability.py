"""Caso de uso: comprobar si un nombre de usuario y un correo están libres.

Lo usa la app al salir de cada campo del registro, antes de enviarlo. Un campo
vacío devuelve None. Un correo de una cuenta pendiente de confirmar cuenta como
libre: el alta con ese correo reenvía su código en lugar de fallar.
"""

from __future__ import annotations

from modules.identity.application.ports import UserRepository
from modules.identity.domain.rules import normalize_email


class CheckAvailability:
    def __init__(self, users: UserRepository):
        self._users = users

    def execute(self, username: str, email: str) -> dict[str, bool | None]:
        username = (username or "").strip()
        email = normalize_email(email)
        username_free = None if not username else not self._users.username_taken(username)
        email_free = None
        if email:
            existing = self._users.find_by_email(email)
            email_free = existing is None or not existing.email_verified
        return {"username": username_free, "email": email_free}
