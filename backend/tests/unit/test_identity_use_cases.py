"""Casos de uso de identidad sin dependencias externas."""

from __future__ import annotations

import dataclasses
import logging

import pytest

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.use_cases.authenticate import Authenticate
from modules.identity.application.use_cases.encrypt_legacy_totp import EncryptLegacyTotp
from modules.identity.application.use_cases.login import Login
from modules.identity.application.use_cases.logout import Logout
from modules.identity.application.use_cases.refresh_session import RefreshSession
from modules.identity.application.use_cases.resolve_session import ResolveSession
from modules.identity.application.use_cases.totp_confirm import TotpConfirm
from modules.identity.application.use_cases.totp_disable import TotpDisable
from modules.identity.application.use_cases.totp_setup import TotpSetup
from modules.identity.application.use_cases.update_username import UpdateUsername
from modules.identity.application.use_cases.verify_totp import VerifyTotpCode
from modules.identity.domain.entities import AppUser, Session
from shared.domain.errors import Conflict, InvalidInput, Unauthorized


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
        id=1, username="ana", rol="admin", activo=True, totp_enabled=False, created_at="2026-12-19",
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
        case.execute("ana", "Clave-Correcta-1", "", "1.1.1.1")

    assert exc.value.message == "Usuario o contraseña incorrectos."
    assert exc.value.extra == {}
    assert audit.entries == [("app_login", "error", None, "intento sobre cuenta bloqueada")]
    assert sessions.created == []


def test_login_2fa_malo_suma_fallo_y_pide_totp(caplog):
    users = FakeUsers(_user(totp_enabled=True, totp_secret="sealed:S3"))
    case, lockout, sessions, audit = _login(users, lockout=FakeLockout(lock_at=1))

    with caplog.at_level(logging.WARNING, logger="security"):
        with pytest.raises(Unauthorized) as exc:
            case.execute("ana", "Clave-Correcta-1", "000000", "1.1.1.1")

    assert exc.value.message == "El código de verificación (2FA) es incorrecto."
    assert exc.value.extra == {"totp_required": True}
    assert lockout.failures == {("ana", "1.1.1.1"): 1}
    assert audit.entries == [("app_login_2fa", "error", 1, "código 2FA inválido (fallo #1)")]
    assert [r.getMessage() for r in caplog.records] == [
        "Bloqueo temporal de inicio de sesión por 15 min tras fallos de 2FA."
    ]
    assert sessions.created == []


def test_login_ok_resetea_fallos_y_crea_sesion():
    users = FakeUsers(_user(totp_enabled=True, totp_secret="sealed:S3"))
    lockout = FakeLockout()
    lockout.failures[("ana", "1.1.1.1")] = 3
    case, lockout, sessions, audit = _login(users, lockout=lockout)

    result = case.execute("ana", "Clave-Correcta-1", " ok-S3 ", "1.1.1.1")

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
        case.execute("ana", "mala", "", "1.1.1.1")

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
        _user(id=2, username="bea", totp_secret="sealed:OK"),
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



def test_cambiar_nombre_rechaza_un_nombre_que_ya_existe_sin_distinguir_mayusculas():
    users = FakeUsers(_user(), _user(id=2, username="bea"))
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
