"""Tests de la API para proyectos PostgreSQL genéricos."""

from fastapi.testclient import TestClient

from modules.projects.infrastructure.providers.base import ConnectionTest
from helpers import create_app_user


def _login(c):
    admin = c.post(
        "/api/auth/login",
        json={"email": "admin@ejemplo.com", "password": "AdminPass-12345"},
    ).json()
    return {"Authorization": f"Bearer {admin['access_token']}"}


def test_crear_y_filtrar_proyecto_postgres_por_api(db, monkeypatch):
    from shared.presentation.app import app
    from modules.projects.infrastructure.providers import registry as providers

    monkeypatch.setattr(
        providers.postgres,
        "test_connection",
        lambda connection, timeout=15: ConnectionTest(
            ok=True, detalle="conexión correcta", host="h", database="db",
            server_version="18.6", latency_ms=1.2,
        ),
    )
    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")

    with TestClient(app) as c:
        headers = _login(c)

        resp = c.post(
            "/api/projects",
            json={
                "slug": "pg-api",
                "nombre": "Base directa",
                "connection": "postgresql://u:p@h:5432/db",
                "provider": "postgres",
                "schedule": "30 3 * * *",
            },
            headers=headers,
        )
        assert resp.status_code == 200, resp.text

        listado = c.get("/api/projects?provider=postgres", headers=headers).json()
        assert [p["slug"] for p in listado] == ["pg-api"]
        assert listado[0]["provider"] == "postgres"
        assert listado[0]["backup_options"] == {"no_owner": True, "no_privileges": True}
        assert listado[0]["schedule"] == "30 3 * * *"


