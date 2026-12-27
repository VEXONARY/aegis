"""IdentityModule: usuarios, sesiones, contraseñas y 2FA (TOTP).

Las cuentas se provisionan localmente con ``admin_cli.py``. No hay registro
público ni flujos de autenticación que dependan de correo electrónico.
"""

from __future__ import annotations

from modules.audit.audit_module import AuditModule
from modules.identity.application.ports import (
    AccessBlacklist,
    Cipher,
    LoginLockout,
    PasswordHasher,
    RefreshSessionStore,
    TokenService,
    TotpService,
    UserRepository,
)
from modules.identity.application.use_cases.authenticate import Authenticate
from modules.identity.application.use_cases.change_password import ChangePassword
from modules.identity.application.use_cases.encrypt_legacy_totp import EncryptLegacyTotp
from modules.identity.application.use_cases.get_me import GetMe
from modules.identity.application.use_cases.login import Login
from modules.identity.application.use_cases.logout import Logout
from modules.identity.application.use_cases.purge_sessions import PurgeSessions
from modules.identity.application.use_cases.refresh_session import RefreshSession
from modules.identity.application.use_cases.resolve_session import ResolveSession
from modules.identity.application.use_cases.totp_confirm import TotpConfirm
from modules.identity.application.use_cases.totp_disable import TotpDisable
from modules.identity.application.use_cases.totp_setup import TotpSetup
from modules.identity.application.use_cases.update_username import UpdateUsername
from modules.identity.application.use_cases.verify_totp import VerifyTotpCode
from modules.identity.infrastructure.clock import SystemClock
from modules.identity.infrastructure.jwt import JwtTokenService
from modules.identity.infrastructure.login_lockout import InMemoryLoginLockout
from modules.identity.infrastructure.passwords import Pbkdf2PasswordHasher
from modules.identity.infrastructure.refresh_sessions_repository import (
    PostgresRefreshSessionRepository,
)
from modules.identity.infrastructure.token_revocations_repository import (
    PostgresTokenRevocationRepository,
)
from modules.identity.infrastructure.totp import FernetTotpCipher, PyotpTotpService
from modules.identity.infrastructure.users_repository import PostgresUserRepository
from modules.identity.presentation import controller


class IdentityModule:
    def __init__(self, audit: AuditModule) -> None:
        log_action = audit.log_action

        users: UserRepository = PostgresUserRepository()
        password_hasher: PasswordHasher = Pbkdf2PasswordHasher()
        tokens: TokenService = JwtTokenService()
        refresh_sessions: RefreshSessionStore = PostgresRefreshSessionRepository()
        access_blacklist: AccessBlacklist = PostgresTokenRevocationRepository()
        clock = SystemClock()
        self.login_lockout: LoginLockout = InMemoryLoginLockout(clock)
        totp: TotpService = PyotpTotpService()
        totp_cipher: Cipher = FernetTotpCipher()

        self.authenticate = Authenticate(users, password_hasher)
        self.verify_totp = VerifyTotpCode(users, totp_cipher, totp)
        self.login = Login(users, self.authenticate, self.login_lockout, self.verify_totp,
                           refresh_sessions, tokens, log_action)
        self.refresh_session = RefreshSession(refresh_sessions, users, tokens)
        self.logout = Logout(refresh_sessions, tokens, access_blacklist)
        self.resolve_session = ResolveSession(tokens, access_blacklist, users)
        self.get_me = GetMe(users)
        self.update_username = UpdateUsername(users, log_action)
        self.change_password = ChangePassword(users, password_hasher, refresh_sessions,
                                              self.login_lockout, log_action)
        self.totp_setup = TotpSetup(users, totp_cipher, totp, log_action)
        self.totp_confirm = TotpConfirm(users, totp_cipher, totp, refresh_sessions,
                                        log_action)
        self.totp_disable = TotpDisable(users, totp_cipher, totp, log_action)
        self.encrypt_legacy_totp = EncryptLegacyTotp(users, totp_cipher)
        self.purge_sessions = PurgeSessions(refresh_sessions)

        self.router = controller.router
