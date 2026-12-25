"""Casos de uso de identidad con dobles en memoria."""

from __future__ import annotations

import dataclasses
import logging

import pytest

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.use_cases.authenticate import Authenticate
from modules.identity.application.use_cases.check_reset_code import CheckResetCode
from modules.identity.application.verification_codes import EmailVerificationCodes
from modules.identity.application.use_cases.encrypt_legacy_totp import EncryptLegacyTotp
from modules.identity.application.use_cases.login import Login
from modules.identity.application.use_cases.logout import Logout
from modules.identity.application.use_cases.refresh_session import RefreshSession
from modules.identity.application.use_cases.check_availability import CheckAvailability
from modules.identity.application.use_cases.register import Register
from modules.identity.application.use_cases.request_password_reset import RequestPasswordReset
from modules.identity.application.use_cases.resend_code import ResendCode
from modules.identity.application.use_cases.reset_password import ResetPassword
from modules.identity.application.use_cases.resolve_session import ResolveSession
from modules.identity.application.use_cases.totp_confirm import TotpConfirm
from modules.identity.application.use_cases.totp_disable import TotpDisable
from modules.identity.application.use_cases.totp_setup import TotpSetup
from modules.identity.application.use_cases.verify_email import VerifyEmail
from modules.identity.application.use_cases.verify_totp import VerifyTotpCode
from modules.identity.application.use_cases.update_username import UpdateUsername
from shared.application.ports import EMAIL_UNAVAILABLE
from modules.identity.domain.codes import ResetRequestCounter, count_reset_request
from modules.identity.domain.entities import AppUser, Session
from shared.domain.errors import (
    Conflict,
    Forbidden,
    InvalidInput,
    RateLimited,
    Unauthorized,
    Unavailable,
)


class FakeAuditRepository:
    def __init__(self):
        self.entries: list[tuple] = []

    def add(self, accion, resultado, app_user_id, project_id, detalle) -> None:
        self.entries.append((accion, resultado, app_user_id, detalle))


class FakeUsers:
    def __init__(self, *users: AppUser):
        self.by_id = {u.id: u for u in users}

    def get_by_id(self, user_id):
        return self.by_id.get(user_id)

    def find_by_email(self, email):
        return next((u for u in self.by_id.values()
                     if (u.email or "").lower() == email.lower()), None)

    def find_by_username(self, username):
        return next((u for u in self.by_id.values()
                     if u.username.lower() == username.lower()), None)

    def set_password_hash(self, user_id, password_hash):
        self.by_id[user_id] = dataclasses.replace(self.by_id[user_id], password_hash=password_hash)

    def set_totp_pending(self, user_id, sealed):
        self.by_id[user_id] = dataclasses.replace(self.by_id[user_id], totp_pending_secret=sealed)

    def enable_totp(self, user_id, sealed):
        self.by_id[user_id] = dataclasses.replace(
            self.by_id[user_id], totp_secret=sealed, totp_pending_secret=None, totp_enabled=True)

    def disable_totp(self, user_id):
        self.by_id[user_id] = dataclasses.replace(
            self.by_id[user_id], totp_secret=None, totp_enabled=False)

    def stored_totp_secrets(self):
        return [(u.id, u.totp_secret, u.totp_pending_secret) for u in self.by_id.values()
                if u.totp_secret or u.totp_pending_secret]

    def update_totp_secrets(self, user_id, updates):
        self.by_id[user_id] = dataclasses.replace(self.by_id[user_id], **updates)

    def username_taken(self, username):
        return any(u.username.lower() == username.strip().lower() for u in self.by_id.values())

    def update_username(self, user_id, username):
        self.by_id[user_id] = dataclasses.replace(self.by_id[user_id], username=username)

    def add(self, username, password_hash, rol, email, phone, email_verified):
        user_id = max(self.by_id, default=0) + 1
        self.by_id[user_id] = _user(
            id=user_id, username=username, rol=rol, email=email, phone=phone,
            email_verified=email_verified, password_hash=password_hash)
        return user_id

    def delete_unverified(self, user_id):
        if user_id in self.by_id and not self.by_id[user_id].email_verified:
            del self.by_id[user_id]


class FakeHasher:
    """La contraseña «buena» se guarda como `hash:<contraseña>`."""

    def hash(self, password):
        return f"hash:{password}"

    def verify(self, password, stored):
        return stored == f"hash:{password}"

    def needs_rehash(self, stored):
        return False


