"""Raíz de composición: construye adaptadores y casos de uso una sola vez."""

from __future__ import annotations

import threading
from functools import cached_property

from application.audit.list_audit import ListAudit
from application.audit.log_action import LogAction
from application.identity.authenticate import Authenticate
from application.identity.encrypt_legacy_totp import EncryptLegacyTotp
from application.identity.get_me import GetMe
from application.identity.login import Login
from application.identity.logout import Logout
from application.identity.refresh_session import RefreshSession
from application.identity.totp_confirm import TotpConfirm
from application.identity.totp_disable import TotpDisable
from application.identity.totp_setup import TotpSetup
from application.identity.verify_totp import VerifyTotpCode
from application.ports.audit import AuditRepository
from application.ports.clock import Clock
from application.ports.identity import (
    AccessBlacklist,
    Cipher,
    LoginLockout,
    PasswordHasher,
    RefreshSessionStore,
    TokenService,
    TotpService,
    UserRepository,
)
from infrastructure.clock import SystemClock
from infrastructure.persistence.postgres.audit_repository import PostgresAuditRepository
from infrastructure.persistence.postgres.refresh_sessions_repository import (
    PostgresRefreshSessionRepository,
)
from infrastructure.persistence.postgres.token_revocations_repository import (
    PostgresTokenRevocationRepository,
)
from infrastructure.persistence.postgres.users_repository import PostgresUserRepository
from infrastructure.security.jwt import JwtTokenService
from infrastructure.security.login_lockout import InMemoryLoginLockout
from infrastructure.security.passwords import Pbkdf2PasswordHasher
from infrastructure.security.totp import FernetTotpCipher, PyotpTotpService


class Container:
    def __init__(self) -> None:
        # Los adaptadores con estado en memoria se crean aquí y no de forma
        # perezosa: `cached_property` no tiene cerrojo y dos hilos podrían
        # crear dos instancias (dos fuentes de estado).
        self.clock: Clock = SystemClock()
        self.login_lockout: LoginLockout = InMemoryLoginLockout(self.clock)
        self.access_blacklist: AccessBlacklist = PostgresTokenRevocationRepository()

    # --- Auditoría ---
    @cached_property
    def audit_repository(self) -> AuditRepository:
        return PostgresAuditRepository()

    @cached_property
    def log_action(self) -> LogAction:
        return LogAction(self.audit_repository)

    @cached_property
    def list_audit(self) -> ListAudit:
        return ListAudit(self.audit_repository)

    # --- Identidad ---
    @cached_property
    def users(self) -> UserRepository:
        return PostgresUserRepository()

    @cached_property
    def password_hasher(self) -> PasswordHasher:
        return Pbkdf2PasswordHasher()

    @cached_property
    def tokens(self) -> TokenService:
        return JwtTokenService()

    @cached_property
    def refresh_sessions(self) -> RefreshSessionStore:
        return PostgresRefreshSessionRepository()

    @cached_property
    def totp(self) -> TotpService:
        return PyotpTotpService()

    @cached_property
    def totp_cipher(self) -> Cipher:
        return FernetTotpCipher()

    @cached_property
    def authenticate(self) -> Authenticate:
        return Authenticate(self.users, self.password_hasher)

    @cached_property
    def verify_totp(self) -> VerifyTotpCode:
        return VerifyTotpCode(self.users, self.totp_cipher, self.totp)

    @cached_property
    def login(self) -> Login:
        return Login(
            self.users,
            self.authenticate,
            self.login_lockout,
            self.verify_totp,
            self.refresh_sessions,
            self.log_action,
        )

    @cached_property
    def refresh_session(self) -> RefreshSession:
        return RefreshSession(self.refresh_sessions, self.users)

    @cached_property
    def logout(self) -> Logout:
        return Logout(self.refresh_sessions, self.tokens, self.access_blacklist)

    @cached_property
    def get_me(self) -> GetMe:
        return GetMe(self.users)

    @cached_property
    def totp_setup(self) -> TotpSetup:
        return TotpSetup(self.users, self.totp_cipher, self.totp, self.log_action)

    @cached_property
    def totp_confirm(self) -> TotpConfirm:
        return TotpConfirm(self.users, self.totp_cipher, self.totp, self.refresh_sessions,
                           self.log_action)

    @cached_property
    def totp_disable(self) -> TotpDisable:
        return TotpDisable(self.users, self.totp_cipher, self.totp, self.log_action)

    @cached_property
    def encrypt_legacy_totp(self) -> EncryptLegacyTotp:
        return EncryptLegacyTotp(self.users, self.totp_cipher)


_container: Container | None = None
_container_lock = threading.Lock()


def get_container() -> Container:
    """Instancia única, creada al primer uso (también con peticiones concurrentes)."""
    global _container
    if _container is None:
        with _container_lock:
            if _container is None:
                _container = Container()
    return _container


def reset_container() -> None:
    """Descarta la instancia (las pruebas parten de estado limpio)."""
    global _container
    with _container_lock:
        _container = None
