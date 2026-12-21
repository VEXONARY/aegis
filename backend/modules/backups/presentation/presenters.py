"""Backups → dicts con la forma exacta que hoy devuelve la API."""

from __future__ import annotations

from pathlib import Path

from modules.backups.domain.entities import BackupJob, BackupRecord
from shared.infrastructure.config import settings


def job(j: BackupJob, *, with_slug: bool = True) -> dict:
    """Trabajo de backup. Al encolarlo la respuesta no lleva `slug`."""
    data = {
        "id": j.id,
        "project_id": j.project_id,
        "requested_by": j.requested_by,
        "idempotency_key": j.idempotency_key,
        "status": j.status,
        "created_at": j.created_at,
        "started_at": j.started_at,
        "finished_at": j.finished_at,
        "history_id": j.history_id,
        "detail": j.detail,
    }
    if with_slug:
        data["slug"] = j.slug
    return data


def listed_backup(r: BackupRecord) -> dict:
    """Fila de `GET /api/backups` (con proyecto y ruta relativa a BACKUP_DIR)."""
    return {
        "id": r.id,
        "project_id": r.project_id,
        "fecha": r.fecha,
        "tamaño_archivo": r.tamaño_archivo,
        "resultado": r.resultado,
        "ruta_archivo": _relative_ruta(r.ruta_archivo),
        "detalle": r.detalle,
        "slug": r.slug,
        "origen": r.origen,
    }


def history_row(r: BackupRecord) -> dict:
    """Fila del historial de un proyecto."""
    return {
        "id": r.id,
        "fecha": r.fecha,
        "tamaño_archivo": r.tamaño_archivo,
        "resultado": r.resultado,
        "ruta_archivo": _history_ruta(r.ruta_archivo),
        "detalle": r.detalle,
        "origen": r.origen,
    }


def _relative_ruta(ruta: str | None) -> str | None:
    """Expone la ruta RELATIVA a BACKUP_DIR: no se filtran rutas absolutas del
    servidor (estructura interna) a los clientes."""
    if not ruta:
        return ruta
    base = Path(settings().backup_dir)
    path = Path(ruta)
    if path.is_absolute():
        try:
            return path.relative_to(base).as_posix()
        except ValueError:
            pass
    return path.name


def _history_ruta(ruta: str | None) -> str | None:
    if not ruta:
        return ruta
    path = Path(ruta)
    try:
        return path.resolve().relative_to(Path(settings().backup_dir).resolve()).as_posix()
    except (OSError, ValueError):
        return path.name
