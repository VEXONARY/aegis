"""Tests de refresh tokens persistentes en PostgreSQL (sobreviven al reinicio)."""

import time

import pytest

import helpers
from modules.identity.infrastructure.refresh_sessions_repository import (
    PostgresRefreshSessionRepository,
)


def _make_user(db, uid=1, username="user1"):
    created = helpers.create_app_user(username, "LargaSegura-2026", rol="admin", email=f"{username}@ejemplo.com")
    return {"id": created, "username": username, "rol": "admin"}


def _session_args(user):
    return user["id"], user["username"], user["rol"]


def _login(client):
    response = client.post("/api/auth/login", json={
        "email": "user1@ejemplo.com", "password": "LargaSegura-2026",
    })
    assert response.status_code == 200
    assert "set-cookie" not in response.headers
    return response.json()["refresh_token"]


def test_create_y_rotacion_en_bd(db):
    store = PostgresRefreshSessionRepository()
    token = store.create(*_session_args(_make_user(db)))
    row = db.fetch_one("SELECT token_hash, user_id, rol FROM refresh_sessions")
    assert row is not None
    assert row["rol"] == "admin"
    # No se guarda el token en claro.
    assert row["token_hash"] != token

    rotated = store.validate_and_rotate(token)
    assert rotated is not None
    new_token, entry = rotated
    assert entry.username == "user1" and entry.rol == "admin"
    # El viejo ya no es válido, el nuevo sí.
    assert store.validate_and_rotate(token) is None
    assert store.validate_and_rotate(new_token) is not None


def test_revoca_y_queda_invalido(db):
    store = PostgresRefreshSessionRepository()
    token = store.create(*_session_args(_make_user(db)))
    store.revoke(token)
    assert store.validate_and_rotate(token) is None


def test_rotacion_no_deja_sesiones_duplicadas(db):
    """Regresión: un token solo se rota una vez (replay descartado), y nunca
    quedan dos sesiones vivas del mismo token."""
    store = PostgresRefreshSessionRepository()
    token = store.create(*_session_args(_make_user(db)))
    assert db.fetch_one("SELECT COUNT(*) AS c FROM refresh_sessions")["c"] == 1

    rotated = store.validate_and_rotate(token)
    assert rotated is not None
    assert db.fetch_one("SELECT COUNT(*) AS c FROM refresh_sessions")["c"] == 1

    assert store.validate_and_rotate(token) is None
    assert db.fetch_one("SELECT COUNT(*) AS c FROM refresh_sessions")["c"] == 1


def test_revoke_user_sessions(db):
    """Revoca todas las sesiones de un usuario (p. ej. al resetear password)."""
    store = PostgresRefreshSessionRepository()
    a = _make_user(db, username="a")
    b = _make_user(db, username="b")
    store.create(*_session_args(a))
    store.create(*_session_args(b))
    assert db.fetch_one("SELECT COUNT(*) AS c FROM refresh_sessions")["c"] == 2
    assert store.revoke_user(a["id"]) == 1
    assert db.fetch_one("SELECT COUNT(*) AS c FROM refresh_sessions")["c"] == 1


def test_reinicio_mantiene_sesiones(db):
    first = PostgresRefreshSessionRepository()
    token = first.create(*_session_args(_make_user(db)))
    # Simula un reinicio del proceso: instancia nueva que lee la misma BD.
    second = PostgresRefreshSessionRepository()
    rotated = second.validate_and_rotate(token)
    assert rotated is not None
    assert rotated[1].username == "user1"


def test_podados_vencidos_se_descarta(db):
    store = PostgresRefreshSessionRepository()
    token = store.create(*_session_args(_make_user(db)))
    db.execute("UPDATE refresh_sessions SET expires_at = ?", (time.time() - 10,))
    assert store.validate_and_rotate(token) is None
    assert db.fetch_one("SELECT COUNT(*) AS c FROM refresh_sessions")["c"] == 0


