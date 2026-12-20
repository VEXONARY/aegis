"""Cuerpos de error con claves extra o cabeceras: deben salir idénticos a hoy."""

from __future__ import annotations

import re

import pyotp
import pytest
from fastapi.testclient import TestClient

PASSWORD = "Contrasena-Segura-123"
ADMIN_PASSWORD = "abcdefghijklmno"


@pytest.fixture()
def client(db, sent_emails):
    from shared.presentation.app import app

    with TestClient(app) as c:
        yield c


def _login(client, email, password, **extra):
    return client.post("/api/auth/login", json={"email": email, "password": password, **extra})


def test_login_con_2fa_y_codigo_malo_marca_totp_required(client, db):
    from shared.infrastructure import crypto
    from services.app_users import create_app_user

    user_id = create_app_user("admin_totp", ADMIN_PASSWORD, rol="admin", email="admin_totp@ejemplo.com")
    token = _login(client, "admin_totp@ejemplo.com", ADMIN_PASSWORD).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/auth/totp/setup", headers=headers)
    row = db.fetch_one("SELECT totp_secret, totp_pending_secret FROM app_users WHERE id = ?", (user_id,))
    secret = crypto.decrypt(row["totp_pending_secret"] or row["totp_secret"])
    assert client.post("/api/auth/totp/confirm", json={"code": pyotp.TOTP(secret).now()},
                       headers=headers).status_code == 200

    r = _login(client, "admin_totp@ejemplo.com", ADMIN_PASSWORD, code="000000")
    assert r.status_code == 401
    assert r.json() == {
        "detail": "El código de verificación (2FA) es incorrecto.",
        "totp_required": True,
    }


def test_login_sin_verificar_correo_devuelve_email_verification_required(client, sent_emails):
    r = client.post("/api/auth/register",
                    json={"username": "ana", "email": "ana@ejemplo.com", "password": PASSWORD})
    assert r.status_code == 202
    r = _login(client, "ana@ejemplo.com", PASSWORD)
    assert r.status_code == 403
    body = r.json()
    assert body["email_verification_required"] is True
    assert body["email"] == "ana@ejemplo.com"
    assert set(body) == {"detail", "email_verification_required", "email"}


def test_cuarta_peticion_de_recuperacion_responde_429_con_retry_after(client, db, monkeypatch):
    from shared.presentation.rate_limit import limiter
    from services.app_users import create_app_user

    create_app_user("ana", PASSWORD, rol="admin", email="ana@ejemplo.com")
    monkeypatch.setattr(limiter, "enabled", False)
    for _ in range(3):
        db.execute("UPDATE password_resets SET last_sent_at = last_sent_at - interval '2 minutes'")
        assert client.post("/api/auth/forgot-password", json={"email": "ana@ejemplo.com"}).status_code == 202
    db.execute("UPDATE password_resets SET last_sent_at = last_sent_at - interval '2 minutes'")

    r = client.post("/api/auth/forgot-password", json={"email": "ana@ejemplo.com"})
    assert r.status_code == 429
    assert set(r.json()) == {"detail"}
    assert re.fullmatch(r"[1-9]\d*", r.headers["Retry-After"])


def test_proyecto_inexistente_da_404_con_detalle(client, db):
    from services.app_users import create_app_user

    create_app_user("admin", ADMIN_PASSWORD, rol="admin", email="admin@ejemplo.com")
    token = _login(client, "admin@ejemplo.com", ADMIN_PASSWORD).json()["access_token"]
    r = client.get("/api/projects/999999", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 404
    assert r.json() == {"detail": "Proyecto no encontrado."}