class FakeLockout:
    lockout_minutes = 15

    def __init__(self, locked_seconds=0, lock_at=8):
        self.locked_seconds = locked_seconds
        self.lock_at = lock_at
        self.failures: dict[tuple, int] = {}
        self.resets: list[tuple] = []

    def seconds_left(self, key, ip):
        return self.locked_seconds

    def record_failure(self, key, ip):
        attempts = self.failures.get((key, ip), 0) + 1
        self.failures[(key, ip)] = attempts
        return attempts, attempts == self.lock_at

    def reset(self, key, ip):
        self.failures.pop((key, ip), None)
        self.resets.append((key, ip))

    def clear(self, key):
        for k in [k for k in self.failures if k[0] == key]:
            del self.failures[k]


class FakeSessions:
    def __init__(self):
        self.created: list[tuple] = []
        self.revoked_users: list[int] = []

    def create(self, user_id, username, rol):
        self.created.append((user_id, username, rol))
        return f"refresh-{len(self.created)}"

    def validate_and_rotate(self, token):
        return None

    def revoke(self, token):
        pass

    def revoke_user(self, user_id):
        self.revoked_users.append(user_id)
        return 1

    def purge_expired(self):
        return 0


class FakeCipher:
    def seal(self, secret):
        return f"sealed:{secret}"

    def open(self, stored):
        if not stored:
            return None
        return stored.removeprefix("sealed:")

    def is_sealed(self, stored):
        return stored.startswith("sealed:")


class FakeTotp:
    """El código válido para un secreto es `ok-<secreto>`."""

    def new_secret(self):
        return "NUEVO"

    def provisioning_uri(self, secret, name):
        return f"otpauth://{name}/{secret}"

    def verify(self, secret, code):
        return code == f"ok-{secret}"


def _user(**changes) -> AppUser:
    base = AppUser(
        id=1, username="ana", rol="admin", activo=True, email="ana@ejemplo.com",
        phone=None, email_verified=True, totp_enabled=False, created_at="2026-12-19",
        password_hash="hash:Clave-Correcta-1", totp_secret=None, totp_pending_secret=None,
    )
    return dataclasses.replace(base, **changes)


def _login(users, lockout=None, sessions=None, audit=None):
    lockout = lockout or FakeLockout()
    sessions = sessions or FakeSessions()
    audit = audit or FakeAuditRepository()
    cipher, totp = FakeCipher(), FakeTotp()
    case = Login(
        users,
        Authenticate(users, FakeHasher()),
        lockout,
        VerifyTotpCode(users, cipher, totp),
        sessions,
        FakeTokens({}),
        LogAction(audit),
    )
    return case, lockout, sessions, audit


def test_login_bloqueado_responde_credenciales_incorrectas():
    users = FakeUsers(_user())
    case, lockout, sessions, audit = _login(users, lockout=FakeLockout(locked_seconds=60))

    with pytest.raises(Unauthorized) as exc:
        case.execute("ana@ejemplo.com", "Clave-Correcta-1", "", "1.1.1.1")

    assert exc.value.message == "Usuario o contraseña incorrectos."
    assert exc.value.extra == {}
    assert audit.entries == [("app_login", "error", None, "intento sobre cuenta bloqueada")]
    assert sessions.created == []


def test_login_2fa_malo_suma_fallo_y_pide_totp(caplog):
    users = FakeUsers(_user(totp_enabled=True, totp_secret="sealed:S3"))
    case, lockout, sessions, audit = _login(users, lockout=FakeLockout(lock_at=1))

    with caplog.at_level(logging.WARNING, logger="security"):
        with pytest.raises(Unauthorized) as exc:
            case.execute("ana@ejemplo.com", "Clave-Correcta-1", "000000", "1.1.1.1")

    assert exc.value.message == "El código de verificación (2FA) es incorrecto."
    assert exc.value.extra == {"totp_required": True}
    assert lockout.failures == {("ana", "1.1.1.1"): 1}
    assert audit.entries == [("app_login_2fa", "error", 1, "código 2FA inválido (fallo #1)")]
    assert [r.getMessage() for r in caplog.records] == [
        "Bloqueo temporal de inicio de sesión por 15 min tras fallos de 2FA."
    ]
    assert sessions.created == []


@pytest.mark.parametrize("identifier", ["ANA@ejemplo.com", "ANA"])
def test_login_cuenta_sin_verificar_da_forbidden_con_email(identifier):
    users = FakeUsers(_user(email_verified=False))
    case, lockout, sessions, audit = _login(users)

    with pytest.raises(Forbidden) as exc:
        case.execute(identifier, "Clave-Correcta-1", "", None)

    assert exc.value.message == "Antes de entrar, confirma tu correo con el código que te enviamos."
    assert exc.value.extra == {"email_verification_required": True, "email": "ana@ejemplo.com"}
    assert audit.entries == [("app_login", "error", 1, "correo sin verificar")]
    assert lockout.failures == {}


