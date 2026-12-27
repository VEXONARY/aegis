"""Señales públicas de instancia, readiness y modo de mantenimiento."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_and_instance_info_are_public_and_safe(monkeypatch):
    import shared.infrastructure.config as cfg
    from shared.presentation.app import create_app

    monkeypatch.delenv("MAINTENANCE_MODE", raising=False)
    monkeypatch.delenv("INSTANCE_ID", raising=False)
    monkeypatch.delenv("INSTANCE_ID_FILE", raising=False)
    monkeypatch.setattr(cfg, "_settings", None)

    with TestClient(create_app()) as client:
        health = client.get("/api/health")
        instance = client.get("/api/instance")

    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert instance.status_code == 200
    assert instance.json()["instance_id"] is None
    assert instance.json()["api_compatibility"] == 1
    assert instance.json()["api_version"]
    assert "public_registration_enabled" not in instance.json()
    assert instance.json()["maintenance_mode"] is False
    assert client.post("/api/auth/register", json={}).status_code == 404


def test_readiness_reports_database_migrations_storage_and_dump_tools(monkeypatch, tmp_path):
    import shared.infrastructure.config as cfg
    import shared.presentation.app as app_module
    from shared.presentation.app import create_app

    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    monkeypatch.setenv("BACKUP_DIR", str(backup_dir))
    monkeypatch.setattr(cfg, "_settings", None)
    versions = sorted(
        path.stem.split("_", 1)[0]
        for path in (cfg.PROJECT_ROOT / "db" / "migrations" / "postgres").glob("*.sql")
    )
    monkeypatch.setattr(app_module.db_core, "fetch_one", lambda _sql: {"ready": 1})
    monkeypatch.setattr(
        app_module.db_core,
        "fetch_all",
        lambda _sql: [{"version": version} for version in versions],
    )
    monkeypatch.setattr(app_module.shutil, "which", lambda _name: "/usr/bin/available")

    with TestClient(create_app()) as client:
        response = client.get("/api/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {
            "database": "ok",
            "migrations": "ok",
            "storage": "ok",
            "pg_dump": "ok",
            "pg_restore": "ok",
        },
    }


def test_migracion_de_email_auth_elimina_solo_tablas_de_codigos(db):
    from helpers import create_app_user

    user_id = create_app_user("usuario-local", "Clave-Segura-123", email="legacy@example.test")
    for table in ("email_verifications", "password_resets", "password_reset_requests"):
        row = db.fetch_one("SELECT to_regclass(?) AS name", (f"identity.{table}",))
        assert row["name"] is None
    assert db.fetch_one("SELECT id FROM app_users WHERE id = ?", (user_id,)) is not None


def test_init_db_migra_idempotencia_device_en_bd_existente(db):
    db.execute("DROP INDEX IF EXISTS backups.idx_backup_history_device_request")
    db.execute("ALTER TABLE backups.backup_history DROP COLUMN device_request_key")
    db.execute("DELETE FROM public.schema_migrations WHERE version = '0009'")

    db.init_db()

    column = db.fetch_one(
        "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
        "WHERE table_schema = 'backups' AND table_name = 'backup_history' "
        "AND column_name = 'device_request_key') AS present"
    )
    index = db.fetch_one(
        "SELECT to_regclass('backups.idx_backup_history_device_request') "
        "IS NOT NULL AS present"
    )
    assert column["present"] is True
    assert index["present"] is True


def test_maintenance_mode_blocks_mutations_but_keeps_diagnostics(monkeypatch):
    import shared.infrastructure.config as cfg
    from shared.presentation.app import create_app

    monkeypatch.setenv("MAINTENANCE_MODE", "true")
    monkeypatch.setattr(cfg, "_settings", None)

    with TestClient(create_app()) as client:
        diagnostic = client.get("/api/instance")
        mutation = client.post("/api/auth/login", json={})

    assert diagnostic.status_code == 200
    assert diagnostic.json()["maintenance_mode"] is True
    assert mutation.status_code == 503
    assert mutation.headers["retry-after"] == "120"
