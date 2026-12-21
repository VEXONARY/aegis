"""Caso de uso: iniciar sesión con correo, contraseña y, si hace falta, 2FA."""

from __future__ import annotations

import logging

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.ports import (
    LoginLockout,
    RefreshSessionStore,
    TokenService,
    UserRepository,
)
from modules.identity.application.results import LoginResult
from modules.identity.application.use_cases.authenticate import Authenticate, lockout_key
from modules.identity.application.use_cases.verify_totp import VerifyTotpCode
from modules.identity.domain.rules import looks_like_email
from shared.domain.errors import Forbidden, InvalidInput, Unauthorized

BAD_CREDENTIALS = "Correo o contraseña incorrectos."


class Login:
    def __init__(
        self,
        users: UserRepository,
        authenticate: Authenticate,
        lockout: LoginLockout,
        verify_totp: VerifyTotpCode,
        sessions: RefreshSessionStore,
        tokens: TokenService,
        audit: LogAction,
    ):
        self._users = users
        self._authenticate = authenticate
        self._lockout = lockout
        self._verify_totp = verify_totp
        self._sessions = sessions
        self._tokens = tokens
        self._audit = audit

    def execute(self, identifier: str, password: str, code: str, ip: str | None) -> LoginResult:
        identifier = (identifier or "").strip()
        if not identifier or not password:
            raise InvalidInput("Escribe tu correo y tu contraseña.")
        if not looks_like_email(identifier):
            raise InvalidInput(
                "Inicia sesión con tu correo electrónico, no con tu nombre de usuario."
            )

        key = lockout_key(self._users, identifier)
        if self._lockout.seconds_left(key, ip) > 0:
            self._audit.execute("app_login", "error", detalle="intento sobre cuenta bloqueada")
            # Respuesta uniforme: no revela si la cuenta existe ni si está bloqueada.
            raise Unauthorized(BAD_CREDENTIALS)

        user = self._authenticate.execute(identifier, password)
        if user is None:
            attempts, locked_now = self._lockout.record_failure(key, ip)
            self._audit.execute("app_login", "error",
                                detalle=f"credenciales incorrectas (fallo #{attempts})")
            if locked_now:
                logging.getLogger("security").warning(
                    "Bloqueo temporal de inicio de sesión por %s min tras varios fallos.",
                    self._lockout.lockout_minutes,
                )
            raise Unauthorized(BAD_CREDENTIALS)

        # La contraseña ya es correcta: indicar que falta confirmar el correo no
        # revela nada a quien no la conoce.
        if not user.email_verified:
            self._audit.execute("app_login", "error", app_user_id=user.id,
                                detalle="correo sin verificar")
            raise Forbidden(
                "Antes de entrar, confirma tu correo con el código que te enviamos.",
                extra={"email_verification_required": True, "email": user.email},
            )

        # 2FA: si la cuenta tiene TOTP activo, el primer paso solo valida la contraseña.
        code = (code or "").strip()
        if user.totp_enabled and not self._verify_totp.execute(user.id, code):
            attempts, locked_now = self._lockout.record_failure(key, ip)
            self._audit.execute(
                "app_login_2fa", "error", app_user_id=user.id,
                detalle=f"código 2FA inválido (fallo #{attempts})",
            )
            if locked_now:
                logging.getLogger("security").warning(
                    "Bloqueo temporal de inicio de sesión por %s min tras fallos de 2FA.",
                    self._lockout.lockout_minutes,
                )
            raise Unauthorized("El código de verificación (2FA) es incorrecto.",
                               extra={"totp_required": True})

        self._lockout.reset(key, ip)
        refresh_token = self._sessions.create(user.id, user.username, user.rol)
        self._audit.execute("app_login", "ok", app_user_id=user.id)
        return LoginResult(user, self._tokens.create_access(user), refresh_token)
