"""Reglas puras de los proyectos: slug, proveedor, conexión, opciones y cron."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable
from urllib.parse import parse_qsl, quote, unquote, urlparse, urlunparse

from shared.domain.errors import InvalidInput

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
PROVIDERS = ("supabase", "postgres")
ALLOWED_BACKUP_OPTIONS = ("no_owner", "no_privileges")
MAX_SLUG_LENGTH = 63

# Marcador que devuelve Supabase cuando la connection string no trae la
# contraseña real. Si se guardara literal, los backups fallarían con
# "password" = "[YOUR-PASSWORD]".
PASSWORD_MARKER = "[YOUR-PASSWORD]"

# Parámetros libpq que sí se admiten en el query de la connection string.
# Todo lo demás (options, host/port/dbname por parámetro...) se rechaza:
# esos podrían redirigir la conexión a otro sitio o alterar la ejecución.
LIBPQ_ALLOWED_PARAMS = frozenset({
    "sslmode", "sslrootcert", "sslcert", "sslkey",
    "connect_timeout", "application_name", "target_session_attrs",
    "gssencmode", "channel_binding", "keepalives", "keepalives_idle",
})

SUPABASE_REF_REQUIRED = "La referencia del proyecto (project_ref) es obligatoria para Supabase."


def validate_provider(provider: str | None) -> str:
    value = (provider or "").strip().lower()
    if value not in PROVIDERS:
        raise InvalidInput("Proveedor inválido. Usa 'supabase' o 'postgres'.")
    return value


def require_real_connection(connection: str) -> None:
    if PASSWORD_MARKER in connection:
        raise InvalidInput(
            "La cadena de conexión llega con el marcador [YOUR-PASSWORD]: "
            "falta la contraseña real del proyecto."
        )
    parsed = urlparse(connection)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise InvalidInput(
            "La cadena de conexión debe empezar por postgresql://"
        )
    if not parsed.hostname:
        raise InvalidInput(
            "La cadena de conexión debe incluir el host "
            "(******host:puerto/base)."
        )
    if parsed.query:
        known = frozenset(k for k, _ in parse_qsl(parsed.query))
        forbidden = sorted(known - LIBPQ_ALLOWED_PARAMS)
        if forbidden:
            raise InvalidInput(
                "La cadena de conexión incluye parámetros libpq no permitidos "
                f"({', '.join(forbidden)}) y se rechaza por seguridad."
            )


def validate_connection(connection: str) -> None:
    """Exige una URI de PostgreSQL válida.

    Se limita a URI (no conninfo con `host=...`) porque el ejecutor extrae
    las credenciales para pasarlas por entorno y no por `argv`.
    """
    if not connection.startswith(("postgresql://", "postgres://")):
        raise InvalidInput(
            "La cadena de conexión debe ser una URI que empiece por "
            "'postgresql://' o 'postgres://'."
        )
    require_real_connection(connection)


def without_connection_password(connection: str) -> str:
    """Conserva los datos de conexión y parámetros SSL, sin contraseña."""
    parsed = urlparse((connection or "").strip())
    if parsed.scheme not in ("postgres", "postgresql") or not parsed.hostname:
        raise InvalidInput("La conexión debe ser una URI PostgreSQL válida.")
    username = unquote(parsed.username) if parsed.username else ""
    auth = f"{quote(username, safe='')}@" if username else ""
    host = parsed.hostname
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    try:
        port = f":{parsed.port}" if parsed.port else ""
    except ValueError as exc:
        raise InvalidInput("El puerto de la conexión no es válido.") from exc
    return urlunparse((parsed.scheme, f"{auth}{host}{port}", parsed.path, "", parsed.query, ""))


def connection_has_password(connection: str) -> bool:
    return bool(urlparse((connection or "").strip()).password)


def slugify(text: str) -> str:
    """Normaliza un texto a un slug ascii en minúsculas (a-z, 0-9, guiones)."""
    folded = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")


def validate_schedule(schedule: str | None, check_cron: Callable[[str], None]) -> str | None:
    """Valida un cron de 5 campos. Devuelve la expresión normalizada o None.

    `check_cron` es el validador del motor de planificación: lanza una
    excepción con el motivo si la expresión no es válida.
    """
    expr = (schedule or "").strip()
    if not expr:
        return None
    if len(expr.split()) != 5:
        raise InvalidInput("El cron debe tener 5 campos: minuto hora día mes día-semana (ej. '30 3 * * *').")
    try:
        check_cron(expr)
    except Exception as exc:  # noqa: BLE001 - cualquier formato inválido
        raise InvalidInput(f"Expresión cron inválida: {exc}") from exc
    return expr


def validate_backup_options(value, provider: str) -> dict:
    """Normaliza las opciones de pg_dump a un dict JSON-serializable."""
    if value is None or value == "":
        options = {"no_owner": True, "no_privileges": True} if provider == "postgres" else {}
    elif isinstance(value, str):
        try:
            options = json.loads(value)
        except ValueError as exc:
            raise InvalidInput("Las opciones de backup no son un JSON válido.") from exc
    elif isinstance(value, dict):
        options = value
    else:
        raise InvalidInput("Las opciones de backup deben ser un objeto JSON.")

    if not isinstance(options, dict):
        raise InvalidInput("Las opciones de backup deben ser un objeto JSON.")
    unknown = set(options) - set(ALLOWED_BACKUP_OPTIONS)
    if unknown:
        raise InvalidInput(
            f"Opción de backup desconocida: {', '.join(sorted(unknown))}. "
            f"Permitidas: {', '.join(ALLOWED_BACKUP_OPTIONS)}."
        )
    return {key: bool(options.get(key)) for key in ALLOWED_BACKUP_OPTIONS if key in options}


def read_backup_options(raw) -> dict:
    """Opciones guardadas; un valor ilegible cuenta como sin opciones."""
    if not raw:
        return {}
    try:
        value = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def archived_slug(project_id: int, slug: str) -> str:
    """Slug con el que queda un proyecto eliminado (libera el original)."""
    return f"(eliminado)-{project_id}-{slug}"


def restored_slug(slug: str | None) -> str:
    """Slug original de un proyecto eliminado."""
    return re.sub(r"^\(eliminado\)-\d+-", "", slug or "")


def is_supabase_project(project_ref: str | None) -> bool:
    """True si el proyecto tiene ref de Supabase (usa Management API).

    Una ref vacía significa BD PostgreSQL genérica: backup, psql y scheduler
    funcionan igual, pero no hay Management API (import, estado Supabase).
    """
    return bool((project_ref or "").strip())
