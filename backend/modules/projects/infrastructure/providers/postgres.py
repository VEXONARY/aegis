"""Proveedor PostgreSQL genérico.

No asume Supabase: valida una URI `postgresql://`, prueba la conexión con
`psql` y expone las credenciales como variables de entorno para que ni
`psql` ni `pg_dump` reciban la contraseña por `argv`.
"""

from __future__ import annotations

import ipaddress
import os
import re
import shutil
import socket
import subprocess
import time
from urllib.parse import parse_qs, quote, unquote, urlencode, urlparse, urlunparse

from modules.projects.infrastructure.providers.base import ConnectionTest, ProviderCapabilities
from modules.projects.infrastructure.providers.pg_errors import friendly_db_error
from shared.infrastructure.config import settings

capabilities = ProviderCapabilities(
    name="postgres",
    label="PostgreSQL",
    supports_import=False,
    supports_cloud_status=False,
    requires_pat=False,
)


# --------------------------------------------------------------------------
# Validación de las piezas de la conexión
#
# psql y pg_dump reciben host, usuario y base como argumentos separados. libpq
# interpreta `--dbname` como una cadena de conexión completa si contiene «=» o
# empieza por «postgres://»: con eso se podría cambiar el servidor, desactivar
# el cifrado o apuntar a archivos del servidor. Por eso se rechazan aquí.
# --------------------------------------------------------------------------

SSL_MODES = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
_HOSTNAME = re.compile(r"(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?)*\.?")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_URI_PREFIX = re.compile(r"(?i)^\s*postgres(ql)?://")


def _validate_host(host: str) -> str:
    candidate = host.strip("[]")
    try:
        ipaddress.ip_address(candidate)
        return candidate
    except ValueError:
        pass
    if not _HOSTNAME.fullmatch(host):
        raise ValueError("El host no es válido: usa un nombre como db.ejemplo.com o una IP.")
    return host


def _validate_name(value: str | None, label: str) -> str | None:
    if value is None:
        return None
    if _CONTROL.search(value) or "=" in value or _URI_PREFIX.match(value):
        raise ValueError(f"El {label} tiene caracteres no permitidos (por ejemplo «=»).")
    return value


def _validate_sslmode(sslmode: str | None) -> str | None:
    if sslmode in (None, ""):
        return None
    if sslmode not in SSL_MODES:
        raise ValueError("El modo de seguridad de la conexión no es válido.")
    return sslmode


def parse_dsn(connection: str) -> dict:
    """Descompone y valida una URI de PostgreSQL (contraseña incluida)."""
    parsed = urlparse((connection or "").strip())
    if parsed.scheme not in ("postgres", "postgresql"):
        raise ValueError("La conexión debe empezar por 'postgresql://' o 'postgres://'.")
    if not parsed.hostname:
        raise ValueError("La conexión no incluye un host válido.")
    try:
        port = parsed.port or 5432
    except ValueError:
        raise ValueError("El puerto debe estar entre 1 y 65535.") from None
    query = parse_qs(parsed.query)
    return {
        "host": _validate_host(parsed.hostname),
        "port": port,
        "user": _validate_name(unquote(parsed.username) if parsed.username else None, "usuario"),
        "password": unquote(parsed.password) if parsed.password else None,
        "dbname": _validate_name(unquote(parsed.path.lstrip("/")) or None, "nombre de la base"),
        "sslmode": _validate_sslmode(query.get("sslmode", [None])[0]),
    }


# --------------------------------------------------------------------------
# Destino de la conexión: nunca redes internas salvo las autorizadas
# --------------------------------------------------------------------------

BLOCKED_DESTINATION = (
    "Por seguridad, Aegis no se conecta a direcciones privadas o internas "
    "(este equipo, tu red local o Tailscale). Si necesitas respaldar una base "
    "de tu red, el administrador puede autorizarla en CONNECTION_ALLOWED_NETWORKS."
)
UNKNOWN_HOST = "No encontramos ese servidor. Revisa la dirección."

# Las pruebas sustituyen el resolvedor para no depender del DNS real.
_getaddrinfo = socket.getaddrinfo


class ConnectionTargetError(ValueError):
    """El destino no existe o está en una red no permitida."""


def _is_allowed(ip: ipaddress._BaseAddress) -> bool:
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    if any(ip in network for network in settings().connection_allowed_networks):
        return True
    return ip.is_global and not ip.is_multicast


def resolve_destination(host: str, port: int) -> str:
    """Resuelve el host y devuelve la IP a la que conectar si está permitida.

    Se bloquea si CUALQUIERA de sus direcciones es interna (loopback, privada,
    enlace local, Tailscale/CGNAT, reservada…), salvo que esté en
    CONNECTION_ALLOWED_NETWORKS.
    """
    try:
        infos = _getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError, OSError):
        raise ConnectionTargetError(UNKNOWN_HOST) from None
    addresses = []
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%", 1)[0])
        if ip not in addresses:
            addresses.append(ip)
    if not addresses:
        raise ConnectionTargetError(UNKNOWN_HOST)
    if not all(_is_allowed(ip) for ip in addresses):
        raise ConnectionTargetError(BLOCKED_DESTINATION)
    return str(addresses[0])


