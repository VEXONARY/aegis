"""Entidades del contexto de backups."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class BackupJob:
    """Fila de `backup_jobs`: un backup pedido desde la app.

    `slug` solo viene relleno cuando la lectura cruza con `projects`.
    """

    id: str
    project_id: int
    requested_by: int | None
    idempotency_key: str
    status: str
    created_at: str
    started_at: str | None
    finished_at: str | None
    history_id: int | None
    detail: str | None
    slug: str | None = None


@dataclass(frozen=True, slots=True)
class BackupRecord:
    """Fila de `backup_history`: el resultado de un backup.

    `slug` solo viene relleno cuando la lectura cruza con `projects`.
    """

    id: int
    project_id: int
    fecha: str
    tamaño_archivo: float | None
    resultado: str
    ruta_archivo: str | None
    detalle: str | None
    slug: str | None = None
    origen: str = "server"


@dataclass(frozen=True, slots=True)
class BackupPage:
    records: list[BackupRecord]
    total: int


@dataclass(frozen=True, slots=True)
class BackupResult:
    """Lo que devuelve el motor de backups (`pg_dump` + verificación + cifrado)."""

    ok: bool
    detalle: str = ""
    tamaño_archivo: float | None = None
    ruta_archivo: str | None = None
    tamaño_sql: float | None = None
    ruta_sql: str | None = None
    duracion_seg: float = 0.0
    exit_code: int | None = None
    archivos_eliminados: list[str] = field(default_factory=list)
