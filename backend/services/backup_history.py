"""Historial de backups."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from infrastructure.persistence.postgres import database as db


def record(
    project_id: int,
    resultado: str,
    tamaño_archivo: float | None = None,
    ruta_archivo: str | None = None,
    detalle: str | None = None,
) -> int:
    return db.execute(
        """
        INSERT INTO backup_history (project_id, tamaño_archivo, resultado, ruta_archivo, detalle)
        VALUES (?, ?, ?, ?, ?)
        """,
        (project_id, tamaño_archivo, resultado, ruta_archivo, detalle),
    )


def recent(project_id: int, limit: int = 10) -> list[dict]:
    return [
        {
            "id": r["id"],
            "fecha": r["fecha"],
            "tamaño_archivo": r["tamaño_archivo"],
            "resultado": r["resultado"],
            "ruta_archivo": r["ruta_archivo"],
            "detalle": r["detalle"],
        }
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


def last_ok(project_id: int) -> dict | None:
    rows = recent(project_id, limit=1)
    return rows[0] if rows else None


def purge_old(days: int) -> int:
    """Borra historial anterior a `days` días. Devuelve nº borrado."""
    # `fecha` se guarda en UTC; el corte de retención debe calcularse en UTC
    # (naive) para comparar con las cadenas almacenadas por PostgreSQL.
    cutoff = (
        datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    ).strftime("%Y-%m-%d %H:%M:%S")
    with db.connect() as conn:
        cur = conn.execute("DELETE FROM backup_history WHERE fecha < ?", (cutoff,))
        return cur.rowcount