def test_login_ok_resetea_fallos_y_crea_sesion():
    users = FakeUsers(_user(totp_enabled=True, totp_secret="sealed:S3"))
    lockout = FakeLockout()
    lockout.failures[("ana", "1.1.1.1")] = 3
    case, lockout, sessions, audit = _login(users, lockout=lockout)

    result = case.execute("ana@ejemplo.com", "Clave-Correcta-1", " ok-S3 ", "1.1.1.1")

    assert result.user.id == 1
    assert result.refresh_token == "refresh-1"
    assert result.access_token == "access"
    assert sessions.created == [(1, "ana", "admin")]
    assert lockout.resets == [("ana", "1.1.1.1")]
    assert lockout.failures == {}
    assert audit.entries == [("app_login", "ok", 1, None)]


def test_login_acepta_nombre_de_usuario_sin_distinguir_mayusculas():
    users = FakeUsers(_user())
    case, lockout, sessions, audit = _login(users)

    result = case.execute("ANA", "Clave-Correcta-1", "", "1.1.1.1")

    assert result.user.username == "ana"
    assert sessions.created == [(1, "ana", "admin")]
    assert lockout.resets == [("ana", "1.1.1.1")]
    assert audit.entries == [("app_login", "ok", 1, None)]


def test_login_contrasena_mala_suma_fallo_con_la_clave_del_usuario(caplog):
    users = FakeUsers(_user())
    case, lockout, sessions, audit = _login(users)

    with pytest.raises(Unauthorized) as exc:
        case.execute("Ana@Ejemplo.com", "mala", "", "1.1.1.1")

    assert exc.value.message == "Usuario o contraseña incorrectos."
    assert lockout.failures == {("ana", "1.1.1.1"): 1}
    assert audit.entries == [("app_login", "error", None, "credenciales incorrectas (fallo #1)")]


def test_totp_setup_guarda_secreto_pendiente_sin_tocar_el_activo():
    users = FakeUsers(_user())
    audit = FakeAuditRepository()

    result = TotpSetup(users, FakeCipher(), FakeTotp(), LogAction(audit)).execute(1, None)

    assert result == {"secret": "NUEVO", "otpauth_url": "otpauth://ana/NUEVO"}
    assert users.by_id[1].totp_pending_secret == "sealed:NUEVO"
    assert users.by_id[1].totp_enabled is False
    assert audit.entries == [("totp_setup", "ok", 1, None)]


def test_totp_setup_con_2fa_activo_exige_el_codigo_actual():
    users = FakeUsers(_user(totp_enabled=True, totp_secret="sealed:S3"))
    audit = FakeAuditRepository()

    with pytest.raises(InvalidInput) as exc:
        TotpSetup(users, FakeCipher(), FakeTotp(), LogAction(audit)).execute(1, "000000")

    assert exc.value.message == "El código TOTP actual es incorrecto o ha caducado."
    assert users.by_id[1].totp_pending_secret is None
    assert audit.entries == []


def test_totp_confirm_activa_y_revoca_sesiones():
    users = FakeUsers(_user(totp_pending_secret="sealed:P1"))
    sessions, audit = FakeSessions(), FakeAuditRepository()

    TotpConfirm(users, FakeCipher(), FakeTotp(), sessions, LogAction(audit)).execute(1, "ok-P1")

    user = users.by_id[1]
    assert (user.totp_enabled, user.totp_secret, user.totp_pending_secret) == (
        True, "sealed:P1", None)
    assert sessions.revoked_users == [1]
    assert audit.entries == [("totp_confirm", "ok", 1, None)]


def test_totp_confirm_sin_pendiente_audita_el_error():
    users = FakeUsers(_user())
    sessions, audit = FakeSessions(), FakeAuditRepository()

    with pytest.raises(InvalidInput) as exc:
        TotpConfirm(users, FakeCipher(), FakeTotp(), sessions, LogAction(audit)).execute(1, "x")

    msg = "No hay un secreto TOTP pendiente de confirmar."
    assert exc.value.message == msg
    assert audit.entries == [("totp_confirm", "error", 1, msg)]
    assert sessions.revoked_users == []


def test_totp_disable_con_codigo_valido():
    users = FakeUsers(_user(totp_enabled=True, totp_secret="sealed:S3"))
    audit = FakeAuditRepository()

    TotpDisable(users, FakeCipher(), FakeTotp(), LogAction(audit)).execute(1, "ok-S3")

    assert (users.by_id[1].totp_enabled, users.by_id[1].totp_secret) == (False, None)
    assert audit.entries == [("totp_disable", "ok", 1, None)]


def test_totp_disable_ya_desactivado_audita_el_error():
    users = FakeUsers(_user())
    audit = FakeAuditRepository()

    with pytest.raises(InvalidInput):
        TotpDisable(users, FakeCipher(), FakeTotp(), LogAction(audit)).execute(1, "ok-S3")

    assert audit.entries == [
        ("totp_disable", "error", 1, "El 2FA ya está desactivado para este usuario.")]