def test_purga_semanal_de_sesiones_expirables(db):
    """purge_expired_sessions borra solo las vencidas (job semanal)."""
    store = PostgresRefreshSessionRepository()
    store.create(*_session_args(_make_user(db, username="activa")))
    vencida = _make_user(db, username="vencida")
    db.execute(
        "INSERT INTO refresh_sessions (token_hash, user_id, username, rol, created_at, expires_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("deadbeef", vencida["id"], vencida["username"], "admin", time.time(), time.time() - 10),
    )
    assert helpers.purge_expired_sessions() == 1
    remaining = db.fetch_one("SELECT COUNT(*) AS c FROM refresh_sessions")["c"]
    assert remaining == 1  # solo quedó la activa


def test_cambio_de_password_revoca_sesiones(db):
    """Regresión: resetear la contraseña invalida las sesiones móviles."""
    from fastapi.testclient import TestClient
    from shared.presentation.app import app

    uid = helpers.create_app_user("user1", "LargaSegura-2026", rol="viewer", email="user1@ejemplo.com")
    with TestClient(app) as c:
        refresh_token = _login(c)
        refreshed = c.post("/api/auth/refresh", json={"refresh_token": refresh_token})
        assert refreshed.status_code == 200
        refresh_token = refreshed.json()["refresh_token"]

        helpers.update_app_user(uid, password="OtraSegura-2027!!")

        assert c.post("/api/auth/refresh", json={"refresh_token": refresh_token}).status_code == 401


def test_sesion_vieja_sigue_valida_sin_cambio_de_password(db):
    """Sanity: NO cambia de password, las sesiones existentes siguen vivas."""
    from fastapi.testclient import TestClient
    from shared.presentation.app import app

    uid = helpers.create_app_user("user1", "LargaSegura-2026", rol="viewer", email="user1@ejemplo.com")
    with TestClient(app) as c:
        refresh_token = _login(c)

        helpers.update_app_user(uid, rol="admin")

        refreshed = c.post("/api/auth/refresh", json={"refresh_token": refresh_token})
        assert refreshed.status_code == 200


def test_refresh_rechazado_si_usuario_desactivado(db):
    from fastapi.testclient import TestClient
    from shared.presentation.app import app

    uid = helpers.create_app_user("user1", "LargaSegura-2026", rol="viewer", email="user1@ejemplo.com")
    with TestClient(app) as c:
        refresh_token = _login(c)
        refreshed = c.post("/api/auth/refresh", json={"refresh_token": refresh_token})
        assert refreshed.status_code == 200
        refresh_token = refreshed.json()["refresh_token"]

        helpers.update_app_user(uid, activo=False)

        # Desactivado: la sesión deja de renovarse (y se revoca).
        assert c.post("/api/auth/refresh", json={"refresh_token": refresh_token}).status_code == 401


def test_refresh_rechazado_si_usuario_eliminado(db):
    from fastapi.testclient import TestClient
    from shared.presentation.app import app

    uid = helpers.create_app_user("user1", "LargaSegura-2026", rol="viewer", email="user1@ejemplo.com")
    with TestClient(app) as c:
        refresh_token = _login(c)

        helpers.delete_app_user(uid)

        assert c.post("/api/auth/refresh", json={"refresh_token": refresh_token}).status_code == 401


def test_sesion_movil_usa_json_sin_cookie(db):
    """La app recibe refresh token en JSON sin crear cookies de navegador."""
    from fastapi.testclient import TestClient
    from shared.presentation.app import app

    helpers.create_app_user("user1", "LargaSegura-2026", rol="admin", email="user1@ejemplo.com")
    with TestClient(app) as c:
        resp = c.post("/api/auth/login", json={
            "email": "user1@ejemplo.com", "password": "LargaSegura-2026",
        })
        assert resp.status_code == 200
        assert resp.json()["refresh_token"]
        assert "set-cookie" not in resp.headers
