"""Caso de uso: cambiar la contraseña desde una sesión autenticada."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.ports import LoginLockout, PasswordHasher, RefreshSessionStore, UserRepository
from modules.identity.domain.rules import MAX_PASSWORD_LENGTH, validate_new_password
from shared.domain.errors import InvalidInput


class ChangePassword:
    def __init__(self, users: UserRepository, hasher: PasswordHasher,
                 sessions: RefreshSessionStore, lockout: LoginLockout, log_action: LogAction):
        self._users = users
        self._hasher = hasher
        self._sessions = sessions
        self._lockout = lockout
        self._log_action = log_action

    def execute(self, user_id: int, current_password: str, new_password: str) -> None:
        user = self._users.get_by_id(user_id)
        if user is None or not user.activo:
            raise InvalidInput("No encontramos una cuenta activa.")
        if not current_password or len(current_password) > MAX_PASSWORD_LENGTH \
                or not self._hasher.verify(current_password, user.password_hash):
            raise InvalidInput("La contraseña actual no es correcta.")
        validate_new_password(new_password)
        if self._hasher.verify(new_password, user.password_hash):
            raise InvalidInput("Elige una contraseña distinta a la actual.")
        self._users.set_password_hash(user_id, self._hasher.hash(new_password))
        self._sessions.revoke_user(user_id)
        self._lockout.clear(user.username)
        self._log_action.execute("password_change", "ok", app_user_id=user_id)
