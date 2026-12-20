"""Caso de uso: cambiar la contraseña con el código recibido.

Al cambiarla se cierran todas las sesiones, se quita el bloqueo por intentos
fallidos y se avisa al dueño por correo.
"""

from __future__ import annotations

import logging

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.messages import INVALID_CODE, INVALID_CODE_DETAIL
from modules.identity.application.one_time_codes import utc_now
from modules.identity.application.ports import Clock
from modules.identity.application.ports import (
    CodeHasher,
    EmailTemplates,
    LoginLockout,
    PasswordHasher,
    PasswordResetStore,
    RefreshSessionStore,
    UserRepository,
)
from modules.identity.application.reset_codes import reset_hash, user_for_code
from modules.identity.domain.rules import validate_new_password
from shared.application.ports import EmailSender
from shared.domain.errors import InvalidInput, Unavailable

log = logging.getLogger("security")


class ResetPassword:
    def __init__(
        self,
        users: UserRepository,
        resets: PasswordResetStore,
        code_hasher: CodeHasher,
        password_hasher: PasswordHasher,
        sessions: RefreshSessionStore,
        lockout: LoginLockout,
        sender: EmailSender,
        templates: EmailTemplates,
        clock: Clock,
        log_action: LogAction,
    ):
        self._users = users
        self._resets = resets
        self._code_hasher = code_hasher
        self._password_hasher = password_hasher
        self._sessions = sessions
        self._lockout = lockout
        self._sender = sender
        self._templates = templates
        self._clock = clock
        self._log_action = log_action

    def execute(self, email: str, code: str, new_password: str) -> int:
        """Devuelve el id de la cuenta. Una contraseña nueva no válida lanza
        InvalidInput sin gastar el código."""
        validate_new_password(new_password)
        code = (code or "").strip()
        user = user_for_code(self._users, self._code_hasher, email, code)
        changed = False
        if user is not None:
            password_hash = self._password_hasher.hash(new_password)
            changed = self._resets.reset(
                user.id, reset_hash(self._code_hasher, user.id, code), utc_now(self._clock),
                password_hash,
            )
        if not changed:
            self._log_action.execute("password_reset", "error", detalle=INVALID_CODE_DETAIL)
            raise InvalidInput(INVALID_CODE)
        self._sessions.revoke_user(user.id)
        self._lockout.clear(user.username)
        subject, html, text = self._templates.password_changed(user.username)
        try:
            self._sender.send(user.email, user.username, subject, html, text)
        except Unavailable:
            log.error("No se pudo enviar el aviso de contraseña cambiada.")
        self._log_action.execute("password_reset", "ok", app_user_id=user.id)
        return user.id
