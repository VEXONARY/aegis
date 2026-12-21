"""Tests del TOTP (segundo factor) de las cuentas de acceso móvil."""

from __future__ import annotations

import pyotp
import pytest
from fastapi.testclient import TestClient

from presentation.http.app import create_app
from infrastructure.persistence.postgres import database as db
from services import app_users as app_users_srv


@pytest.fixture
def client(db):
    user_id = app_users_srv.create_app_user("admin_totp", "abcdefghijklmno", rol="admin", email="admin_totp@ejemplo.com")
    app = create_app()
    with TestClient(app) as c:
        c.app.state.user_id = user_id  # type: ignore[attr-defined]
        yield c, user_id


def _login(client, user_id=None, code=None):
    payload = {"email": "admin_totp@ejemplo.com", "password": "abcdefghijklmno"}
    if code:
        payload["code"] = code
    return client.post("/api/auth/login", json=payload)


def _secret_for(user_id):
    row = db.fetch_one(
        "SELECT totp_secret, totp_pending_secret FROM app_users WHERE id = ?", (user_id,)
    )
    from infrastructure.security import crypto

    return crypto.decrypt(row["totp_pending_secret"] or row["totp_secret"])


def test_login_sin_2fa_funciona(db):
    app_users_srv.create_app_user("user1", "abcdefghijklmno", rol="viewer", email="user1@ejemplo.com")
    app = create_app()
    with TestClient(app) as c:
        r = c.post("/api/auth/login",
                   json={"email": "user1@ejemplo.com", "password": "abcdefghijklmno"})
        assert r.status_code == 200
        assert "access_token" in r.json()


def test_totp_disabled_by_default(db):
    app_users_srv.create_app_user("user2", "abcdefghijklmno", rol="viewer", email="user2@ejemplo.com")
    assert not app_users_srv.totp_enabled_for(
        db.fetch_one("SELECT id FROM app_users WHERE username='user2'")["id"]
    )


def test_setup_confirm_flow(client, db):
    c, user_id = client
    tok = _login(c).json()["access_token"]
    r = c.post("/api/auth/totp/setup", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    body = r.json()
    assert body["secret"]
    assert "otpauth://totp/" in body["otpauth_url"]
    assert body["qr_svg"].startswith("data:image/svg+xml")

    assert app_users_srv.totp_enabled_for(user_id) is False
    secret = _secret_for(user_id)
    good_code = pyotp.TOTP(secret).now()

    r = c.post("/api/auth/totp/confirm",
               json={"code": "000000"},
               headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 400
    assert app_users_srv.totp_enabled_for(user_id) is False

    r = c.post("/api/auth/totp/confirm",
               json={"code": good_code},
               headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert app_users_srv.totp_enabled_for(user_id) is True


def test_login_necesita_code_cuando_totp_activo(client, db):
    c, user_id = client
    tok = _login(c).json()["access_token"]
    c.post("/api/auth/totp/setup", headers={"Authorization": f"Bearer {tok}"})
    good_code = pyotp.TOTP(_secret_for(user_id)).now()
    c.post("/api/auth/totp/confirm", json={"code": good_code},
           headers={"Authorization": f"Bearer {tok}"})

    r = _login(c)
    assert r.status_code == 401
    assert r.json().get("totp_required") is True

    r = _login(c, code="999999")
    assert r.status_code == 401
    assert r.json().get("totp_required") is True

    r = _login(c, code=good_code)
    assert r.status_code == 200
    assert "access_token" in r.json()


def test_activar_2fa_revoca_sesiones_previas(client, db):
    """Activar el 2FA invalida los refresh tokens emitidos antes del cambio."""
    c, user_id = client
    initial = _login(c)
    assert initial.status_code == 200
    refresh_token = initial.json()["refresh_token"]
    rotated = c.post("/api/auth/refresh", json={"refresh_token": refresh_token})
    assert rotated.status_code == 200
    refresh_token = rotated.json()["refresh_token"]

    tok = _login(c).json()["access_token"]
    c.post("/api/auth/totp/setup", headers={"Authorization": f"Bearer {tok}"})
    code = pyotp.TOTP(_secret_for(user_id)).now()
    c.post("/api/auth/totp/confirm", json={"code": code},
           headers={"Authorization": f"Bearer {tok}"})

    assert c.post("/api/auth/refresh", json={"refresh_token": refresh_token}).status_code == 401


def test_disable_totp_requiere_code_valido(client, db):
    c, user_id = client
    tok = _login(c).json()["access_token"]
    c.post("/api/auth/totp/setup", headers={"Authorization": f"Bearer {tok}"})
    good_code = pyotp.TOTP(_secret_for(user_id)).now()
    c.post("/api/auth/totp/confirm", json={"code": good_code},
           headers={"Authorization": f"Bearer {tok}"})

    r = c.post("/api/auth/totp/disable", json={"code": "invalido"},
               headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 400
    assert app_users_srv.totp_enabled_for(user_id) is True

    r = c.post("/api/auth/totp/disable", json={"code": good_code},
               headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert app_users_srv.totp_enabled_for(user_id) is False

    r = _login(c)
    assert r.status_code == 200


def test_totp_endpoints_requieren_auth(client):
    c, _ = client
    assert c.post("/api/auth/totp/setup").status_code == 401
    assert c.post("/api/auth/totp/confirm", json={"code": "123456"}).status_code == 401
    assert c.post("/api/auth/totp/disable", json={"code": "123456"}).status_code == 401


def test_resetup_no_desactiva_2fa_sin_codigo(client, db):
    """Regresión: /totp/setup no apaga el 2FA en silencio con una sesión sin 2FA."""
    c, user_id = client
    tok = _login(c).json()["access_token"]
    c.post("/api/auth/totp/setup", headers={"Authorization": f"Bearer {tok}"})
    first_code = pyotp.TOTP(_secret_for(user_id)).now()
    c.post("/api/auth/totp/confirm", json={"code": first_code},
           headers={"Authorization": f"Bearer {tok}"})
    assert app_users_srv.totp_enabled_for(user_id) is True

    # Sin el código actual el setup se rechaza y el 2FA sigue activo.
    r = c.post("/api/auth/totp/setup", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 400
    assert app_users_srv.totp_enabled_for(user_id) is True
    assert _login(c).status_code == 401  # el login sigue pidiendo el 2FA original

    # Con el código actual sí se re-registra: el secreto nuevo queda pendiente
    # y el activo sigue intacto hasta confirmar.
    r = c.post("/api/auth/totp/setup", json={"code": first_code},
               headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert app_users_srv.totp_enabled_for(user_id) is True
    assert _login(c, code=first_code).status_code == 200  # código original sigue valiendo

    from infrastructure.security import crypto

    pending = crypto.decrypt(db.fetch_one(
        "SELECT totp_pending_secret AS s FROM app_users WHERE id = ?", (user_id,)
    )["s"])
    assert pending == r.json()["secret"]
    new_code = pyotp.TOTP(pending).now()
    r = c.post("/api/auth/totp/confirm", json={"code": new_code},
               headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert app_users_srv.totp_enabled_for(user_id) is True
    assert app_users_srv.verify_totp_code(user_id, new_code) is True
