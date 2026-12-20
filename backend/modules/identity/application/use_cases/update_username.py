"""Caso de uso: cambiar el nombre de usuario de una cuenta activa."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.ports import UserRepository
from modules.identity.domain.rules import USERNAME_PATTERN
from shared.domain.errors import Conflict, InvalidInput


class UpdateUsername:
    def __init__(self, users: UserRepository, log_action: LogAction):
        self._users = users
        self._log_action = log_action

    def execute(self, user_id: int, username: str) -> str:
        username = (username or "").strip()
        if not USERNAME_PATTERN.fullmatch(username):
            raise InvalidInput(
                "El nombre debe tener entre 3 y 32 caracteres: letras, números, punto, guion o guion bajo."
            )
        user = self._users.get_by_id(user_id)
        if user is None or not user.activo:
            raise InvalidInput("No encontramos una cuenta activa para actualizar.")
        if user.username.lower() == username.lower():
            return user.username
        if self._users.username_taken(username):
            raise Conflict("Ese nombre de usuario ya está en uso. Prueba con otro.")
        self._users.update_username(user_id, username)
        self._log_action.execute("profile_username_update", "ok", app_user_id=user_id)
        return username
