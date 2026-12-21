"""Arranque: `prepare()` deja la base lista y `main` se puede importar."""

from __future__ import annotations


def test_prepare_contra_base_de_pruebas(db, monkeypatch):
    monkeypatch.setenv("OFFSITE_ENABLED", "false")
    import shared.infrastructure.config as cfg

    cfg._settings = None
    from app_module import get_app_module, prepare
    from modules.backups.infrastructure import offsite

    monkeypatch.setattr(offsite, "sync_new_backups",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("offsite desactivado")))
    owner = db.execute(
        "INSERT INTO app_users (username, password_hash, rol) VALUES ('ana', 'x', 'admin')"
    )
    account = db.execute(
        "INSERT INTO accounts (nombre, provider, pat_encrypted, owner_user_id) VALUES ('A', 'postgres', '', ?)",
        (owner,),
    )
    project = db.execute(
        "INSERT INTO projects (slug, nombre, account_id, connection_encrypted, provider, owner_user_id) "
        "VALUES ('ventas', 'Ventas', ?, 'x', 'postgres', ?)",
        (account, owner),
    )
    db.execute(
        "INSERT INTO backup_jobs (id, project_id, requested_by, idempotency_key, status) "
        "VALUES ('j1', ?, ?, 'k1', 'running')",
        (project, owner),
    )

    prepare()

    job = db.fetch_one("SELECT status, detail, finished_at FROM backup_jobs WHERE id = 'j1'")
    assert job["status"] == "interrupted"
    assert job["detail"] == "El proceso terminó durante la ejecución."
    assert job["finished_at"]
    assert get_app_module().backups is not None


def test_main_importa():
    import main

    assert callable(main.run)


def test_app_module_conecta_schedule_sync_con_el_scheduler_de_backups(monkeypatch):
    """Projects no conoce a backups: el relé `schedule_sync` lo conecta la
    composición. Un cambio de programación en projects llega al scheduler."""
    from app_module import AppModule

    m = AppModule()
    llamadas: list[str] = []
    monkeypatch.setattr(m.backups.scheduler, "resync", lambda: llamadas.append("resync"))

    m.projects.schedule_sync.resync()

    assert llamadas == ["resync"]
