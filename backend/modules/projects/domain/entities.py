"""Entidades del contexto de proyectos (bases PostgreSQL respaldadas)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Project:
    """Proyecto listo para mostrar: la conexión solo viaja enmascarada.

    La cadena en claro se pide aparte con `ProjectRepository.get_connection`.
    """

    id: int
    slug: str
    nombre: str
    provider: str
    account_id: int
    account_nombre: str | None
    project_ref: str
    schedule: str | None
    backup_options: dict
    activo: bool
    owner_user_id: int | None
    created_at: str
    connection_masked: str
    connection_info: dict
    ultimo_backup: str | None
    ultimo_tamano: float | None
    runner: str = "server"


@dataclass(frozen=True, slots=True)
class BackupTarget:
    """Lo que necesita un backup: el proyecto y su conexión en claro."""

    project: Project
    connection: str


@dataclass(frozen=True, slots=True)
class ProjectRecord:
    """Fila de `projects` tal como se guarda, para editarla.

    `connection_sealed` y `backup_options_raw` son opacos: se conservan sin
    descifrar ni reinterpretar cuando la edición no los cambia.
    """

    id: int
    slug: str
    nombre: str
    provider: str
    account_id: int
    project_ref: str
    schedule: str | None
    activo: bool
    owner_user_id: int | None
    connection_sealed: str
    backup_options_raw: str | None
    runner: str = "server"


@dataclass(frozen=True, slots=True)
class ConnectionTest:
    ok: bool
    detalle: str = ""
    host: str | None = None
    database: str | None = None
    server_version: str | None = None
    latency_ms: float | None = None
    # False cuando no se pudo comprobar de verdad (p. ej. falta psql en el servidor).
    checked: bool = True
