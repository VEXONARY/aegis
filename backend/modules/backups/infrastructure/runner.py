"""Ejecutor de backups en Python puro.

No usa scripts bash ni PowerShell: invoca `pg_dump` directamente vía
subprocess con `shell=False` y rutas gestionadas con `pathlib`, para que
el comportamiento sea idéntico en Linux, macOS y Windows.

Cada backup produce DOS archivos por proyecto:
  - `.dump`: formato custom (-Fc) comprimido, para restauración con
    `pg_restore` o `pg_restore -f out.sql`.
  - `.sql`: texto plano equivalente, generado con `pg_restore --file`
    (conversión local sin conexión a la BD), ideal para inspección o para
    restaurar con `psql`.

Al terminar, ambos se CIFRAN EN DISCO con la clave BACKUP_ENCRYPTION_KEY
(Fernet) y el claro se borra: en `./data/backups` solo existe
`.dump.enc` / `.sql.enc`. Quien quiera enviarlos/restaurarlos debe
descifrarlos con la clave desde `shared.infrastructure.crypto`.
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from modules.backups.domain.entities import BackupResult
from modules.projects.domain.entities import Project
from shared.infrastructure import crypto as crypto_mod
from shared.infrastructure import sanitize
from shared.infrastructure.config import settings
from shared.infrastructure.postgres_client import connection as pg_client
from shared.infrastructure.postgres_client.errors import friendly_db_error

logger = logging.getLogger(__name__)


# Lock físico por proyecto: todos los caminos (API y scheduler
# automático) ejecutan pg_dump sobre el MISMO destino; dos ejecuciones
# simultáneas del mismo slug compartirían nombre de archivo y truncarían
# el .dump. Vive aquí para cubrir a cualquier llamador.
_project_locks: dict[int, threading.Lock] = {}
_project_locks_guard = threading.Lock()


def _lock_for_project(project_id: int) -> threading.Lock:
    with _project_locks_guard:
        return _project_locks.setdefault(project_id, threading.Lock())


def _pg_dump_binary() -> str:
    return "pg_dump"


def _pg_restore_binary() -> str:
    return "pg_restore"


def backup_path_for(slug: str, device_request_key: str | None = None) -> tuple[Path, Path]:
    """Devuelve (directorio del proyecto, ruta del nuevo archivo)."""
    base: Path = settings().backup_dir / slug
    base.mkdir(parents=True, exist_ok=True)
    if device_request_key:
        request_hash = hashlib.sha256(device_request_key.encode("utf-8")).hexdigest()[:32]
        filename = f"{slug}_device_{request_hash}.dump"
    else:
        # Microsegundos evitan que dos ejecuciones compartan archivo.
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = f"{slug}_{stamp}.dump"
    return base, base / filename


def _free_disk_mb(directory: Path) -> int:
    """Espacio libre (MiB) en el filesystem que contiene `directory`."""
    usage = shutil.disk_usage(directory)
    return usage.free // (1024 * 1024)


def _disk_has_enough_space(directory: Path) -> tuple[bool, str]:
    free = _free_disk_mb(directory)
    required = settings().backup_min_free_mb
    if free < required:
        return False, f"Espacio en disco insuficiente: {free} MiB libres, se requieren al menos {required} MiB."
    return True, f"{free} MiB libres (mínimo {required} MiB)."


_ALLOWED_DUMP_FLAGS = ("no_owner", "no_privileges")
_FLAG_TO_ARG = {
    "no_owner": "--no-owner",
    "no_privileges": "--no-privileges",
}


def _normalize_dump_flags(options) -> dict:
    """Normaliza las opciones de pg_dump a un dict seguro."""
    if not isinstance(options, dict):
        return {}
    normalized: dict[str, bool] = {}
    for key in _ALLOWED_DUMP_FLAGS:
        if key in options and options[key] is not None:
            normalized[key] = bool(options[key])
    return normalized


def _dump_command(connection: str, dest: Path, options) -> tuple[list[str], dict]:
    """Construye el comando de pg_dump sin exponer la contraseña en argv.

    Las credenciales viajan por entorno (libpq) y los datos de conexión se
    pasan como argumentos separados. Si la cadena no es una URI válida se
    conserva el comportamiento antiguo (`--dbname <cadena>`) por
    compatibilidad con proyectos creados antes de esta versión.
    """
    flags = _normalize_dump_flags(options)
    args = [
        _pg_dump_binary(),
        "--format=custom",   # -Fc
        "--compress=9",
        "--file", str(dest),
    ]
    env = os.environ.copy()
    # Solo URIs validadas: una cadena «clave=valor» pasada tal cual a
    # --dbname permitiría cualquier parámetro de libpq (lanza ValueError).
    data = pg_client.parse_dsn(connection)
    args += ["--host", str(data["host"]), "--port", str(data["port"])]
    if data["user"]:
        args += ["--username", str(data["user"])]
    if data["dbname"]:
        args += ["--dbname", str(data["dbname"])]
    # El timeout de conexión no debe ser el del volcado completo (600 s
    # por defecto): 30 s basta para distinguir un servidor caído. psql_env
    # también comprueba que el destino no sea una red interna.
    env.update(
        pg_client.psql_env(
            connection, min(settings().backup_timeout_seconds, 30)
        )
    )

    for key in _ALLOWED_DUMP_FLAGS:
        if flags.get(key):
            args.append(_FLAG_TO_ARG[key])
    if flags:
        active = [k for k, v in flags.items() if v]
        if active:
            logger.debug("pg_dump flags aplicados: %s", ", ".join(active))
    return args, env


class PgDumpBackupRunner:
    """Adaptador `BackupRunner`: delega en `run_backup` (que las pruebas sustituyen)."""

    def run(self, project: Project, connection: str) -> BackupResult:
        return run_backup({
            "id": project.id,
            "slug": project.slug,
            "connection_plain": connection,
            "backup_options": project.backup_options,
        })


class DeviceBackupFileStore:
    def store(self, source: Path, project_id: int, slug: str, device_request_key: str | None = None) -> BackupResult:
        return store_device_dump(source, project_id, slug, device_request_key)


def run_backup(project: dict) -> BackupResult:
    """Ejecuta un pg_dump -Fc de un proyecto, serializado por proyecto.

    `project` debe incluir: id, slug, connection_plain. Es una operación
    bloqueante; llamarla desde asyncio con `asyncio.to_thread`. El lock por
    proyecto vive aquí (desde todos los clientes) para que el scheduler automático
    no lance un segundo pg_dump sobre el mismo archivo en paralelo.
    """
    with _lock_for_project(project["id"]):
        try:
            return _run_backup(project)
        except Exception as exc:  # noqa: BLE001 - nunca propagar y matar al llamador
            slug = project.get("slug", "?")
            logger.exception("Backup '%s' falló de forma inesperada: %s", slug, exc)
            return BackupResult(
                ok=False,
                detalle=f"Error inesperado ejecutando el backup: {exc}",
            )


def _run_backup(project: dict) -> BackupResult:
    """Implementa el backup real: ya se tiene el lock por proyecto."""
    start = time.monotonic()
    slug = project["slug"]
    conn_str = project["connection_plain"]
    dest_dir, dest = backup_path_for(slug)

    ok_space, space_detail = _disk_has_enough_space(dest_dir)
    if not ok_space:
        logger.error("Backup '%s' abortado: %s", slug, space_detail)
        return BackupResult(ok=False, detalle=space_detail, duracion_seg=time.monotonic() - start)

    try:
        args, env = _dump_command(conn_str, dest, project.get("backup_options"))
    except ValueError as exc:
        logger.error("Backup '%s' rechazado: %s", slug, exc)
        return BackupResult(ok=False, detalle=str(exc), duracion_seg=time.monotonic() - start)

    logger.info("Iniciando backup del proyecto '%s'...", slug)
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=settings().backup_timeout_seconds,
            shell=False,
            check=False,
            env=env,
        )
    except FileNotFoundError:
        elapsed = time.monotonic() - start
        msg = "El binario pg_dump no está disponible (instala postgresql-client)."
        logger.error("Backup '%s': %s", slug, msg)
        return BackupResult(ok=False, detalle=msg, duracion_seg=elapsed)
    except subprocess.TimeoutExpired:
        elapsed = time.monotonic() - start
        dest.unlink(missing_ok=True)  # el .dump parcial en claro se borra
        msg = f"El backup excedió el límite de {settings().backup_timeout_seconds}s y fue cancelado."
        logger.error("Backup '%s': %s", slug, msg)
        return BackupResult(ok=False, detalle=msg, duracion_seg=elapsed)
    except OSError as exc:
        elapsed = time.monotonic() - start
        msg = f"No se pudo lanzar pg_dump: {exc}"
        logger.error("Backup '%s': %s", slug, msg)
        return BackupResult(ok=False, detalle=msg, duracion_seg=elapsed)

    elapsed = time.monotonic() - start
    size = dest.stat().st_size if dest.exists() else 0

    detail = sanitize.redact_secrets((proc.stderr or "").strip())

    if proc.returncode != 0:
        # pg_dump puede dejar un archivo parcial en claro: se elimina.
        dest.unlink(missing_ok=True)
        friendly = friendly_db_error(detail or "pg_dump terminó con error.")
        logger.error("Backup '%s' falló (exit %s): %s", slug, proc.returncode, detail)
        return BackupResult(
            ok=False,
            detalle=friendly,
            duracion_seg=elapsed,
            exit_code=proc.returncode,
        )

    if size <= 0:
        msg = "El archivo de backup quedó vacío; se descarta el resultado."
        dest.unlink(missing_ok=True)
        logger.error("Backup '%s': %s", slug, msg)
        return BackupResult(ok=False, detalle=msg, duracion_seg=elapsed, exit_code=proc.returncode)

    verificado, detalle_verif = verify_dump(dest)
    if not verificado:
        msg = f"El backup no pasó la verificación de restauración: {detalle_verif}"
        logger.error("Backup '%s': %s", slug, msg)
        dest.unlink(missing_ok=True)
        return BackupResult(ok=False, detalle=msg, duracion_seg=elapsed, exit_code=proc.returncode)

    try:
        sql_path = _to_sql(dest, slug)
    except Exception:  # noqa: BLE001 - red de seguridad: no cortar el .dump
        logger.exception("Conversión a SQL de '%s' lanzó un error inesperado; se omite el .sql.", slug)
        dest.with_suffix(".sql").unlink(missing_ok=True)
        sql_path = None
    size_sql = sql_path.stat().st_size if sql_path is not None else 0.0

    try:
        dest_enc = _encrypt_and_remove(dest)
    except Exception as exc:
        msg = f"No se pudo cifrar el backup en disco: {exc}"
        logger.error("Backup '%s': %s", slug, msg)
        # _encrypt_and_remove ya eliminó el .dump en claro; el .sql redundante
        # también se descarta. Ningún backup sin cifrar queda en disco.
        if sql_path is not None:
            sql_path.unlink(missing_ok=True)
        return BackupResult(ok=False, detalle=msg, duracion_seg=elapsed, exit_code=proc.returncode)

    try:
        sql_enc = _encrypt_and_remove(sql_path) if sql_path is not None else None
    except Exception as exc:
        msg = f"No se pudo cifrar el backup en disco: {exc}"
        logger.error("Backup '%s': %s", slug, msg)
        # El .dump ya está cifrado y el .sql en claro se eliminó dentro de
        # _encrypt_and_remove: no queda texto plano de ambos a la intemperie.
        return BackupResult(ok=False, detalle=msg, duracion_seg=elapsed, exit_code=proc.returncode)

    removed = _apply_rotation(dest_dir, slug)
    logger.info("Backup '%s' completado en %.1fs (%.1f MB .dump, %.1f MB .sql, %s)",
                slug, elapsed, size / 1e6, size_sql / 1e6, dest_enc)
    return BackupResult(
        ok=True,
        detalle=detail or "Backup completado correctamente.",
        tamaño_archivo=size,
        ruta_archivo=str(dest_enc),
        tamaño_sql=size_sql,
        ruta_sql=str(sql_enc) if sql_enc is not None else None,
        duracion_seg=elapsed,
        exit_code=proc.returncode,
        archivos_eliminados=removed,
    )


def verify_dump(dump_path: Path) -> tuple[bool, str]:
    """Verifica que el .dump (formato custom -Fc) sea legible y restaurable.

    Usa `pg_restore --list` sobre el archivo en claro (todavía sin cifrar);
    confirma que el catálogo del dump es válido. Si pg_restore no está
    disponible la comprobación se omite (no es un fallo del backup).
    """
    args = [_pg_restore_binary(), "--list", str(dump_path)]
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=settings().backup_timeout_seconds,
            shell=False,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        # Un backup que no pudo verificarse no debe comunicarse como válido.
        logger.warning("Verificación de restauración falló para %s: %s", dump_path.name, exc)
        return False, f"no se pudo ejecutar pg_restore --list: {exc}"

    if proc.returncode != 0:
        tail = sanitize.redact_secrets("\n".join((proc.stderr or "").splitlines()[-5:]))
        return False, tail or "pg_restore --list terminó con error"

    n_entries = len([l for l in proc.stdout.splitlines() if l.strip()])
    logger.info("Dump '%s' verificado: %d entradas legibles por pg_restore", dump_path.name, n_entries)
    return True, f"verificado por pg_restore ({n_entries} entradas)"


def store_device_dump(
    source: Path, project_id: int, slug: str, device_request_key: str | None = None
) -> BackupResult:
    """Valida, convierte y cifra en disco un dump entregado por Android."""
    with _lock_for_project(project_id):
        dest_dir, dest = backup_path_for(slug, device_request_key)
        try:
            shutil.copyfile(source, dest)
            size = dest.stat().st_size
            valid, detail = verify_dump(dest)
            if not valid:
                dest.unlink(missing_ok=True)
                return BackupResult(False, f"El backup no pasó la verificación: {detail}")
            sql_path = _to_sql(dest, slug)
            sql_size = sql_path.stat().st_size if sql_path is not None else None
            encrypted_dump = _encrypt_and_remove(dest)
            encrypted_sql = _encrypt_and_remove(sql_path) if sql_path is not None else None
            removed = _apply_rotation(dest_dir, slug)
            return BackupResult(
                True,
                "Copia Android verificada y cifrada.",
                tamaño_archivo=size,
                ruta_archivo=str(encrypted_dump),
                tamaño_sql=sql_size,
                ruta_sql=str(encrypted_sql) if encrypted_sql else None,
                archivos_eliminados=removed,
            )
        except Exception as exc:
            dest.unlink(missing_ok=True)
            dest.with_suffix(".sql").unlink(missing_ok=True)
            raise RuntimeError("No se pudo almacenar de forma segura el backup Android.") from exc


def _to_sql(dump_path: Path, slug: str) -> Path | None:
    """Convierte el .dump (formato custom -Fc) a un .sql plano con pg_restore.

    Es local (no necesita conexión a la BD) y falla de forma no fatal: si no
    se puede generar el .sql, el backup se completa igual solo con el .dump.
    """
    sql_path = dump_path.with_suffix(".sql")
    args = [
        _pg_restore_binary(),
        "--format=custom",
        "--file", str(sql_path),
        str(dump_path),
    ]
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=settings().backup_timeout_seconds,
            shell=False,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("Conversión a SQL '%s' no disponible: %s", dump_path.name, exc)
        sql_path.unlink(missing_ok=True)
        return None

    if proc.returncode != 0 or not sql_path.exists() or sql_path.stat().st_size <= 0:
        tail = sanitize.redact_secrets("\n".join((proc.stderr or "").splitlines()[-5:]))
        logger.warning("Conversión a SQL '%s' falló (exit %s): %s",
                       dump_path.name, proc.returncode, tail or "(sin detalle)")
        sql_path.unlink(missing_ok=True)
        return None

    logger.info("Convertido '%s' a SQL (%d bytes)", dump_path.name, sql_path.stat().st_size)
    return sql_path


def _encrypt_and_remove(plain: Path) -> Path:
    """Cifra un archivo de backup y borra su claro del disco.

    Devuelve la ruta cifrada (`<nombre>.enc`). Si el cifrado falla, se
    intenta eliminar el archivo en claro (un backup sin cifrar no debe
    quedar durmiendo en disco) y la excepción se propaga; el llamador la
    convierte en fallo del backup.
    """
    enc = Path(f"{plain}.enc")
    try:
        crypto_mod.encrypt_file(plain, enc)
    except Exception:
        plain.unlink(missing_ok=True)
        raise
    plain.unlink(missing_ok=True)
    return enc


def _apply_rotation(dest_dir: Path, slug: str) -> list[str]:
    """Mantiene solo los últimos N backups por proyecto (configurable).

    Ordena por mtime (los .dump.enc se nombran con marca de tiempo) y borra
    los más antiguos cuando se supera el límite. Cada .dump.enc eliminado
    arrastra su .sql.enc pareja. Solo se invoca tras un éxito.
    """
    keep: int = settings().backup_keep_count
    files = sorted(
        [p for p in dest_dir.glob("*.dump.enc") if p.is_file()],
        key=lambda p: p.stat().st_mtime,
    )
    removed: list[str] = []
    if keep < 1:
        keep = 1
    while len(files) > keep:
        oldest = files.pop(0)
        stem = oldest.name[: -len(".dump.enc")]
        for path in (oldest, oldest.with_name(stem + ".sql.enc")):
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("Rotación '%s': no se pudo borrar %s: %s", slug, path.name, exc)
        removed.append(oldest.name)
        logger.info("Rotación '%s': eliminando backup antiguo %s", slug, oldest.name)
    return removed
