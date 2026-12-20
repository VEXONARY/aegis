"""Repositorio PostgreSQL de `audit_log`."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from domain.audit.entities import AuditEntry
from infrastructure.persistence.postgres import database as db


class PostgresAuditRepository:
    def add(self, accion, resultado, app_user_id, project_id, detalle) -> None:
        db.execute(
            """
            INSERT INTO audit_log (app_user_id, project_id, accion, resultado, detalle)
            VALUES (?, ?, ?, ?, ?)
            """,
            (app_user_id, project_id, accion, resultado, detalle),
        )

    def list(self, limit, offset, owner_user_id) -> list[AuditEntry]:
        sql = """
            SELECT a.*,
                   w.username AS app_user,
                   p.slug     AS project_slug
            FROM audit_log a
            LEFT JOIN app_users  w ON w.id = a.app_user_id
            LEFT JOIN projects   p ON p.id = a.project_id
        """
        params: tuple = ()
        if owner_user_id is not None:
            sql += (
                " WHERE p.owner_user_id = ? "
                "OR (a.project_id IS NULL AND a.app_user_id = ?) "
            )
            params = (owner_user_id, owner_user_id)
        sql += """
            ORDER BY a.timestamp DESC, a.id DESC
            LIMIT ? OFFSET ?
            """
        rows = db.fetch_all(sql, params + (limit, offset))
        return [_to_entry(r) for r in rows]

    def count(self, owner_user_id) -> int:
        if owner_user_id is None:
            row = db.fetch_one("SELECT COUNT(*) AS c FROM audit_log")
        else:
            row = db.fetch_one(
                "SELECT COUNT(*) AS c FROM audit_log a "
                "LEFT JOIN projects p ON p.id = a.project_id "
                "WHERE p.owner_user_id = ? "
                "OR (a.project_id IS NULL AND a.app_user_id = ?)",
                (owner_user_id, owner_user_id),
            )
        return row["c"] if row else 0

    def purge_older_than(self, days) -> int:
        # `timestamp` se guarda en UTC; el corte de retención debe calcularse en UTC
        # (naive) para comparar con las cadenas almacenadas por PostgreSQL.
        cutoff = (
            datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
        ).strftime("%Y-%m-%d %H:%M:%S")
        with db.connect() as conn:
            cur = conn.execute("DELETE FROM audit_log WHERE timestamp < ?", (cutoff,))
            return cur.rowcount


def _to_entry(row) -> AuditEntry:
    return AuditEntry(
        id=row["id"],
        timestamp=row["timestamp"],
        app_user_id=row["app_user_id"],
        project_id=row["project_id"],
        accion=row["accion"],
        resultado=row["resultado"],
        detalle=row["detalle"],
        app_user=row["app_user"],
        project_slug=row["project_slug"],
    )
