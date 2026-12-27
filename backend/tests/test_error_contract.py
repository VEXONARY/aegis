"""Cuerpos de error con claves extra o cabeceras: deben salir idénticos a hoy."""

from __future__ import annotations

import re

import pyotp
import pytest
from fastapi.testclient import TestClient

PASSWORD = "Contrasena-Segura-123"
ADMIN_PASSWORD = "abcdefghijklmno"


@pytest.fixture()
def client(db):
    from shared.presentation.app import app

    with TestClient(app) as c:
        yield c


def _login(client, username, password, **extra):
    return client.post("/api/auth/login", json={"username": username, "password": password, **extra})


def test_login_con_2fa_y_codigo_malo_marca_totp_required(client, db):
    from shared.infrastructure import crypto
    from helpers import create_app_user

    user_id = create_app_user("admin_totp", ADMIN_PASSWORD, rol="admin", email="admin_totp@ejemplo.com")
    token = _login(client, "admin_totp", ADMIN_PASSWORD).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/auth/totp/setup", headers=headers)
    row = db.fetch_one("SELECT totp_secret, totp_pending_secret FROM app_users WHERE id = ?", (user_id,))
    secret = crypto.decrypt(row["totp_pending_secret"] or row["totp_secret"])
    assert client.post("/api/auth/totp/confirm", json={"code": pyotp.TOTP(secret).now()},
                       headers=headers).status_code == 200

    r = _login(client, "admin_totp", ADMIN_PASSWORD, code="000000")
    assert r.status_code == 401
    assert r.json() == {
        "detail": "El código de verificación (2FA) es incorrecto.",
        "totp_required": True,
    }


def test_proyecto_inexistente_da_404_con_detalle(client, db):
    from helpers import create_app_user

    create_app_user("admin", ADMIN_PASSWORD, rol="admin", email="admin@ejemplo.com")
    token = _login(client, "admin", ADMIN_PASSWORD).json()["access_token"]
    r = client.get("/api/projects/999999", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 404
    assert r.json() == {"detail": "Proyecto no encontrado."}