def test_encrypt_legacy_totp_cifra_solo_lo_que_esta_en_claro():
    users = FakeUsers(
        _user(id=1, totp_secret="PLANO", totp_pending_secret="sealed:YA"),
        _user(id=2, username="bea", email="bea@ejemplo.com", totp_secret="sealed:OK"),
    )

    assert EncryptLegacyTotp(users, FakeCipher()).execute() == 1
    assert users.by_id[1].totp_secret == "sealed:PLANO"
    assert users.by_id[1].totp_pending_secret == "sealed:YA"
    assert EncryptLegacyTotp(users, FakeCipher()).execute() == 0


# --- Sesiones: renovación y cierre ---

class RotatingSessions(FakeSessions):
    def __init__(self, session: Session):
        super().__init__()
        self.session = session
        self.revoked: list[str] = []

    def validate_and_rotate(self, token):
        return ("refresh-nuevo", self.session) if token == "refresh-viejo" else None

    def revoke(self, token):
        self.revoked.append(token)


class FakeTokens:
    def __init__(self, claims):
        self.claims = claims

    def create_access(self, user):
        return "access"

    def decode(self, token):
        return self.claims if token == "access-valido" else None


class FakeBlacklist:
    def __init__(self):
        self.revoked: list[tuple] = []

    def revoke(self, jti, exp):
        self.revoked.append((jti, exp))

    def is_revoked(self, jti):
        return any(j == jti for j, _ in self.revoked)


@pytest.mark.parametrize("users", [FakeUsers(_user(activo=False)), FakeUsers()],
                         ids=["inactivo", "borrado"])
def test_refresh_con_usuario_inactivo_o_borrado_revoca_el_token_nuevo(users):
    sessions = RotatingSessions(Session(1, "ana", "admin"))

    with pytest.raises(Unauthorized) as exc:
        RefreshSession(sessions, users, FakeTokens({})).execute("refresh-viejo")

    assert exc.value.message == "Sesión expirada."
    assert sessions.revoked == ["refresh-nuevo"]


def test_refresh_con_usuario_activo_entrega_el_token_rotado():
    sessions = RotatingSessions(Session(1, "ana", "admin"))

    result = RefreshSession(sessions, FakeUsers(_user()), FakeTokens({})).execute("refresh-viejo")

    assert (result.user.id, result.access_token, result.refresh_token) == (1, "access", "refresh-nuevo")
    assert sessions.revoked == []


def test_logout_solo_bloquea_el_jti_si_el_access_token_decodifica():
    sessions = RotatingSessions(Session(1, "ana", "admin"))
    blacklist = FakeBlacklist()
    case = Logout(sessions, FakeTokens({"jti": "J1", "exp": 99}), blacklist)

    case.execute("access-roto", "refresh-1")
    case.execute(None, None)
    assert blacklist.revoked == []
    assert sessions.revoked == ["refresh-1"]

    case.execute("access-valido", None)
    assert blacklist.revoked == [("J1", 99)]


# --- Resolución de la sesión (Bearer) ---

def test_resolve_session_devuelve_el_usuario_con_datos_de_la_base():
    users = FakeUsers(_user(username="ana-nueva", rol="viewer"))
    case = ResolveSession(FakeTokens({"sub": "1", "jti": "J1"}), FakeBlacklist(), users)

    assert case.execute("access-valido") == {"id": 1, "username": "ana-nueva", "rol": "viewer"}


def test_resolve_session_rechaza_token_que_no_decodifica():
    case = ResolveSession(FakeTokens({"sub": "1", "jti": "J1"}), FakeBlacklist(), FakeUsers(_user()))

    with pytest.raises(Unauthorized) as exc:
        case.execute("access-roto")
    assert exc.value.message == "Tu sesión no es válida. Vuelve a iniciar sesión."


def test_resolve_session_rechaza_token_revocado_antes_de_mirar_al_usuario():
    blacklist = FakeBlacklist()
    blacklist.revoke("J1", 99)
    case = ResolveSession(FakeTokens({"sub": "1", "jti": "J1"}), blacklist, FakeUsers())

    with pytest.raises(Unauthorized) as exc:
        case.execute("access-valido")
    assert exc.value.message == "Sesión cerrada. Vuelve a iniciar sesión."


@pytest.mark.parametrize("users", [FakeUsers(_user(activo=False)), FakeUsers()],
                         ids=["inactivo", "borrado"])
