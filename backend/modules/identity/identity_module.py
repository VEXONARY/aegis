"""IdentityModule: cuentas de usuario, sesiones, verificación de correo,
recuperación de contraseña y 2FA (TOTP).

imports:     SharedModule (email_sender), AuditModule (log_action)
providers:   repositorios PostgreSQL de usuarios, sesiones, códigos y
             recuperaciones; hasher de contraseñas, TOTP, plantillas de
             correo y EmailVerificationCodes (colaborador interno)
exports:     los casos de uso de /api/auth; resolve_session (lo usa
             get_current_user); encrypt_legacy_totp (arranque);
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
from modules.identity.application.use_cases.check_availability import CheckAvailability
from modules.identity.application.use_cases.check_reset_code import CheckResetCode
from modules.identity.application.use_cases.change_password import ChangePassword
from modules.identity.application.use_cases.encrypt_legacy_totp import EncryptLegacyTotp
from modules.identity.application.use_cases.get_me import GetMe
from modules.identity.application.use_cases.login import Login
from modules.identity.application.use_cases.logout import Logout
from modules.identity.application.use_cases.purge_identity import PurgeIdentity
from modules.identity.application.use_cases.purge_sessions import PurgeSessions
from modules.identity.application.use_cases.refresh_session import RefreshSession
from modules.identity.application.use_cases.register import Register
from modules.identity.application.use_cases.request_password_reset import RequestPasswordReset
from modules.identity.application.use_cases.resend_code import ResendCode
from modules.identity.application.use_cases.reset_password import ResetPassword
from modules.identity.application.use_cases.resolve_session import ResolveSession
from modules.identity.application.use_cases.totp_confirm import TotpConfirm
from modules.identity.application.use_cases.totp_disable import TotpDisable
from modules.identity.application.use_cases.totp_setup import TotpSetup
from modules.identity.application.use_cases.update_username import UpdateUsername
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
        users: UserRepository = PostgresUserRepository()
        password_hasher: PasswordHasher = Pbkdf2PasswordHasher()
        tokens: TokenService = JwtTokenService()
        refresh_sessions: RefreshSessionStore = PostgresRefreshSessionRepository()
        access_blacklist: AccessBlacklist = PostgresTokenRevocationRepository()
        # Público: el bloqueo vive en memoria en esta instancia y las pruebas lo leen.
        self.login_lockout: LoginLockout = InMemoryLoginLockout(clock)
        totp: TotpService = PyotpTotpService()
        totp_cipher: Cipher = FernetTotpCipher()
        templates: EmailTemplates = AegisEmailTemplates()
        code_hasher: CodeHasher = HmacCodeHasher()
        email_codes: EmailCodeStore = PostgresEmailCodeRepository()
        password_resets: PasswordResetStore = PostgresPasswordResetRepository()
        verification = EmailVerificationCodes(
            email_codes, users, code_hasher, sender, templates, clock, code_ttl
        )

        # --- exports ---
        # Sesión y 2FA.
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

        # Registro y verificación de correo.
        self.register = Register(users, password_hasher, verification, sender, log_action)
        self.check_availability = CheckAvailability(users)
        self.verify_email = VerifyEmail(verification, log_action)
        self.resend_code = ResendCode(verification, log_action)

        # Recuperación de contraseña.
        self.request_password_reset = RequestPasswordReset(
            users, password_resets, code_hasher, sender, templates, clock, code_ttl,
            log_action,
        )
        self.check_reset_code = CheckResetCode(users, password_resets, code_hasher, clock,
                                               log_action)
        self.reset_password = ResetPassword(
            users, password_resets, code_hasher, password_hasher,
            refresh_sessions, self.login_lockout, sender, templates, clock, log_action,
        )
        # Purga de retención (la usa el módulo backups).
        self.purge_identity = PurgeIdentity(password_resets, clock)
        self.purge_sessions = PurgeSessions(refresh_sessions)

        # --- controller ---
        self.router = controller.router
