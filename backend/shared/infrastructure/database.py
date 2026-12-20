"""Acceso exclusivo a PostgreSQL y aplicación de migraciones."""

from __future__ import annotations

import atexit
import re
import threading
import time
import weakref
from pathlib import Path
from typing import Any, Iterable

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from shared.infrastructure.config import settings

INTEGRITY_ERRORS = (psycopg.IntegrityError,)
DEFAULT_GROUP_NAME = "Conexiones directas"
APP_SEARCH_PATH = "identity, integrations, app, backups, audit, public"


class _PostgresConnection:
    """Adaptador de consultas de PostgreSQL para los servicios existentes.

    Al entrar toma una conexión del pool y, si es transaccional, abre una
    transacción; al salir la confirma (o la deshace si hubo error) y devuelve
    la conexión al pool sin cerrarla. Las conexiones del pool van en
    autocommit: una consulta suelta no paga BEGIN ni COMMIT.
    """

    def __init__(self, pool: ConnectionPool, transactional: bool = True):
        self._pool = pool
        self._transactional = transactional
        self._context = None
        self._transaction = None
        self._conn = None

    def __enter__(self):
        self._context = self._pool.connection()
        self._conn = self._context.__enter__()
        if self._transactional:
            try:
                self._transaction = self._conn.transaction()
                self._transaction.__enter__()
            except BaseException as error:
                self._context.__exit__(type(error), error, error.__traceback__)
                raise
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if self._transaction is not None:
                try:
                    self._transaction.__exit__(exc_type, exc, tb)
                except BaseException as error:
                    self._context.__exit__(type(error), error, error.__traceback__)
                    raise
            return self._context.__exit__(exc_type, exc, tb)
        finally:
            self._context = None
            self._transaction = None
            self._conn = None

    @staticmethod
    def _sql(sql: str) -> str:
        sql = sql.replace("datetime('now')", "CURRENT_TIMESTAMP::text")
        sql = re.sub(r"\bowner_user_id\s+IS\s+\?", "owner_user_id IS NOT DISTINCT FROM ?", sql)
        return sql.replace("?", "%s")

    def execute(self, sql: str, params: Iterable[Any] = ()):
        return self._conn.execute(self._sql(sql), tuple(params))

    def executemany(self, sql: str, seq_of_params: Iterable[Iterable[Any]]):
        # En psycopg 3, executemany vive en el cursor, no en la conexión.
        with self._conn.cursor() as cursor:
            cursor.executemany(self._sql(sql), [tuple(params) for params in seq_of_params])


# Abrir una conexión TLS contra Supabase cuesta ~1 s; reutilizarlas evita
# pagar ese coste en cada consulta (antes, ~3 por petición HTTP).
_pool: ConnectionPool | None = None
_pool_url: str | None = None
_pool_lock = threading.Lock()


# Una conexión usada hace menos de esto no se comprueba antes de prestarla:
# el pooler solo corta conexiones que llevan mucho más tiempo inactivas.
CHECK_IDLE_SECONDS = 30
_last_returned: "weakref.WeakKeyDictionary[Any, float]" = weakref.WeakKeyDictionary()


def _configure(conn) -> None:
    conn.execute("SET search_path TO " + APP_SEARCH_PATH)
    # Fechas siempre en UTC, sea cual sea la zona horaria del servidor.
    conn.execute("SET TimeZone TO 'UTC'")


def _check(conn) -> None:
    returned = _last_returned.get(conn)
    if returned is not None and time.monotonic() - returned < CHECK_IDLE_SECONDS:
        return
    ConnectionPool.check_connection(conn)


def _mark_returned(conn) -> None:
    _last_returned[conn] = time.monotonic()


def _get_pool() -> ConnectionPool:
    global _pool, _pool_url
    cfg = settings()
    if _pool is not None and _pool_url == cfg.database_url:
        return _pool
    with _pool_lock:
        if _pool is not None and _pool_url == cfg.database_url:
            return _pool
        if _pool is not None:
            _pool.close()
        # TLS is required by default. This lets isolated local/CI PostgreSQL
        # services explicitly select sslmode=disable in their disposable URL.
        sslmode = conninfo_to_dict(cfg.database_url).get("sslmode", "require")
        _pool = ConnectionPool(
            cfg.database_url,
            min_size=1,
            max_size=cfg.db_pool_max_size,
            max_idle=300,
            timeout=30,
            # Comprueba antes de prestarla una conexión que llevaba tiempo inactiva.
            check=_check,
            configure=_configure,
            reset=_mark_returned,
            kwargs={
                "autocommit": True,
                "sslmode": sslmode,
                "connect_timeout": 10,
                "row_factory": dict_row,
                "prepare_threshold": None,
            },
            name="aegis",
            open=True,
        )
        _pool_url = cfg.database_url
        return _pool