def test_resolve_session_rechaza_usuario_inactivo_o_borrado(users):
    case = ResolveSession(FakeTokens({"sub": "1", "jti": "J1"}), FakeBlacklist(), users)

    with pytest.raises(Unauthorized) as exc:
        case.execute("access-valido")
    assert exc.value.message == "Sesión no válida: el usuario fue eliminado o desactivado."


# --- Registro y verificación de correo ---

NOW = 1_800_000_000.0


class FakeClock:
    def __init__(self, now=NOW):
        self.value = now

    def now(self):
        return self.value


class FakeCodeHasher:
    def digest(self, message):
        return f"h({message})"


class FakeEmailCodes:
    """Un código por cuenta; `rotate` siempre deja enviar."""

    def __init__(self, users: FakeUsers):
        self.users = users
        self.codes: dict[int, str] = {}
        self.purged_before = None

    def start(self, user_id, code_hash, expires_at):
        self.codes[user_id] = code_hash

    def rotate(self, user_id, code_hash, expires_at, now):
        self.codes[user_id] = code_hash
        return True

    def confirm(self, user_id, code_hash, now):
        if self.codes.get(user_id) != code_hash:
            return False
        del self.codes[user_id]
        self.users.by_id[user_id] = dataclasses.replace(self.users.by_id[user_id],
                                                        email_verified=True)
        return True

    def purge_stale_pending_accounts(self, cutoff):
        self.purged_before = cutoff
        return 0


class FakeSender:
    def __init__(self, configured=True, fails=False):
        self.configured = configured
        self.fails = fails
        self.outbox: list[tuple] = []

    def is_configured(self):
        return self.configured

    def send(self, to_email, to_name, subject, html, text):
        if self.fails:
            raise Unavailable(EMAIL_UNAVAILABLE)
        self.outbox.append((to_email, to_name, subject, text))


class FakeTemplates:
    def verification_code(self, username, code, minutes):
        return "verificación", f"<p>{code}</p>", f"{username}:{code}:{minutes}"

    def password_reset_code(self, username, code, minutes):
        return "reset", f"<p>{code}</p>", f"{username}:{code}:{minutes}"

    def password_changed(self, username):
        return "cambiada", "<p>cambiada</p>", f"{username}:cambiada"


def _registration(users, sender=None, clock=None):
    sender = sender or FakeSender()
    clock = clock or FakeClock()
    audit = FakeAuditRepository()
    codes = FakeEmailCodes(users)
    verification = EmailVerificationCodes(codes, users, FakeCodeHasher(), sender, FakeTemplates(),
                                     clock, 10)
    register = Register(users, FakeHasher(), verification, sender, LogAction(audit))
    return register, verification, codes, sender, audit


def test_registro_usuario_ocupado_da_conflict():
    users = FakeUsers(_user())
    register, _, codes, sender, audit = _registration(users)

    with pytest.raises(Conflict) as exc:
        register.execute("ANA", "otra@ejemplo.com", "Clave-Correcta-1", None)

    assert exc.value.message == "Ese nombre de usuario no está disponible. Prueba con otro."
    assert audit.entries == []
    assert sender.outbox == []
    assert len(users.by_id) == 1


def test_registro_crea_cuenta_pendiente_y_guarda_el_codigo_con_hash():
    users = FakeUsers()
    register, _, codes, sender, audit = _registration(users)

    outcome = register.execute(" bea ", " Bea@Ejemplo.com ", "Clave-Correcta-1", "+593 99 123 4567")

    user = users.by_id[1]
    assert outcome == "created"
    assert (user.username, user.email, user.phone, user.rol, user.email_verified) == (
        "bea", "bea@ejemplo.com", "+593991234567", "admin", False)
    assert user.password_hash == "hash:Clave-Correcta-1"
    [(to, name, subject, text)] = sender.outbox
    code = text.split(":")[1]
    assert (to, name, text) == ("bea@ejemplo.com", "bea", f"bea:{code}:10")
    assert codes.codes == {1: f"h(email-verification:1:{code})"}
    assert audit.entries == [("account_register", "ok", 1, None)]


def test_registro_sin_poder_enviar_deshace_el_alta_y_audita():
    users = FakeUsers()
    register, _, codes, sender, audit = _registration(users, sender=FakeSender(fails=True))

    with pytest.raises(Unavailable) as exc:
        register.execute("bea", "bea@ejemplo.com", "Clave-Correcta-1", None)

    assert exc.value.message == EMAIL_UNAVAILABLE
    assert users.by_id == {}
    assert audit.entries == [("account_register", "error", None, "no se pudo enviar el correo")]


def test_registro_sin_brevo_configurado_no_crea_nada():
    users = FakeUsers()
    register, _, codes, sender, audit = _registration(users, sender=FakeSender(configured=False))

    with pytest.raises(Unavailable):
        register.execute("bea", "bea@ejemplo.com", "Clave-Correcta-1", None)

    assert users.by_id == {}
    assert codes.purged_before is None


