"""Puertos del contexto de proyectos."""

from __future__ import annotations

from typing import Protocol

from modules.projects.domain.entities import ConnectionTest, Project, ProjectRecord


class ProjectRepository(Protocol):
    """Con `owner_user_id`, cada operación se limita a los proyectos de ese usuario."""

    def add(
        self,
        *,
        slug: str,
        nombre: str,
        provider: str,
        account_id: int,
        connection_sealed: str,
        project_ref: str,
        backup_options: str | None,
        schedule: str | None,
        owner_user_id: int | None,
        runner: str = "server",
    ) -> int: ...

    def get(self, project_id: int, owner_user_id: int | None = None) -> Project | None: ...

    def get_by_slug(self, slug: str) -> Project | None: ...

    def list(
        self,
        only_active: bool = True,
        provider: str | None = None,
        owner_user_id: int | None = None,
    ) -> list[Project]:
        """Ordenados por slug."""
        ...

    def get_record(self, project_id: int, owner_user_id: int | None = None) -> ProjectRecord | None: ...

    def slug_owner(self, slug: str) -> tuple[int, int | None] | None:
        """(id, owner_user_id) del proyecto que usa ese slug."""
        ...

    def slug_taken(self, slug: str, exclude_id: int | None = None) -> bool: ...

    def update(
        self,
        project_id: int,
        *,
        slug: str,
        nombre: str,
        provider: str,
        account_id: int,
        connection_sealed: str,
        project_ref: str,
        backup_options: str | None,
        activo: int,
        schedule: str | None,
        runner: str = "server",
    ) -> None: ...

    def soft_delete(self, project_id: int, archived_slug: str, owner_user_id: int | None) -> None: ...

    def restore(self, project_id: int, slug: str, owner_user_id: int | None) -> None: ...

    def get_connection(self, project_id: int, owner_user_id: int | None = None) -> str | None:
        """Cadena de conexión en claro, o None si el proyecto no existe."""
        ...


class ProviderGateway(Protocol):
    def build_dsn(
        self,
        *,
        host: str,
        port,
        dbname: str,
        username: str | None,
        password: str | None,
        sslmode: str | None,
    ) -> str:
        """URI PostgreSQL desde campos tipo pgAdmin; ValueError si no es válida."""
        ...

    def stored_password(self, dsn: str) -> str | None:
        """Contraseña de una URI guardada; ValueError si no se puede leer."""
        ...

    def test_connection(
        self, provider: str | None, dsn: str, timeout: int | None = None
    ) -> ConnectionTest:
        """Prueba la conexión con el proveedor indicado (PostgreSQL si no se conoce)."""
        ...

    def list_supabase_projects(self, pat: str) -> list[dict]:
        """Proyectos del PAT; InvalidInput con mensaje amigable si Supabase lo rechaza."""
        ...

    def get_supabase_connection(
        self, pat: str, ref: str, mode: str, password: str | None
    ) -> str | None: ...

    def test_supabase_connection(self, dsn: str) -> tuple[bool, str]: ...


class ConnectionRateLimiter(Protocol):
    def allow(self, user_id: int) -> bool:
        """Registra una prueba del usuario; False si supera el límite."""
        ...


class ScheduleValidator(Protocol):
    def check(self, expr: str) -> None:
        """Lanza una excepción con el motivo si el cron no es válido."""
        ...


class ScheduleSync(Protocol):
    def resync(self) -> None:
        """Reconstruye los backups programados tras un cambio de proyectos."""
        ...
