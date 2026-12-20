"""IdentityModule: cuentas de usuario, sesiones, verificación de correo,
recuperación de contraseña y 2FA (TOTP).

imports:     SharedModule (email_sender), AuditModule (log_action)
providers:   repositorios PostgreSQL de usuarios, sesiones, códigos y
             recuperaciones; hasher de contraseñas, TOTP, plantillas de
             correo y EmailVerificationCodes (colaborador interno)
exports:     los casos de uso de /api/auth; resolve_session (lo usa
             get_current_user); tokens (el controller emite el access token);
             users (pruebas); encrypt_legacy_totp (arranque);
             purge_identity y purge_sessions (purga de retención de backups);
             authenticate, verify_totp y login_lockout (también los usan las
             pruebas: el bloqueo de login vive en memoria en esta instancia)
controller:  presentation/controller.py (/api/auth)

El estado en memoria (intentos de login y avisos de registro) se crea aquí,
una sola vez por instancia del módulo.
"""

from __future__ import annotations

from modules.audit.audit_module import AuditModule
from modules.identity.application.ports import (
    AccessBlacklist,
    Cipher,
    Clock,
    CodeHasher,
    EmailCodeStore,
    EmailTemplates,
    LoginLockout,
    PasswordHasher,
    PasswordResetStore,
    RefreshSessionStore,
    TokenService,
    TotpService,
    UserRepository,
)
from modules.identity.application.use_cases.authenticate import Authenticate
from modules.identity.application.use_cases.check_reset_code import CheckResetCode
from modules.identity.application.use_cases.encrypt_legacy_totp import EncryptLegacyTotp
from modules.identity.application.use_cases.get_me import GetMe
from modules.identity.application.use_cases.login import Login
from modules.identity.application.use_cases.logout import Logout
from modules.identity.application.use_cases.purge_identity import PurgeIdentity
from modules.identity.application.use_cases.purge_sessions import PurgeSessions
from modules.identity.application.use_cases.refresh_session import RefreshSession
from modules.identity.application.use_cases.register import NoticeCooldown, Register
from modules.identity.application.use_cases.request_password_reset import RequestPasswordReset
from modules.identity.application.use_cases.resend_code import ResendCode
from modules.identity.application.use_cases.reset_password import ResetPassword
from modules.identity.application.use_cases.resolve_session import ResolveSession
from modules.identity.application.use_cases.totp_confirm import TotpConfirm
from modules.identity.application.use_cases.totp_disable import TotpDisable
from modules.identity.application.use_cases.totp_setup import TotpSetup
from modules.identity.application.use_cases.verify_email import VerifyEmail
from modules.identity.application.use_cases.verify_totp import VerifyTotpCode
from modules.identity.application.verification_codes import EmailVerificationCodes
from modules.identity.infrastructure.clock import SystemClock
from modules.identity.infrastructure.code_hasher import HmacCodeHasher
from modules.identity.infrastructure.email_codes_repository import PostgresEmailCodeRepository
from modules.identity.infrastructure.email_templates import AegisEmailTemplates
from modules.identity.infrastructure.jwt import JwtTokenService
from modules.identity.infrastructure.login_lockout import InMemoryLoginLockout
from modules.identity.infrastructure.password_resets_repository import (
    PostgresPasswordResetRepository,
)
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
from shared.infrastructure.config import settings
from shared.shared_module import SharedModule


class IdentityModule:
    def __init__(self, shared: SharedModule, audit: AuditModule) -> None:
        log_action = audit.log_action
        sender = shared.email_sender
        code_ttl = settings().email_code_ttl_minutes

        # --- providers ---
        clock: Clock = SystemClock()
        self.users: UserRepository = PostgresUserRepository()
        password_hasher: PasswordHasher = Pbkdf2PasswordHasher()
        self.tokens: TokenService = JwtTokenService()
        refresh_sessions: RefreshSessionStore = PostgresRefreshSessionRepository()
        access_blacklist: AccessBlacklist = PostgresTokenRevocationRepository()
        self.login_lockout: LoginLockout = InMemoryLoginLockout(clock)
        owner_notices = NoticeCooldown(clock)
        totp: TotpService = PyotpTotpService()
        totp_cipher: Cipher = FernetTotpCipher()
        templates: EmailTemplates = AegisEmailTemplates()
        code_hasher: CodeHasher = HmacCodeHasher()
        email_codes: EmailCodeStore = PostgresEmailCodeRepository()
        password_resets: PasswordResetStore = PostgresPasswordResetRepository()
        verification = EmailVerificationCodes(
            email_codes, self.users, code_hasher, sender, templates, clock, code_ttl
        )

        # --- sesión y 2FA ---
        self.authenticate = Authenticate(self.users, password_hasher)
        self.verify_totp = VerifyTotpCode(self.users, totp_cipher, totp)
        self.login = Login(self.users, self.authenticate, self.login_lockout, self.verify_totp,
                           refresh_sessions, log_action)
        self.refresh_session = RefreshSession(refresh_sessions, self.users)
        self.logout = Logout(refresh_sessions, self.tokens, access_blacklist)
        self.resolve_session = ResolveSession(self.tokens, access_blacklist, self.users)
        self.get_me = GetMe(self.users)
        self.totp_setup = TotpSetup(self.users, totp_cipher, totp, log_action)
        self.totp_confirm = TotpConfirm(self.users, totp_cipher, totp, refresh_sessions,
                                        log_action)
        self.totp_disable = TotpDisable(self.users, totp_cipher, totp, log_action)
        self.encrypt_legacy_totp = EncryptLegacyTotp(self.users, totp_cipher)

        # --- registro y verificación de correo ---
        self.register = Register(self.users, password_hasher, verification, sender,
                                 templates, owner_notices, log_action)
        self.verify_email = VerifyEmail(verification, log_action)
        self.resend_code = ResendCode(verification, log_action)

        # --- recuperación de contraseña ---
        self.request_password_reset = RequestPasswordReset(
            self.users, password_resets, code_hasher, sender, templates, clock, code_ttl,
            log_action,
        )
        self.check_reset_code = CheckResetCode(self.users, password_resets, code_hasher, clock,
                                               log_action)
        self.reset_password = ResetPassword(
            self.users, password_resets, code_hasher, password_hasher,
            refresh_sessions, self.login_lockout, sender, templates, clock, log_action,
        )
        self.purge_identity = PurgeIdentity(password_resets, clock)
        self.purge_sessions = PurgeSessions(refresh_sessions)

        self.router = controller.router