def test_crear_y_probar_proyecto_postgres_por_campos_estructurados(db, monkeypatch):
    from shared.presentation.app import app
    from modules.projects.infrastructure.providers import registry as providers
    import helpers

    monkeypatch.setattr(
        providers.postgres,
        "test_connection",
        lambda connection, timeout=15: ConnectionTest(
            ok=True, detalle="conexión correcta", host="db.example.com", database="postgres",
            server_version="18.6", latency_ms=1.2,
        ),
    )
    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")

    with TestClient(app) as c:
        headers = _login(c)

        test = c.post(
            "/api/projects/test-connection",
            json={
                "provider": "postgres",
                "connection_fields": {
                    "host": "db.example.com",
                    "port": 5432,
                    "maintenance_db": "postgres",
                    "username": "alice",
                    "password": "secret",
                    "sslmode": "require",
                },
            },
            headers=headers,
        )
        assert test.status_code == 200, test.text
        assert test.json()["ok"] is True

        resp = c.post(
            "/api/projects",
            json={
                "slug": "pg-campos",
                "nombre": "Base por campos",
                "provider": "postgres",
                "connection_fields": {
                    "host": "db.example.com",
                    "port": 5432,
                    "maintenance_db": "postgres",
                    "username": "alice",
                    "password": "secret",
                    "sslmode": "require",
                },
            },
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        project_id = resp.json()["id"]

        listado = c.get("/api/projects?provider=postgres", headers=headers).json()
        item = next(p for p in listado if p["slug"] == "pg-campos")
        assert item["connection_info"]["host"] == "db.example.com"
        assert item["connection_info"]["maintenance_db"] == "postgres"
        assert item["connection_info"]["username"] == "alice"
        assert item["connection_info"]["has_password"] is True
        assert "secret" not in str(item)

        stored = helpers.get_project(project_id, include_secret=True, owner_user_id=1)
        assert stored["connection_plain"].startswith("postgresql://alice:")
        assert "sslmode=require" in stored["connection_plain"]


def test_test_connection_endpoint(db, monkeypatch):
    from shared.presentation.app import app
    from modules.projects.infrastructure.providers import registry as providers

    monkeypatch.setattr(
        providers.postgres,
        "test_connection",
        lambda connection, timeout=15: ConnectionTest(
            ok=True, detalle="conexión correcta", host="h", database="db",
            server_version="18.6", latency_ms=1.2,
        ),
    )
    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")

    with TestClient(app) as c:
        headers = _login(c)

        resp = c.post(
            "/api/projects/test-connection",
            json={"connection": "postgresql://u:p@h:5432/db", "provider": "postgres"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["ok"] is True
        assert data["database"] == "db"
        assert data["server_version"] == "18.6"

        vacio = c.post(
            "/api/projects/test-connection",
            json={"connection": "", "provider": "postgres"},
            headers=headers,
        )
        assert vacio.status_code == 400


def test_actualizar_proyecto_postgres_con_campos_preserva_password(db, monkeypatch):
    from shared.presentation.app import app
    from modules.projects.infrastructure.providers import registry as providers
    import helpers

    monkeypatch.setattr(
        providers.postgres,
        "test_connection",
        lambda connection, timeout=15: ConnectionTest(
            ok=True, detalle="conexión correcta", host="h2", database="db2",
            server_version="18.6", latency_ms=1.0,
        ),
    )
    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")

    with TestClient(app) as c:
        headers = _login(c)
        created = c.post(
            "/api/projects",
            json={
                "slug": "pg-edit",
                "nombre": "Editable",
                "provider": "postgres",
                "connection_fields": {
                    "host": "old.host",
                    "port": 5432,
                    "maintenance_db": "olddb",
                    "username": "alice",
                    "password": "old-secret",
                    "sslmode": "require",
                },
            },
            headers=headers,
        ).json()
        project_id = created["id"]

        updated = c.put(
            f"/api/projects/{project_id}",
            json={
                "nombre": "Editable 2",
                "provider": "postgres",
                "project_ref": "",
                "connection_fields": {
                    "host": "new.host",
                    "port": 5433,
                    "maintenance_db": "newdb",
                    "username": "alice",
                    "password": "",
                    "sslmode": "verify-full",
                },
                "schedule": "",
                "activo": True,
                "backup_options": {"no_owner": True, "no_privileges": False},
            },
            headers=headers,
        )
        assert updated.status_code == 200, updated.text

        stored = helpers.get_project(project_id, include_secret=True, owner_user_id=1)
        assert stored["nombre"] == "Editable 2"
        assert "new.host:5433/newdb" in stored["connection_plain"]
        assert "sslmode=verify-full" in stored["connection_plain"]
        assert "old-secret" in stored["connection_plain"]
        assert stored["backup_options"] == {"no_owner": True, "no_privileges": False}


def test_crear_proyecto_device_acepta_campos_sin_password(db):
    from shared.presentation.app import app
    import helpers

    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")

    with TestClient(app) as c:
        headers = _login(c)
        response = c.post(
            "/api/projects",
            json={
                "nombre": "Base del teléfono",
                "provider": "postgres",
                "runner": "device",
                "connection_fields": {
                    "host": "db.example.invalid",
                    "port": 5432,
                    "maintenance_db": "app",
                    "username": "mobile_user",
                    "sslmode": "require",
                },
                "schedule": "",
            },
            headers=headers,
        )
        assert response.status_code == 200, response.text

    stored = helpers.get_project(response.json()["id"], include_secret=True, owner_user_id=1)
    assert stored["runner"] == "device"
    assert "mobile_user@db.example.invalid:5432/app" in stored["connection_plain"]
    assert "password" not in stored["connection_plain"]


def test_test_connection_con_campos_sin_password_usa_guardado(db, monkeypatch):
    from shared.presentation.app import app
    from modules.projects.infrastructure.providers import registry as providers

    seen = {}

    def fake_test(connection, timeout=15):
        seen["connection"] = connection
        return ConnectionTest(ok=True, detalle="ok", host="new.host", database="db", server_version="18.6", latency_ms=1.0)

    monkeypatch.setattr(providers.postgres, "test_connection", fake_test)
    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")

    with TestClient(app) as c:
        headers = _login(c)
        created = c.post(
            "/api/projects",
            json={
                "slug": "pg-test-edit",
                "nombre": "Test edit",
                "provider": "postgres",
                "connection_fields": {
                    "host": "old.host",
                    "port": 5432,
                    "maintenance_db": "db",
                    "username": "alice",
                    "password": "persisted-secret",
                    "sslmode": "prefer",
                },
            },
            headers=headers,
        ).json()

        resp = c.post(
            "/api/projects/test-connection",
            json={
                "provider": "postgres",
                "project_id": created["id"],
                "connection_fields": {
                    "host": "new.host",
                    "port": 5432,
                    "maintenance_db": "db",
                    "username": "alice",
                    "password": "",
                    "sslmode": "require",
                },
            },
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        assert "persisted-secret" in seen["connection"]
        assert "new.host" in seen["connection"]


def test_proyecto_device_no_guarda_password_y_servidor_no_lo_ejecuta(db, monkeypatch):
    from shared.presentation.app import app
    from modules.projects.infrastructure.providers import registry as providers
    import helpers

    def server_must_not_connect(*args, **kwargs):
        raise AssertionError("el servidor no debe comprobar conexiones device")

    monkeypatch.setattr(providers.postgres, "test_connection", server_must_not_connect)
    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")

    with TestClient(app) as c:
        headers = _login(c)
        created = c.post(
            "/api/projects",
            json={
                "slug": "pg-device",
                "nombre": "Base del dispositivo",
                "provider": "postgres",
                "runner": "device",
                "connection_fields": {
                    "host": "192.168.1.20",
                    "port": 5432,
                    "maintenance_db": "app",
                    "username": "alice",
                    "password": "solo-en-android",
                    "sslmode": "disable",
                },
            },
            headers=headers,
        )
        assert created.status_code == 200, created.text
        project_id = created.json()["id"]

        project = c.get(f"/api/projects/{project_id}", headers=headers).json()
        stored = helpers.get_project(project_id, include_secret=True, owner_user_id=1)
        assert project["runner"] == "device"
        assert project["connection_info"]["has_password"] is False
        assert "solo-en-android" not in str(project)
        assert "solo-en-android" not in stored["connection_plain"]

        status = c.get(f"/api/projects/{project_id}/connection", headers=headers)
        assert status.status_code == 200
        assert status.json()["estado"] == "sin_comprobar"

        tested = c.post(
            "/api/projects/test-connection",
            json={
                "runner": "device",
                "connection_fields": {
                    "host": "192.168.1.20",
                    "port": 5432,
                    "maintenance_db": "app",
                    "username": "alice",
                    "password": "solo-en-android",
                },
            },
            headers=headers,
        )
        assert tested.status_code == 400
        assert "Android" in tested.json()["detail"]

        queued = c.post(
            f"/api/projects/{project_id}/backup-jobs",
            headers={**headers, "Idempotency-Key": "device-project"},
        )
        assert queued.status_code == 400
        assert "Android" in queued.json()["detail"]


def test_subida_de_backup_device_se_registra_en_historial(db, monkeypatch):
    from shared.presentation.app import app
    from modules.backups.domain.entities import BackupResult
    from modules.backups.infrastructure import runner as backup_runner

    monkeypatch.setattr(
        backup_runner,
        "store_device_dump",
        lambda source, project_id, slug, device_request_key=None: BackupResult(
            ok=True, tamaño_archivo=1234, ruta_archivo="/tmp/test.dump.enc"
        ),
    )
    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")
    with TestClient(app) as c:
        headers = _login(c)
        created = c.post(
            "/api/projects",
            json={
                "slug": "pg-device-upload",
                "nombre": "Base del teléfono",
                "provider": "postgres",
                "runner": "device",
                "connection_fields": {
                    "host": "100.64.0.1", "port": 5432, "maintenance_db": "app",
                    "username": "alice", "password": "solo-en-android", "sslmode": "disable",
                },
            },
            headers=headers,
        )
        project_id = created.json()["id"]
        upload_headers = {
            **headers,
            "Content-Type": "application/octet-stream",
            "X-Pg-Dump-Version": "pg_dump 18.7",
            "Idempotency-Key": "android-backup-request-0001",
        }
        response = c.post(f"/api/projects/{project_id}/device-backups", content=b"fake custom dump", headers=upload_headers)
        assert response.status_code == 201, response.text
        retried = c.post(f"/api/projects/{project_id}/device-backups", content=b"same request", headers=upload_headers)
        assert retried.status_code == 201, retried.text
        assert retried.json()["history_id"] == response.json()["history_id"]
        history = c.get(f"/api/projects/{project_id}/history", headers=headers).json()
        assert len(history["rows"]) == 1
        assert history["rows"][0]["origen"] == "device"
        assert history["rows"][0]["resultado"] == "ok"
