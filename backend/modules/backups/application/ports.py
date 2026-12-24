"""Puertos del contexto de backups."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Protocol

from modules.backups.domain.entities import BackupJob, BackupPage, BackupRecord, BackupResult
from modules.projects.domain.entities import Project


class BackupJobRepository(Protocol):
    def create(self, project_id: int, requested_by: int, idempotency_key: str) -> BackupJob:
        """Encola el trabajo, o devuelve el que ya existe con esa clave.

        Lanza `Conflict` si la clave ya se usó para otro proyecto.
        """
        ...

    def get(self, job_id: str, owner_user_id: int | None = None) -> BackupJob | None:
        """Con `owner_user_id`, solo si el proyecto es de ese usuario (incluye el slug)."""
        ...

    def claim_next(self) -> BackupJob | None:
        """Pasa el trabajo en cola más antiguo a `running` y lo devuelve."""
        ...

    def finish(self, job_id: str, status: str, detail: str, history_id: int | None) -> None: ...

    def interrupt_running(self) -> int:
        """Marca como `interrupted` los trabajos que quedaron en `running`."""
        ...


class BackupHistoryRepository(Protocol):
    def record(
        self,
        project_id: int,
        resultado: str,
        tamaño_archivo: float | None = None,
        ruta_archivo: str | None = None,
        detalle: str | None = None,
        origen: str = "server",
        device_request_key: str | None = None,
    ) -> int: ...

    def find_device_request(self, project_id: int, device_request_key: str) -> int | None: ...

    def recent(self, project_id: int, limit: int = 10) -> list[BackupRecord]: ...

    def counts_by_result(self, project_id: int) -> dict[str, int]: ...

    def get_for_owner(self, backup_id: int, owner_user_id: int) -> BackupRecord | None:
        """La copia si su proyecto es de ese usuario (incluye el slug)."""
        ...

    def page_for_owner(self, owner_user_id: int, limit: int, offset: int) -> BackupPage:
        """Copias de los proyectos del usuario, las más recientes primero (con slug)."""
        ...

    def purge_older_than(self, days: int) -> int: ...


class BackupRunner(Protocol):
    def run(self, project: Project, connection: str) -> BackupResult:
        """Ejecuta el backup completo. Nunca lanza: los fallos van en el resultado."""
        ...


class DeviceBackupStore(Protocol):
    def store(
        self, source: Path, project_id: int, slug: str, device_request_key: str | None = None
    ) -> BackupResult: ...


class OffsiteStorage(Protocol):
    def sync_new_backups(self, report_errors: bool = True) -> dict:
        """Sube las copias cifradas nuevas; resumen con `enabled`, `uploaded`, `errors`..."""
        ...


class BackupFiles(Protocol):
    """Archivos de backup cifrados bajo BACKUP_DIR."""

    def find_dump(self, ruta_archivo: str | None) -> Path | None:
        """El `.dump.enc` guardado, si existe y está dentro de BACKUP_DIR."""
        ...

    def find_artifact(self, dump: Path, file_format: str) -> Path | None:
        """El archivo del formato pedido (`dump` o `sql`) junto al dump, si existe."""
        ...

    def decrypted_chunks(self, artifact: Path) -> Iterator[bytes]: ...

    def sweep_plaintext(self) -> list[str]:
        """Borra restos sin cifrar y devuelve sus rutas."""
        ...
