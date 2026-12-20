"""Casos de uso de identidad con dobles en memoria."""

from __future__ import annotations

import dataclasses
import logging

import pytest

from application.audit.log_action import LogAction
from application.identity.authenticate import Authenticate
from application.identity.login import Login
from application.identity.verify_totp import VerifyTotpCode
from domain.identity.entities import AppUser
from domain.shared.errors import Forbidden, Unauthorized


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
        LogAction(audit),
    )
    return case, lockout, sessions, audit


def test_login_bloqueado_responde_credenciales_incorrectas():
    users = FakeUsers(_user())
    case, lockout, sessions, audit = _login(users, lockout=FakeLockout(locked_seconds=60))

    with pytest.raises(Unauthorized) as exc:
        case.execute("ana@ejemplo.com", "Clave-Correcta-1", "", "1.1.1.1")

    assert exc.value.message == "Correo o contraseña incorrectos."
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


def test_login_correo_sin_verificar_da_forbidden_con_email():
    users = FakeUsers(_user(email_verified=False))
    case, lockout, sessions, audit = _login(users)

    with pytest.raises(Forbidden) as exc:
        case.execute("ANA@ejemplo.com", "Clave-Correcta-1", "", None)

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
    assert sessions.created == [(1, "ana", "admin")]
    assert lockout.resets == [("ana", "1.1.1.1")]
    assert lockout.failures == {}
    assert audit.entries == [("app_login", "ok", 1, None)]


def test_login_contrasena_mala_suma_fallo_con_la_clave_del_usuario(caplog):
    users = FakeUsers(_user())
    case, lockout, sessions, audit = _login(users)

    with pytest.raises(Unauthorized) as exc:
        case.execute("Ana@Ejemplo.com", "mala", "", "1.1.1.1")

    assert exc.value.message == "Correo o contraseña incorrectos."
    assert lockout.failures == {("ana", "1.1.1.1"): 1}
    assert audit.entries == [("app_login", "error", None, "credenciales incorrectas (fallo #1)")]