def connection_info(connection: str) -> dict:
    """Devuelve campos seguros para UI, sin contraseña."""
    try:
        data = parse_dsn(connection)
    except ValueError:
        return {}
    return {
        "host": data.get("host") or "",
        "port": data.get("port") or 5432,
        "maintenance_db": data.get("dbname") or "",
        "username": data.get("user") or "",
        "sslmode": data.get("sslmode") or "prefer",
        "has_password": bool(data.get("password")),
    }


def build_dsn(
    *,
    host: str,
    port: int | str = 5432,
    dbname: str,
    username: str | None = None,
    password: str | None = None,
    sslmode: str | None = None,
) -> str:
    """Construye una URI PostgreSQL desde campos tipo pgAdmin."""
    host = (host or "").strip()
    dbname = (dbname or "").strip().lstrip("/")
    username = (username or "").strip() or None
    if host:
        host = _validate_host(host)
    _validate_name(dbname, "nombre de la base")
    _validate_name(username, "usuario")
    sslmode = _validate_sslmode((sslmode or "").strip() or None)
    password = password if password is not None else None
    if not host:
        raise ValueError("El host es obligatorio.")
    if not dbname:
        raise ValueError("La base de datos de mantenimiento es obligatoria.")
    try:
        port_num = int(port)
    except (TypeError, ValueError) as exc:
        raise ValueError("El puerto debe ser un número entero.") from exc
    if not 1 <= port_num <= 65535:
        raise ValueError("El puerto debe estar entre 1 y 65535.")

    userinfo = ""
    if username:
        userinfo = quote(username, safe="")
        if password is not None and password != "":
            userinfo += ":" + quote(password, safe="")
        userinfo += "@"
    elif password is not None and password != "":
        # Password without user is unusual, but keep explicit failure.
        raise ValueError("El usuario es obligatorio cuando se indica contraseña.")

    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    netloc = f"{userinfo}{host}:{port_num}"
    query = {}
    sslmode = (sslmode or "").strip()
    if sslmode:
        query["sslmode"] = sslmode
    return urlunparse(("postgresql", netloc, "/" + quote(dbname, safe=""), "", urlencode(query), ""))


def mask_dsn(connection: str) -> str:
    """Enmascara la contraseña dentro de una URI PostgreSQL."""
    parsed = urlparse((connection or "").strip())
    if parsed.scheme not in ("postgres", "postgresql"):
        return "••••"
    username = unquote(parsed.username) if parsed.username else ""
    host = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port else ""
    dbname = unquote(parsed.path.lstrip("/")) if parsed.path else ""
    auth = ""
    if username:
        auth = quote(username, safe="")
        if parsed.password is not None:
            auth += ":••••"
        auth += "@"
    query = f"?{parsed.query}" if parsed.query else ""
    return urlunparse((parsed.scheme, f"{auth}{host}{port}", f"/{dbname}" if dbname else "", "", query, ""))


def validate_dsn(connection: str) -> tuple[bool, str]:
    """Valida la forma de la URI sin abrir conexión."""
    try:
        data = parse_dsn(connection)
    except ValueError as exc:
        return False, str(exc)
    if not data["dbname"]:
        return False, "La conexión debe incluir el nombre de la base de datos (/basedatos)."
    return True, "Cadena de conexión válida."


def psql_env(connection: str, timeout: int = 15) -> dict[str, str]:
    """Variables de entorno de libpq para no exponer la contraseña en argv.

    Comprueba el destino y fija PGHOSTADDR a la IP revisada: libpq conecta a
    esa IP (sin volver a resolver el DNS) y usa el host solo para TLS.
    Lanza ConnectionTargetError si el destino no está permitido.
    """
    data = parse_dsn(connection)
    env = {
        "PGCONNECT_TIMEOUT": str(max(1, int(timeout))),
        "PGAPPNAME": "supabase-backups",
        "PGHOSTADDR": resolve_destination(data["host"], data["port"]),
    }
    if data["password"]:
        env["PGPASSWORD"] = data["password"]
    if data["sslmode"]:
        env["PGSSLMODE"] = data["sslmode"]
    return env


def psql_command(connection: str, query: str) -> list[str]:
    """Argumentos de psql con host/puerto/usuario/BD por separado."""
    data = parse_dsn(connection)
    args = ["psql", "--no-psqlrc", "--tuples-only", "--no-align", "--field-separator", "|"]
    args += ["--host", str(data["host"]), "--port", str(data["port"])]
    if data["user"]:
        args += ["--username", str(data["user"])]
    if data["dbname"]:
        args += ["--dbname", str(data["dbname"])]
    args += ["--command", query]
    return args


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
