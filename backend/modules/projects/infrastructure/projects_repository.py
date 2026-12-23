"""Repositorio PostgreSQL de `projects`.

La conexión de cada proyecto se cifra con el `SecretCipher` de shared en
los dos sentidos: los casos de uso la cifran antes de guardarla
(`connection_sealed`) y este repositorio, que recibe el mismo cipher, es el
único que la descifra: para enmascararla en las lecturas y para entregarla
en claro con `get_connection`.
"""

from __future__ import annotations

from modules.projects.domain.entities import Project, ProjectRecord
from modules.projects.domain.rules import read_backup_options
from shared.application.ports import SecretCipher
from shared.infrastructure import database as db
from shared.infrastructure.postgres_client import connection as pg_client


class PostgresProjectRepository:
    def __init__(self, cipher: SecretCipher) -> None:
        self._cipher = cipher

    def add(
        self, *, slug, nombre, provider, account_id, connection_sealed, project_ref,
        backup_options, schedule, owner_user_id, runner="server",
    ) -> int:
        return db.execute(
            """
            INSERT INTO projects (slug, nombre, provider, account_id, connection_encrypted,
                                  project_ref, backup_options, schedule, owner_user_id, runner)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                slug,
                nombre,
                provider,
                account_id,
                connection_sealed,
                project_ref,
                backup_options,
                schedule,
                owner_user_id,
                runner,
            ),
        )

    def get(self, project_id, owner_user_id=None) -> Project | None:
        where = "WHERE p.id = ?"
        params: tuple = (project_id,)
        if owner_user_id is not None:
            where += " AND p.owner_user_id = ?"
            params += (owner_user_id,)
        row = db.fetch_one(
            f"{_base_select()} {where}",
            params,
        )
        return _to_project(row, self._cipher) if row is not None else None

    def get_by_slug(self, slug) -> Project | None:
        row = db.fetch_one(
            f"{_base_select()} WHERE p.slug = ?",
            (slug,),
        )
        return _to_project(row, self._cipher) if row is not None else None

    def list(self, only_active=True, provider=None, owner_user_id=None) -> list[Project]:
        sql = _base_select()
        where: list[str] = []
        params: list = []
        if owner_user_id is not None:
            where.append("p.owner_user_id = ?")
            params.append(owner_user_id)
        if only_active:
            where.append("p.activo = 1")
        if provider:
            where.append("p.provider = ?")
            params.append(provider)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY p.slug"
        return [_to_project(r, self._cipher) for r in db.fetch_all(sql, params)]

    def get_record(self, project_id, owner_user_id=None) -> ProjectRecord | None:
        sql = "SELECT * FROM projects WHERE id = ?"
        params: tuple = (project_id,)
        if owner_user_id is not None:
            sql += " AND owner_user_id = ?"
            params += (owner_user_id,)
        row = db.fetch_one(sql, params)
        return _to_record(row) if row is not None else None

    def slug_owner(self, slug) -> tuple[int, int | None] | None:
        existing = db.fetch_one(
            "SELECT id, owner_user_id FROM projects WHERE slug = ?", (slug,)
        )
        return (existing["id"], existing["owner_user_id"]) if existing is not None else None

    def slug_taken(self, slug, exclude_id=None) -> bool:
        if exclude_id is None:
            row = db.fetch_one("SELECT id FROM projects WHERE slug = ?", (slug,))
        else:
            row = db.fetch_one(
                "SELECT id FROM projects WHERE slug = ? AND id != ?", (slug, exclude_id)
            )
        return row is not None

    def update(
        self, project_id, *, slug, nombre, provider, account_id, connection_sealed,
        project_ref, backup_options, activo, schedule, runner="server",
    ) -> None:
        db.execute(
            """
            UPDATE projects
            SET slug = ?, nombre = ?, provider = ?, account_id = ?, connection_encrypted = ?,
                project_ref = ?, backup_options = ?, activo = ?, schedule = ?, runner = ?
            WHERE id = ?
            """,
            (
                slug,
                nombre,
                provider,
                account_id,
                connection_sealed,
                project_ref,
                backup_options,
                activo,
                schedule,
                runner,
                project_id,
            ),
        )

    def soft_delete(self, project_id, archived_slug, owner_user_id) -> None:
        db.execute(
            "UPDATE projects SET activo = 0, archived = 1, slug = ? WHERE id = ?"
            + (" AND owner_user_id = ?" if owner_user_id is not None else ""),
            (archived_slug, project_id) + ((owner_user_id,) if owner_user_id is not None else ()),
        )

    def restore(self, project_id, slug, owner_user_id) -> None:
        db.execute(
            "UPDATE projects SET activo = 1, archived = 0, slug = ? WHERE id = ?"
            + (" AND owner_user_id = ?" if owner_user_id is not None else ""),
            (slug, project_id) + ((owner_user_id,) if owner_user_id is not None else ()),
        )

    def get_connection(self, project_id, owner_user_id=None) -> str | None:
        sql = "SELECT connection_encrypted FROM projects WHERE id = ?"
        params: tuple = (project_id,)
        if owner_user_id is not None:
            sql += " AND owner_user_id = ?"
            params += (owner_user_id,)
        row = db.fetch_one(sql, params)
        return self._cipher.unseal(row["connection_encrypted"]) if row is not None else None


def _base_select(last_backup_join: bool = True) -> str:
    join = (
        """
        LEFT JOIN (
            SELECT project_id, MAX(fecha) AS ultimo_backup,
                   (SELECT tamaño_archivo FROM backup_history bh2
                    WHERE bh2.project_id = bh.project_id AND bh2.resultado = 'ok'
                    ORDER BY bh2.fecha DESC, bh2.id DESC LIMIT 1) AS ultimo_tamano
            FROM backup_history bh
            WHERE resultado = 'ok'
            GROUP BY project_id
        ) bh ON bh.project_id = p.id
        """
        if last_backup_join
        else ""
    )
    return (
        "SELECT p.*, a.nombre AS account_nombre, bh.ultimo_backup, bh.ultimo_tamano "
        f"FROM projects p JOIN accounts a ON a.id = p.account_id {join}"
    )


def _to_project(row, cipher: SecretCipher) -> Project:
    keys = row.keys()
    connection_plain = cipher.unseal(row["connection_encrypted"])
    return Project(
        id=row["id"],
        slug=row["slug"],
        nombre=row["nombre"],
        provider=row["provider"] if "provider" in keys else "supabase",
        account_id=row["account_id"],
        account_nombre=row["account_nombre"] if "account_nombre" in keys else None,
        project_ref=row["project_ref"] or "",
        schedule=row["schedule"] if "schedule" in keys else None,
        backup_options=read_backup_options(
            row["backup_options"] if "backup_options" in keys else None
        ),
        activo=bool(row["activo"]),
        owner_user_id=row["owner_user_id"],
        created_at=row["created_at"],
        connection_masked=pg_client.mask_dsn(connection_plain),
        connection_info=pg_client.connection_info(connection_plain),
        ultimo_backup=row["ultimo_backup"] if "ultimo_backup" in keys else None,
        ultimo_tamano=row["ultimo_tamano"] if "ultimo_tamano" in keys else None,
        runner=row["runner"] if "runner" in keys else "server",
    )


def _to_record(row) -> ProjectRecord:
    keys = row.keys()
    return ProjectRecord(
        id=row["id"],
        slug=row["slug"],
        nombre=row["nombre"],
        provider=row["provider"] if "provider" in keys else "supabase",
        account_id=row["account_id"],
        project_ref=row["project_ref"] or "",
        schedule=row["schedule"],
        activo=bool(row["activo"]),
        owner_user_id=row["owner_user_id"],
        connection_sealed=row["connection_encrypted"],
        backup_options_raw=row["backup_options"] if "backup_options" in keys else None,
        runner=row["runner"] if "runner" in keys else "server",
    )
