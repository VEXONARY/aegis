"""Repositorio PostgreSQL de `backup_jobs` (la cola de backups pedidos desde la app)."""

from __future__ import annotations

from uuid import uuid4

from modules.backups.domain.entities import BackupJob
from shared.domain.errors import Conflict
from shared.infrastructure import database as db


class PostgresBackupJobRepository:
    def create(self, project_id: int, requested_by: int, idempotency_key: str) -> BackupJob:
        job_id = uuid4().hex
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO backup_jobs (id, project_id, requested_by, idempotency_key, status)
                VALUES (?, ?, ?, ?, 'queued')
                ON CONFLICT (requested_by, idempotency_key) DO NOTHING
                """,
                (job_id, project_id, requested_by, idempotency_key),
            )
            row = conn.execute(
                "SELECT * FROM backup_jobs WHERE requested_by = ? AND idempotency_key = ?",
                (requested_by, idempotency_key),
            ).fetchone()
        if row["project_id"] != project_id:
            raise Conflict("La clave idempotente ya se usó para otro proyecto.")
        return _to_job(row)

    def get(self, job_id: str, owner_user_id: int | None = None) -> BackupJob | None:
        sql = """SELECT j.*, p.slug FROM backup_jobs j
                 JOIN projects p ON p.id = j.project_id WHERE j.id = ?"""
        params: tuple = (job_id,)
        if owner_user_id is not None:
            sql += " AND p.owner_user_id = ?"
            params += (owner_user_id,)
        row = db.fetch_one(sql, params)
        return _to_job(row) if row else None

    def claim_next(self) -> BackupJob | None:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT id FROM backup_jobs WHERE status = 'queued' ORDER BY created_at, id LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            changed = conn.execute(
                """UPDATE backup_jobs SET status = 'running', started_at = datetime('now')
                   WHERE id = ? AND status = 'queued'""",
                (row['id'],),
            ).rowcount
            if not changed:
                return None
            job = conn.execute("SELECT * FROM backup_jobs WHERE id = ?", (row['id'],)).fetchone()
        return _to_job(job)

    def finish(self, job_id: str, status: str, detail: str, history_id: int | None) -> None:
        db.execute(
            """UPDATE backup_jobs SET status = ?, detail = ?, history_id = ?,
               finished_at = datetime('now') WHERE id = ?""",
            (status, detail, history_id, job_id),
        )

    def interrupt_running(self) -> int:
        with db.connect() as conn:
            cur = conn.execute(
                """UPDATE backup_jobs SET status = 'interrupted',
                   finished_at = datetime('now'),
                   detail = 'El proceso terminó durante la ejecución.'
                   WHERE status = 'running'"""
            )
            return cur.rowcount


def _to_job(row) -> BackupJob:
    return BackupJob(
        id=row["id"],
        project_id=row["project_id"],
        requested_by=row["requested_by"],
        idempotency_key=row["idempotency_key"],
        status=row["status"],
        created_at=row["created_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        history_id=row["history_id"],
        detail=row["detail"],
        slug=row.get("slug"),
    )