def test_registro_con_correo_verificado_da_conflict_sin_enviar_nada():
    users = FakeUsers(_user())
    register, _, codes, sender, audit = _registration(users)

    with pytest.raises(Conflict) as exc:
        register.execute("otro", " ANA@ejemplo.com ", "Clave-Correcta-1", None)

    assert exc.value.message == "Ese correo ya tiene una cuenta. Inicia sesión o recupera tu contraseña."
    assert sender.outbox == []
    assert len(users.by_id) == 1
    assert audit.entries == [("account_register", "email_exists", 1, None)]


def test_registro_usuario_ocupado_gana_al_correo_ocupado():
    users = FakeUsers(_user())
    register, *_ = _registration(users)

    with pytest.raises(Conflict) as exc:
        register.execute("ana", "ana@ejemplo.com", "Clave-Correcta-1", None)

    assert exc.value.message == "Ese nombre de usuario no está disponible. Prueba con otro."


def test_cambiar_nombre_rechaza_un_nombre_que_ya_existe_sin_distinguir_mayusculas():
    users = FakeUsers(_user(), _user(id=2, username="bea", email="bea@ejemplo.com"))
    audit = FakeAuditRepository()
    update = UpdateUsername(users, LogAction(audit))

    with pytest.raises(Conflict) as exc:
        update.execute(1, "BEA")

    assert exc.value.message == "Ese nombre de usuario ya está en uso. Prueba con otro."
    assert users.by_id[1].username == "ana"
    assert audit.entries == []


def test_cambiar_nombre_guarda_un_nombre_disponible_y_audita():
    users = FakeUsers(_user())
    audit = FakeAuditRepository()
    update = UpdateUsername(users, LogAction(audit))

    assert update.execute(1, "ana-nueva") == "ana-nueva"
    assert users.by_id[1].username == "ana-nueva"
    assert audit.entries == [("profile_username_update", "ok", 1, None)]


@pytest.mark.parametrize("password", [
    "clave-correcta-1",   # sin mayúscula
    "CLAVE-CORRECTA-1",   # sin minúscula
    "Clave-Correcta-X",   # sin número
    "ClaveCorrecta12",    # sin carácter especial
    "Clave Correcta 12",  # el espacio no cuenta como especial
])
def test_registro_exige_minuscula_mayuscula_numero_y_especial(password):
    register, *_ = _registration(FakeUsers())

    with pytest.raises(InvalidInput) as exc:
        register.execute("bea", "bea@ejemplo.com", password, None)

    assert exc.value.message == ("La contraseña debe incluir al menos una minúscula, una "
                                 "mayúscula, un número y un carácter especial.")


def test_disponibilidad_de_usuario_y_correo():
    users = FakeUsers(_user(), _user(id=2, username="bea", email="bea@ejemplo.com",
                                     email_verified=False))
    check = CheckAvailability(users)

    assert check.execute(" ANA ", " Ana@Ejemplo.com ") == {"username": False, "email": False}
    assert check.execute("nuevo", "nuevo@ejemplo.com") == {"username": True, "email": True}
    # Un correo pendiente de confirmar no bloquea: el alta reenvía su código.
    assert check.execute("", "bea@ejemplo.com") == {"username": None, "email": True}
    assert check.execute("   ", "") == {"username": None, "email": None}


def test_registro_datos_invalidos_da_invalid_input():
    register, *_ = _registration(FakeUsers())

    with pytest.raises(InvalidInput) as exc:
        register.execute("bea", "bea@ejemplo.com", "Clave-Correcta-1", "12")

    assert exc.value.message == "El celular debe tener entre 7 y 15 dígitos (puedes empezar con +)."


def test_verificar_codigo_correcto_confirma_el_correo():
    users = FakeUsers()
    register, verification, codes, sender, audit = _registration(users)
    register.execute("bea", "bea@ejemplo.com", "Clave-Correcta-1", None)
    code = sender.outbox[0][3].split(":")[1]

    assert VerifyEmail(verification, LogAction(audit)).execute("BEA@ejemplo.com", f" {code} ") == 1

    assert users.by_id[1].email_verified is True
    assert audit.entries[-1] == ("email_verify", "ok", 1, None)


@pytest.mark.parametrize("code", ["12ab", "000000", ""])
def test_verificar_codigo_incorrecto_audita_y_da_invalid_input(code):
    users = FakeUsers(_user(email_verified=False))
    _, verification, codes, sender, audit = _registration(users)
    codes.codes[1] = "h(email-verification:1:123456)"

    with pytest.raises(InvalidInput) as exc:
        VerifyEmail(verification, LogAction(audit)).execute("ana@ejemplo.com", code)

    assert exc.value.message == "El código no es correcto o ya venció. Revísalo o pide uno nuevo."
    assert audit.entries == [("email_verify", "error", None, "código incorrecto o vencido")]
    assert users.by_id[1].email_verified is False


