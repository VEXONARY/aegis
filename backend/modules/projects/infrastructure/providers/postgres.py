"""Proveedor PostgreSQL genérico.

No asume Supabase: valida la URI y prueba la conexión con `psql`. Las piezas
de cliente (URI, destino permitido, variables de libpq) viven en
`shared.infrastructure.postgres_client`, porque también las usa `pg_dump`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time

from modules.projects.infrastructure.providers.base import ConnectionTest, ProviderCapabilities
from shared.infrastructure.postgres_client.connection import (
    ConnectionTargetError,
    parse_dsn,
    psql_command,
    psql_env,
    resolve_destination,
    validate_dsn,
)
from shared.infrastructure.postgres_client.errors import friendly_db_error

capabilities = ProviderCapabilities(
    name="postgres",
    label="PostgreSQL",
    supports_import=False,
    supports_cloud_status=False,
    requires_pat=False,
)


def _run_psql(connection: str, query: str, timeout: int) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.update(psql_env(connection, timeout))
    return subprocess.run(
        psql_command(connection, query),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        shell=False,
        check=False,
        env=env,
    )


def test_connection(connection: str, timeout: int = 15) -> ConnectionTest:
    """Prueba la conexión y devuelve base, host y versión del servidor."""
    ok_shape, shape_detail = validate_dsn(connection)
    if not ok_shape:
        return ConnectionTest(ok=False, detalle=shape_detail)
    if shutil.which("psql") is None:
        return ConnectionTest(
            ok=True,
            detalle="verificación omitida (psql no está instalado)",
            checked=False,
        )

    data = parse_dsn(connection)
    start = time.monotonic()
    query = "SELECT current_database(), current_setting('server_version')"
    try:
        resolve_destination(data["host"], data["port"])
    except ConnectionTargetError as exc:
        return ConnectionTest(ok=False, detalle=str(exc), host=data["host"], database=data["dbname"])
    try:
        proc = _run_psql(connection, query, timeout)
    except subprocess.TimeoutExpired:
        return ConnectionTest(
            ok=False,
            detalle="la conexión tardó demasiado y se canceló",
            host=data["host"],
            database=data["dbname"],
        )
    except OSError as exc:
        return ConnectionTest(
            ok=False,
            detalle=f"No se pudo lanzar psql: {exc}",
            host=data["host"],
            database=data["dbname"],
        )

    latency = round((time.monotonic() - start) * 1000, 1)
    if proc.returncode != 0:
        return ConnectionTest(
            ok=False,
            detalle=friendly_db_error(proc.stderr or "psql no pudo conectar."),
            host=data["host"],
            database=data["dbname"],
            latency_ms=latency,
        )

    database = data["dbname"]
    version = None
    line = (proc.stdout or "").strip().splitlines()
    if line:
        parts = line[0].split("|")
        if parts:
            database = parts[0] or database
        if len(parts) > 1:
            version = parts[1]
    return ConnectionTest(
        ok=True,
        detalle=f"conexión correcta a {database} ({data['host']})",
        host=data["host"],
        database=database,
        server_version=version,
        latency_ms=latency,
    )


def cloud_status(project_ref: str, pat: str) -> tuple[bool, str]:
    """PostgreSQL genérico no tiene estado cloud: no aplica."""
    return True, ""
