"""Registro de auditoría del servicio y sus cuentas."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from infrastructure.persistence.postgres import database as db


def log_action(
    accion: str,
    resultado: str,
    app_user_id: int | None = None,
    project_id: int | None = None,
    detalle: str | None = None,
) -> None:
    db.execute(
        """
        INSERT INTO audit_log (app_user_id, project_id, accion, resultado, detalle)
        VALUES (?, ?, ?, ?, ?)
        """,
        (app_user_id, project_id, accion, resultado, detalle),
    )


def list_audit(
    limit: int = 100, offset: int = 0, owner_user_id: int | None = None
) -> list[dict]:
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
    return [_row_to_dict(r) for r in rows]


def _row_to_dict(row) -> dict:
    """Normaliza una fila: expone `fecha` (alias de timestamp) y `origen`."""
    data = dict(row)
    data["fecha"] = row["timestamp"]
    if row["app_user"]:
        data["origen"] = f"App · {row['app_user']}"
    else:
        data["origen"] = "Sistema"
    return data


def count_audit() -> int:
    row = db.fetch_one("SELECT COUNT(*) AS c FROM audit_log")
    return row["c"] if row else 0


def count_audit_for_user(owner_user_id: int) -> int:
    row = db.fetch_one(
        "SELECT COUNT(*) AS c FROM audit_log a "
        "LEFT JOIN projects p ON p.id = a.project_id "
        "WHERE p.owner_user_id = ? "
        "OR (a.project_id IS NULL AND a.app_user_id = ?)",
        (owner_user_id, owner_user_id),
    )
    return row["c"] if row else 0


def purge_old(days: int) -> int:
    """Borra entradas de auditoría anteriores a `days` días. Devuelve nº borrado."""
    # `timestamp` se guarda en UTC; el corte de retención debe calcularse en UTC
    # (naive) para comparar con las cadenas almacenadas por PostgreSQL.
    cutoff = (
        datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    ).strftime("%Y-%m-%d %H:%M:%S")
    with db.connect() as conn:
        cur = conn.execute("DELETE FROM audit_log WHERE timestamp < ?", (cutoff,))
        return cur.rowcount
