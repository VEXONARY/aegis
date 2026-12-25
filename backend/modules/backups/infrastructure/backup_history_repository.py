"""Repositorio PostgreSQL de `backup_history` (resultado de cada backup)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from modules.backups.domain.entities import BackupPage, BackupRecord
from shared.infrastructure import database as db


class PostgresBackupHistoryRepository:
    def record(
        self,
        project_id: int,
        resultado: str,
        tamaño_archivo: float | None = None,
        ruta_archivo: str | None = None,
        detalle: str | None = None,
        origen: str = "server",
        device_request_key: str | None = None,
    ) -> int:
        if device_request_key:
            row = db.fetch_one(
                """
                INSERT INTO backup_history
                    (project_id, tamaño_archivo, resultado, ruta_archivo, detalle, origen, device_request_key)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (project_id, device_request_key) WHERE device_request_key IS NOT NULL
                DO UPDATE SET
                    fecha = EXCLUDED.fecha,
                    tamaño_archivo = EXCLUDED.tamaño_archivo,
                    resultado = EXCLUDED.resultado,
                    ruta_archivo = EXCLUDED.ruta_archivo,
                    detalle = EXCLUDED.detalle,
                    origen = EXCLUDED.origen
                RETURNING id
                """,
                (project_id, tamaño_archivo, resultado, ruta_archivo, detalle, origen, device_request_key),
            )
            return int(row["id"])
        return db.execute(
            """
            INSERT INTO backup_history (project_id, tamaño_archivo, resultado, ruta_archivo, detalle, origen)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (project_id, tamaño_archivo, resultado, ruta_archivo, detalle, origen),
        )

    def find_device_request(self, project_id: int, device_request_key: str) -> int | None:
        row = db.fetch_one(
            """
            SELECT id FROM backup_history
            WHERE project_id = ? AND device_request_key = ? AND origen = 'device'
            """,
            (project_id, device_request_key),
        )
        return int(row["id"]) if row is not None else None

    def recent(self, project_id: int, limit: int = 10) -> list[BackupRecord]:
        return [
            _to_record(r)
            for r in db.fetch_all(
                """
                SELECT * FROM backup_history
                WHERE project_id = ?
                ORDER BY fecha DESC, id DESC
                LIMIT ?
                """,
                (project_id, limit),
            )
        ]

    def counts_by_result(self, project_id: int) -> dict[str, int]:
        rows = db.fetch_all(
            "SELECT resultado, COUNT(*) AS c FROM backup_history WHERE project_id = ? GROUP BY resultado",
            (project_id,),
        )
        return {row["resultado"]: row["c"] for row in rows}

    def get_for_owner(self, backup_id: int, owner_user_id: int) -> BackupRecord | None:
        row = db.fetch_one(
            """SELECT bh.*, p.slug FROM backup_history bh
               JOIN projects p ON p.id = bh.project_id
               WHERE bh.id = ? AND p.owner_user_id = ?""",
            (backup_id, owner_user_id),
        )
        return _to_record(row) if row is not None else None

    def page_for_owner(self, owner_user_id: int, limit: int, offset: int) -> BackupPage:
        rows = db.fetch_all(
            """
            SELECT bh.*, p.slug
            FROM backup_history bh JOIN projects p ON p.id = bh.project_id
            WHERE p.owner_user_id = ?
            ORDER BY bh.fecha DESC, bh.id DESC
            LIMIT ? OFFSET ?
            """,
            (owner_user_id, limit, offset),
        )
        total = db.fetch_one(
            "SELECT COUNT(*) AS c FROM backup_history bh JOIN projects p ON p.id = bh.project_id "
            "WHERE p.owner_user_id = ?",
            (owner_user_id,),
        )
        return BackupPage(records=[_to_record(r) for r in rows], total=total["c"] if total else 0)

    def purge_older_than(self, days: int) -> int:
        """Borra historial anterior a `days` días. Devuelve nº borrado."""
        # `fecha` se guarda en UTC; el corte de retención debe calcularse en UTC
        # (naive) para comparar con las cadenas almacenadas por PostgreSQL.
        cutoff = (
            datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
        ).strftime("%Y-%m-%d %H:%M:%S")
        with db.connect() as conn:
            cur = conn.execute("DELETE FROM backup_history WHERE fecha < ?", (cutoff,))
            return cur.rowcount


def _to_record(row) -> BackupRecord:
    return BackupRecord(
        id=row["id"],
        project_id=row["project_id"],
        fecha=row["fecha"],
        tamaño_archivo=row["tamaño_archivo"],
        resultado=row["resultado"],
        ruta_archivo=row["ruta_archivo"],
        detalle=row["detalle"],
        slug=row.get("slug"),
        origen=row.get("origen", "server"),
    )
