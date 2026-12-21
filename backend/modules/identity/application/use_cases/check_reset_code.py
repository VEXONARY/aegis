"""Caso de uso: comprobar el código de recuperación sin gastarlo (paso 1 de la app).

Un código incorrecto cuenta como intento: comprobar y cambiar comparten el
mismo límite de intentos.
"""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.messages import INVALID_CODE, INVALID_CODE_DETAIL
from modules.identity.application.one_time_codes import utc_now
from modules.identity.application.ports import Clock
from modules.identity.application.ports import CodeHasher, PasswordResetStore, UserRepository
from modules.identity.application.reset_codes import reset_hash, user_for_code
from shared.domain.errors import InvalidInput


class CheckResetCode:
    def __init__(
        self,
        users: UserRepository,
        resets: PasswordResetStore,
        hasher: CodeHasher,
        clock: Clock,
        log_action: LogAction,
    ):
        self._users = users
        self._resets = resets
        self._hasher = hasher
        self._clock = clock
        self._log_action = log_action

    def execute(self, email: str, code: str) -> int:
        code = (code or "").strip()
        user = user_for_code(self._users, self._hasher, email, code)
        if user is None or not self._resets.check(
            user.id, reset_hash(self._hasher, user.id, code), utc_now(self._clock)
        ):
            self._log_action.execute("password_reset_check", "error", detalle=INVALID_CODE_DETAIL)
            raise InvalidInput(INVALID_CODE)
        self._log_action.execute("password_reset_check", "ok", app_user_id=user.id)
        return user.id