def close_pool() -> None:
    """Cierra las conexiones del pool (al apagar el servicio)."""
    global _pool, _pool_url
    with _pool_lock:
        if _pool is not None:
            _pool.close()
        _pool = None
        _pool_url = None


# Sin esto, scripts y pruebas terminan con PythonFinalizationError al no
# poder unir los hilos del pool durante el apagado del intérprete.
atexit.register(close_pool)


def connect():
    """Bloque transaccional: todo lo que se ejecute dentro se confirma junto."""
    return _PostgresConnection(_get_pool())


def _single():
    """Una sola sentencia: ya es atómica, no necesita BEGIN/COMMIT."""
    return _PostgresConnection(_get_pool(), transactional=False)


def init_db() -> None:
    """Aplica el esquema PostgreSQL y las migraciones pendientes."""
    db_dir = Path(__file__).resolve().parents[2] / "db"
    schema = db_dir / "schema.postgres.sql"
    migrations_dir = db_dir / "migrations" / "postgres"

    with connect() as conn:
        conn.execute("SET LOCAL search_path TO public")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS schema_migrations (
                   version TEXT PRIMARY KEY,
                   applied_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text)
               )"""
        )
        conn.execute("ALTER TABLE public.schema_migrations ENABLE ROW LEVEL SECURITY")
        conn.execute("REVOKE ALL ON TABLE public.schema_migrations FROM PUBLIC")
        applied = _applied_migrations(conn)

        _apply_migration(conn, migrations_dir / "0000_remove_legacy_entities.sql", applied)

        # Upgrade the legacy public tables before moving them so the existing
        # reconciliation migration can add missing columns without losing data.
        has_legacy_tables = conn.execute(
            "SELECT to_regclass('public.accounts') IS NOT NULL AS has_legacy_tables"
        ).fetchone()["has_legacy_tables"]
        if has_legacy_tables and "0001" not in applied:
            _apply_migration(conn, migrations_dir / "0001_reconcile_existing_schema.sql", applied)

        _apply_migration(conn, migrations_dir / "0002_modularize_schemas.sql", applied)
        conn.execute("SET LOCAL search_path TO " + APP_SEARCH_PATH)

        for statement in schema.read_text(encoding="utf-8").split(";"):
            if statement.strip():
                conn.execute(statement)

        # A fresh database is created from the current schema, so record the
        # reconciliation baseline without running legacy ALTER statements.
        applied = _applied_migrations(conn)
        if "0001" not in applied:
            conn.execute(
                "INSERT INTO public.schema_migrations (version) VALUES (?)",
                ("0001",),
            )
            applied.add("0001")

        _apply_migration(conn, migrations_dir / "0003_restrict_api_roles.sql", applied)

        applied = _applied_migrations(conn)
        for migration in sorted(migrations_dir.glob("*.sql")):
            version = migration.stem.split("_", 1)[0]
            if version in applied:
                continue
            _apply_migration(conn, migration, applied)


def _applied_migrations(conn) -> set[str]:
    return {
        row["version"]
        for row in conn.execute(
            "SELECT version FROM public.schema_migrations"
        ).fetchall()
    }


def _apply_migration(conn, migration: Path, applied: set[str]) -> None:
    version = migration.stem.split("_", 1)[0]
    if version in applied:
        return
    if not migration.is_file():
        raise RuntimeError(f"Falta la migración PostgreSQL requerida {migration.name}.")
    # Migration SQL uses PostgreSQL format() placeholders such as %I/%L; send
    # it unchanged instead of passing it through the legacy ? placeholder shim.
    conn._conn.execute(migration.read_text(encoding="utf-8"))
    conn.execute(
        "INSERT INTO public.schema_migrations (version) VALUES (?)", (version,)
    )
    applied.add(version)


def fetch_one(sql: str, params: Iterable[Any] = ()):
    with _single() as conn:
        return conn.execute(sql, tuple(params)).fetchone()


def fetch_all(sql: str, params: Iterable[Any] = ()):
    with _single() as conn:
        return conn.execute(sql, tuple(params)).fetchall()


def execute(sql: str, params: Iterable[Any] = ()) -> int:
    """Ejecuta una escritura y devuelve el id insertado cuando corresponde."""
    with _single() as conn:
        match = re.match(r"\s*INSERT\s+INTO\s+(\w+)", sql, re.IGNORECASE)
        if match and "returning" not in sql.lower():
            table = match.group(1).lower()
            if table in {
                "accounts", "projects", "app_users",
                "backup_history", "audit_log", "refresh_sessions",
            }:
                row = conn.execute(sql.rstrip().rstrip(";") + " RETURNING id", params).fetchone()
                return int(row["id"]) if row else -1
            conn.execute(sql, params)
            return -1
        conn.execute(sql, params)
        return -1


def execute_many(sql: str, seq_of_params: Iterable[Iterable[Any]]) -> None:
    with connect() as conn:
        conn.executemany(sql, seq_of_params)