def test_reenvio_audita_el_resultado_sin_revelar_la_cuenta():
    users = FakeUsers(_user(), _user(id=2, username="bea", email="bea@ejemplo.com",
                                     email_verified=False))
    _, verification, codes, sender, audit = _registration(users)
    case = ResendCode(verification, LogAction(audit))

    assert case.execute("ana@ejemplo.com") == "not_pending"
    assert case.execute("bea@ejemplo.com") == "sent"

    assert [m[0] for m in sender.outbox] == ["bea@ejemplo.com"]
    assert audit.entries == [("email_code_resend", "not_pending", None, None),
                             ("email_code_resend", "sent", None, None)]


def test_reenvio_sin_poder_enviar_audita_y_da_unavailable():
    users = FakeUsers(_user(email_verified=False))
    _, verification, codes, sender, audit = _registration(users, sender=FakeSender(fails=True))

    with pytest.raises(Unavailable):
        ResendCode(verification, LogAction(audit)).execute("ana@ejemplo.com")

    assert audit.entries == [("email_code_resend", "error", None, "no se pudo enviar el correo")]


# --- Recuperación de contraseña ---

class FakeResets:
    """Bloqueo por correo con la regla real; `rotate` siempre deja enviar."""

    def __init__(self, users: FakeUsers):
        self.users = users
        self.counters: dict[str, ResetRequestCounter] = {}
        self.codes: dict[int, str] = {}
        self.attempts = 0

    def count_request(self, email_key, now):
        current = self.counters.get(email_key, ResetRequestCounter(0, now, None))
        self.counters[email_key] = count_reset_request(current, now)

    def rotate(self, user_id, code_hash, expires_at, now):
        self.codes[user_id] = code_hash
        return True

    def check(self, user_id, code_hash, now):
        if self.codes.get(user_id) == code_hash:
            return True
        self.attempts += 1
        return False

    def reset(self, user_id, code_hash, now, password_hash):
        if not self.check(user_id, code_hash, now):
            return False
        del self.codes[user_id]
        self.users.set_password_hash(user_id, password_hash)
        return True

    def purge_expired(self, cutoff, now):
        return 0


def _reset_cases(users, sender=None):
    sender = sender or FakeSender()
    resets, audit, clock = FakeResets(users), FakeAuditRepository(), FakeClock()
    sessions, lockout = FakeSessions(), FakeLockout()
    request = RequestPasswordReset(users, resets, FakeCodeHasher(), sender, FakeTemplates(),
                                   clock, 10, LogAction(audit))
    check = CheckResetCode(users, resets, FakeCodeHasher(), clock, LogAction(audit))
    reset = ResetPassword(users, resets, FakeCodeHasher(), FakeHasher(), sessions, lockout,
                          sender, FakeTemplates(), clock, LogAction(audit))
    return request, check, reset, resets, sender, sessions, lockout, audit


def _requested_code(request, sender) -> str:
    outcome, deliver = request.execute("ana@ejemplo.com")
    assert outcome == "sent"
    deliver()
    return sender.outbox[-1][3].split(":")[1]


def test_cuarta_peticion_de_reset_da_rate_limited_con_retry_after():
    request, *_, audit = _reset_cases(FakeUsers(_user()))
    for _ in range(3):
        request.execute(" ANA@ejemplo.com ")

    with pytest.raises(RateLimited) as exc:
        request.execute("ana@ejemplo.com")

    assert exc.value.retry_after == 15 * 60
    assert exc.value.message == (
        "Pediste 3 códigos seguidos. Por seguridad, las peticiones se bloquean 15 minutos: "
        "podrás pedir otro en 15 min.")
    assert audit.entries[-1] == ("password_reset_request", "blocked", None, None)


def test_el_bloqueo_de_reset_tambien_vale_sin_cuenta_y_guarda_solo_un_hash():
    request, _, _, resets, sender, *_ = _reset_cases(FakeUsers())
    for _ in range(3):
        assert request.execute("nadie@ejemplo.com") == ("no_account", None)

    with pytest.raises(RateLimited):
        request.execute("nadie@ejemplo.com")
    assert list(resets.counters) == ["h(password-reset-requests:nadie@ejemplo.com)"]
    assert sender.outbox == []


