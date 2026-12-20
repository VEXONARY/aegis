"""Descarga de copias: contenido descifrado y nombre de archivo legible."""

import re
from urllib.parse import unquote

from fastapi.testclient import TestClient

from services.app_users import create_app_user


def test_descarga_devuelve_la_copia_con_un_nombre_legible(db, tmp_path):
    from shared.presentation.app import app
    from shared.infrastructure import crypto
    from shared.infrastructure.config import settings
    from services import backup_history, projects

    owner = create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")
    project_id = projects.create_project(
        "ventas", "Ventas", None, "postgresql://user:secret@db.example.com/postgres",
        provider="postgres", owner_user_id=owner,
    )
    backup_dir = settings().backup_dir
    backup_dir.mkdir(parents=True, exist_ok=True)
    plain = tmp_path / "copia.dump"
    plain.write_bytes(b"PGDMP contenido de prueba")
    encrypted = backup_dir / "ventas_prueba.dump.enc"
    crypto.encrypt_file(plain, encrypted)
    backup_id = backup_history.record(project_id, "ok", ruta_archivo=str(encrypted))

    with TestClient(app) as client:
        token = client.post(
            "/api/auth/login", json={"email": "admin@ejemplo.com", "password": "AdminPass-12345"}
        ).json()["access_token"]
        resp = client.get(
            f"/api/backups/{backup_id}/download", headers={"Authorization": f"Bearer {token}"}
        )

    assert resp.status_code == 200
    assert resp.content == b"PGDMP contenido de prueba"
    filename = unquote(resp.headers["content-disposition"].split("''", 1)[1])
    # Sin microsegundos ni zona horaria: «ventas_2026-12-14_2331.dump».
    assert re.fullmatch(r"ventas_\d{4}-\d{2}-\d{2}_\d{4}\.dump", filename), filename
