"""BackupsModule: backups pedidos desde la app y programados, su historial,
la descarga de copias, la copia fuera del sitio y la purga de retención.

imports:     SharedModule, AuditModule (log_action, purge_audit),
             IdentityModule (purge_sessions, purge_identity),
             ProjectsModule (get_project, get_backup_target, list_active_projects)
providers:   repositorios PostgreSQL de trabajos e historial, motor pg_dump,
             copia S3, archivos bajo BACKUP_DIR
exports:     los casos de uso de /api/backups y /api/projects/{id}/...;
             requested_jobs_worker() (worker que main.py lanza como tarea);
             purge_retention, sweep_plaintext, sync_offsite y
             mark_interrupted_jobs (arranque)
             y scheduler (main.py lo enlaza con APScheduler; app_module.py lo
             conecta con el ScheduleSync de projects)
controller:  presentation/controller.py (/api/backups) y
             presentation/project_controller.py (/api/projects/{id}/backup-jobs
             e /history)
"""

from __future__ import annotations

from collections.abc import Coroutine

from modules.audit.audit_module import AuditModule
from modules.backups.application.ports import (
    BackupFiles,
    BackupHistoryRepository,
    BackupJobRepository,
    BackupRunner,
    OffsiteStorage,
)
from modules.backups.application.use_cases.download_backup import DownloadBackup
from modules.backups.application.use_cases.enqueue_backup import EnqueueBackup
from modules.backups.application.use_cases.get_job import GetBackupJob
from modules.backups.application.use_cases.list_backups import ListBackups
from modules.backups.application.use_cases.mark_interrupted_jobs import MarkInterruptedJobs
from modules.backups.application.use_cases.project_history import ProjectHistory
from modules.backups.application.use_cases.receive_device_backup import ReceiveDeviceBackup
from modules.backups.application.use_cases.purge_retention import PurgeRetention
from modules.backups.application.use_cases.run_requested_jobs import RunNextRequestedJob
from modules.backups.application.use_cases.run_scheduled_backup import RunScheduledBackup
from modules.backups.application.use_cases.sweep_plaintext_backups import SweepPlaintextBackups
from modules.backups.application.use_cases.sync_offsite import SyncOffsite
from modules.backups.infrastructure.backup_files import LocalBackupFiles
from modules.backups.infrastructure.backup_history_repository import PostgresBackupHistoryRepository
from modules.backups.infrastructure.backup_jobs_repository import PostgresBackupJobRepository
from modules.backups.infrastructure import requested_jobs
from modules.backups.infrastructure.offsite import S3OffsiteStorage
from modules.backups.infrastructure.runner import DeviceBackupFileStore, PgDumpBackupRunner
from modules.backups.infrastructure.scheduler import ApschedulerBackupScheduler
from modules.backups.presentation import controller, project_controller
from modules.identity.identity_module import IdentityModule
from modules.projects.projects_module import ProjectsModule
from shared.infrastructure.config import settings
from shared.shared_module import SharedModule


class BackupsModule:
    def __init__(self, shared: SharedModule, audit: AuditModule, identity: IdentityModule,
                 projects: ProjectsModule) -> None:
        log_action = audit.log_action
        cfg = settings()

        # --- providers ---
        jobs: BackupJobRepository = PostgresBackupJobRepository()
        history: BackupHistoryRepository = PostgresBackupHistoryRepository()
        runner: BackupRunner = PgDumpBackupRunner()
        offsite: OffsiteStorage = S3OffsiteStorage()
        files: BackupFiles = LocalBackupFiles()

        # --- exports ---
        self.enqueue_backup = EnqueueBackup(projects.get_project, jobs, log_action)
        self.get_job = GetBackupJob(jobs)
        self.list_backups = ListBackups(history)
        self.download_backup = DownloadBackup(history, files, log_action)
        self.receive_device_backup = ReceiveDeviceBackup(
            projects.get_project, history, log_action, offsite, DeviceBackupFileStore()
        )
        self.project_history = ProjectHistory(projects.get_project, history)
        self.run_next_requested_job = RunNextRequestedJob(
            jobs, projects.get_backup_target, runner, history, log_action, offsite
        )
        self.run_scheduled_backup = RunScheduledBackup(
            projects.get_backup_target, runner, history, log_action, offsite
        )
        self.scheduler = ApschedulerBackupScheduler(
            projects.list_active_projects, self.run_scheduled_backup.execute
        )
        self.purge_retention = PurgeRetention(
            audit.purge_audit, history, identity.purge_sessions, identity.purge_identity,
            audit_days=cfg.audit_retention_days, history_days=cfg.history_retention_days,
        )
        self.sweep_plaintext = SweepPlaintextBackups(files)
        self.sync_offsite = SyncOffsite(offsite)
        self.mark_interrupted_jobs = MarkInterruptedJobs(jobs)

        # --- controller ---
        self.router = controller.router
        self.project_router = project_controller.router

    def requested_jobs_worker(self) -> Coroutine[None, None, None]:
        """Bucle del worker de backups pedidos desde la app: ejecuta el
        siguiente trabajo en cola sin fin (main.py lo lanza como tarea)."""
        return requested_jobs.run_forever(self.run_next_requested_job.execute)