def test_peticion_de_reset_envia_el_codigo_solo_al_ejecutar_la_tarea():
    request, _, _, resets, sender, *_, audit = _reset_cases(FakeUsers(_user()))

    outcome, deliver = request.execute("ana@ejemplo.com")

    assert outcome == "sent"
    assert sender.outbox == []
    deliver()
    [(to, name, subject, text)] = sender.outbox
    code = text.split(":")[1]
    assert (to, name, subject, text) == ("ana@ejemplo.com", "ana", "reset", f"ana:{code}:10")
    assert resets.codes == {1: f"h(password-reset:1:{code})"}
    assert audit.entries == [("password_reset_request", "sent", None, None)]


@pytest.mark.parametrize("user", [_user(email_verified=False), _user(activo=False)],
                         ids=["sin_verificar", "inactiva"])
def test_peticion_de_reset_sin_cuenta_valida_no_prepara_codigo(user):
    request, _, _, resets, *_ = _reset_cases(FakeUsers(user))

    assert request.execute("ana@ejemplo.com") == ("no_account", None)
    assert resets.codes == {}


def test_fallo_al_enviar_el_codigo_de_reset_solo_deja_un_log(caplog):
    request, *_ = _reset_cases(FakeUsers(_user()), sender=FakeSender(fails=True))
    _, deliver = request.execute("ana@ejemplo.com")

    with caplog.at_level(logging.ERROR, logger="security"):
        deliver()

    assert [r.getMessage() for r in caplog.records] == [
        "No se pudo enviar el código para restablecer la contraseña."]


def test_reset_con_codigo_valido_revoca_sesiones():
    users = FakeUsers(_user())
    request, _, reset, resets, sender, sessions, lockout, audit = _reset_cases(users)
    code = _requested_code(request, sender)
    lockout.failures[("ana", "1.1.1.1")] = 5

    assert reset.execute("ana@ejemplo.com", f" {code} ", "Clave-Nueva-12345") == 1

    assert users.by_id[1].password_hash == "hash:Clave-Nueva-12345"
    assert sessions.revoked_users == [1]
    assert lockout.failures == {}
    assert sender.outbox[-1] == ("ana@ejemplo.com", "ana", "cambiada", "ana:cambiada")
    assert audit.entries[-1] == ("password_reset", "ok", 1, None)
    assert resets.codes == {}


def test_reset_con_contrasena_corta_no_gasta_el_codigo():
    users = FakeUsers(_user())
    request, _, reset, resets, sender, sessions, _, audit = _reset_cases(users)
    code = _requested_code(request, sender)

    with pytest.raises(InvalidInput) as exc:
        reset.execute("ana@ejemplo.com", code, "corta")

    assert exc.value.message == "La contraseña debe tener al menos 12 caracteres."
    assert resets.attempts == 0
    assert sessions.revoked_users == []
    assert audit.entries[-1][0] == "password_reset_request"


def test_reset_exige_minuscula_mayuscula_numero_y_especial_sin_gastar_el_codigo():
    users = FakeUsers(_user())
    request, _, reset, resets, sender, *_ = _reset_cases(users)
    code = _requested_code(request, sender)

    with pytest.raises(InvalidInput) as exc:
        reset.execute("ana@ejemplo.com", code, "clavenueva12345")

    assert exc.value.message == ("La contraseña debe incluir al menos una minúscula, una "
                                 "mayúscula, un número y un carácter especial.")
    assert resets.attempts == 0


@pytest.mark.parametrize("email,code", [("ana@ejemplo.com", "000000"), ("ana", "123456"),
                                        ("ana@ejemplo.com", "12ab")])
def test_reset_con_codigo_malo_audita_y_no_cambia_nada(email, code):
    users = FakeUsers(_user())
    _, _, reset, resets, sender, sessions, _, audit = _reset_cases(users)
    resets.codes[1] = "h(password-reset:1:123456)"

    with pytest.raises(InvalidInput) as exc:
        reset.execute(email, code, "Clave-Nueva-12345")

    assert exc.value.message == "El código no es correcto o ya venció. Revísalo o pide uno nuevo."
    assert audit.entries == [("password_reset", "error", None, "código incorrecto o vencido")]
    assert users.by_id[1].password_hash == "hash:Clave-Correcta-1"
    assert sessions.revoked_users == [] and sender.outbox == []


def test_comprobar_codigo_de_reset_no_lo_gasta():
    users = FakeUsers(_user())
    request, check, _, resets, sender, *_, audit = _reset_cases(users)
    code = _requested_code(request, sender)

    assert check.execute("ana@ejemplo.com", code) == 1
    with pytest.raises(InvalidInput):
        check.execute("ana@ejemplo.com", "000000" if code != "000000" else "111111")

    assert resets.codes == {1: f"h(password-reset:1:{code})"}
    assert audit.entries[-2:] == [
        ("password_reset_check", "ok", 1, None),
        ("password_reset_check", "error", None, "código incorrecto o vencido"),
    ]
