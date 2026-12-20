"""Estado de conexión de una base guardada (GET /api/projects/{id}/connection)."""

from fastapi.testclient import TestClient

from services.app_users import create_app_user
from modules.projects.infrastructure.providers.base import ConnectionTest

FIELDS = {
    "host": "db.example.test",
    "port": 5432,
    "maintenance_db": "ventas",
    "username": "alice",
    "password": "persisted-secret",
    "sslmode": "require",
}


def _login(c, username="admin", password="AdminPass-12345"):
    token = c.post(
        "/api/auth/login", json={"email": f"{username}@ejemplo.com", "password": password}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create(c, headers, nombre="Ventas"):
    return c.post(
        "/api/projects",
        json={"nombre": nombre, "provider": "postgres", "connection_fields": FIELDS},
        headers=headers,
    ).json()["id"]


def _fake(monkeypatch, result, seen=None):
    from modules.projects.infrastructure.providers import registry as providers

    def fake_test(connection, timeout=15):
        if seen is not None:
            seen["connection"] = connection
            seen["timeout"] = timeout
        return result

    monkeypatch.setattr(providers.postgres, "test_connection", fake_test)


def test_base_alcanzable_aparece_conectada(db, monkeypatch):
    from shared.presentation.app import app

    seen = {}
    _fake(monkeypatch, ConnectionTest(ok=True, detalle="ok", server_version="18.1", latency_ms=12.5), seen)
    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")

    with TestClient(app) as c:
        headers = _login(c)
        project_id = _create(c, headers)
        resp = c.get(f"/api/projects/{project_id}/connection", headers=headers)

    assert resp.status_code == 200
    body = resp.json()
    assert body["estado"] == "conectada"
    assert body["latency_ms"] == 12.5
    assert body["server_version"] == "18.1"
    # Usa la conexión guardada (descifrada) y nunca la devuelve.
    assert "persisted-secret" in seen["connection"]
    assert "persisted-secret" not in resp.text
    assert seen["timeout"] <= 10


def test_base_inalcanzable_aparece_desconectada(db, monkeypatch):
    from shared.presentation.app import app

    _fake(monkeypatch, ConnectionTest(ok=False, detalle="no se pudo resolver el servidor"))
    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")

    with TestClient(app) as c:
        headers = _login(c)
        project_id = _create(c, headers)
        body = c.get(f"/api/projects/{project_id}/connection", headers=headers).json()

    assert body["estado"] == "desconectada"
    assert body["detalle"] == "no se pudo resolver el servidor"


def test_sin_psql_no_se_marca_como_conectada(db, monkeypatch):
    from shared.presentation.app import app

    _fake(monkeypatch, ConnectionTest(ok=True, detalle="verificación omitida", checked=False))
    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")

    with TestClient(app) as c:
        headers = _login(c)
        project_id = _create(c, headers)
        body = c.get(f"/api/projects/{project_id}/connection", headers=headers).json()

    assert body["estado"] == "sin_comprobar"


def test_no_se_puede_consultar_la_base_de_otra_cuenta(db, monkeypatch):
    from shared.presentation.app import app

    _fake(monkeypatch, ConnectionTest(ok=True, detalle="ok"))
    create_app_user("cuenta-a", "Password-A-12345", rol="admin", email="cuenta-a@ejemplo.com")
    create_app_user("cuenta-b", "Password-B-12345", rol="admin", email="cuenta-b@ejemplo.com")

    with TestClient(app) as c:
        project_id = _create(c, _login(c, "cuenta-a", "Password-A-12345"))
        other = _login(c, "cuenta-b", "Password-B-12345")
        resp = c.get(f"/api/projects/{project_id}/connection", headers=other)
        anonymous = c.get(f"/api/projects/{project_id}/connection")

    assert resp.status_code == 404
    assert anonymous.status_code == 401


def test_postgres_sin_psql_indica_que_no_comprobo(monkeypatch):
    from modules.projects.infrastructure.providers import postgres

    monkeypatch.setattr(postgres.shutil, "which", lambda name: None)
    result = postgres.test_connection("postgresql://u:p@db.example.test:5432/ventas")

    assert result.checked is False
