"""Sincroniza copias cifradas con un destino S3 compatible."""

from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import quote

import boto3
from botocore.config import Config

from shared.infrastructure.config import settings

logger = logging.getLogger(__name__)


class S3OffsiteStorage:
    """Adaptador `OffsiteStorage` sobre `sync_new_backups` (las pruebas lo sustituyen)."""

    def sync_new_backups(self, report_errors: bool = True) -> dict:
        return sync_new_backups(report_errors)


def _client():
    cfg = settings()
    return boto3.client(
        "s3",
        endpoint_url=cfg.offsite_endpoint,
        region_name=cfg.offsite_region,
        aws_access_key_id=cfg.offsite_access_key,
        aws_secret_access_key=cfg.offsite_secret_key,
        config=Config(retries={"max_attempts": 3, "mode": "standard"}),
    )


def _prefix() -> str:
    # Config lo normaliza a "backups", pero por defensa nunca operamos con
    # prefijo vacío: con prefijo vacío la retención no listaría nada (C5).
    return (settings().offsite_prefix.strip() or "backups").strip("/")


def _rel_key(prefix: str, file: Path, base: Path) -> str:
    rel = file.relative_to(base).as_posix()
    if not prefix:
        return rel
    return f"{prefix.rstrip('/')}/{rel}"


def list_remote_keys() -> list[str]:
    """Todos los objetos del bucket bajo el prefijo configurado."""
    cfg = settings()
    prefix = _prefix()
    keys: list[str] = []
    paginator = _client().get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=cfg.offsite_bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            keys.append(obj["Key"])
    return keys


def sync_new_backups(report_errors: bool = True) -> dict:
    """Sube los `.enc` nuevos y aplica retención remota. Devuelve resumen."""
    cfg = settings()
    summary = {"enabled": False, "uploaded": 0, "skipped": 0, "deleted": 0, "errors": []}
    if not cfg.offsite_enabled:
        return summary
    summary["enabled"] = True

    base: Path = cfg.backup_dir
    if not base.is_dir():
        return summary

    try:
        client = _client()
        remote = set(list_remote_keys())
    except Exception as exc:  # noqa: BLE001
        summary["errors"].append(f"no se pudo listar el bucket: {exc}")
        _report_errors(summary, report_errors)
        return summary

    new_files = [
        p for p in sorted(base.rglob("*.enc"))
        if p.is_file() and _rel_key(_prefix(), p, base) not in remote
    ]
    for file in new_files:
        key = _rel_key(_prefix(), file, base)
        try:
            client.upload_file(str(file), cfg.offsite_bucket, key)
            summary["uploaded"] += 1
        except Exception as exc:  # noqa: BLE001
            summary["errors"].append(f"{quote(key)}: {exc}")

    if summary["errors"]:
        _report_errors(summary, report_errors)

    if cfg.offsite_keep_count > 0:
        try:
            summary["deleted"] = _apply_retention(client, cfg, list_remote_keys())
        except Exception as exc:  # noqa: BLE001
            summary["errors"].append(f"retención remota: {exc}")

    if summary["deleted"]:
        logger.info("Copia fuera del sitio: %d subido(s), %d borrado(s) por retención.",
                    summary["uploaded"], summary["deleted"])
    elif summary["uploaded"]:
        logger.info("Copia fuera del sitio: %d archivo(s) subido(s).", summary["uploaded"])
    return summary


def _apply_retention(client, cfg, keys: list[str], bucket: str | None = None) -> int:
    """Borra los objetos más antiguos por encima de keep_count, POR PROYECTO.

    Los archivos viven en `prefix/<slug>/<slug>_fecha.dump.enc`, así que se
    agrupan por subcarpeta (proyecto) y se conservan los `keep` más recientes
    de cada uno. Ordenar de forma global y alfabética mezclaba los proyectos:
    un slug que empezara antes ('a' vs 'b') acaparaba el límite y podía borrar
    los respaldos recientes de otro proyecto.
    """
    keep = max(1, cfg.offsite_keep_count)
    bucket = bucket or cfg.offsite_bucket
    if not keys:
        return 0

    deleted = 0
    # Cada respaldo de proyecto se compone de .dump.enc y .sql.enc. La
    # retención cuenta dumps y elimina la pareja completa, nunca archivos
    # individuales ni self-backups.
    dump_keys = [key for key in keys if key.endswith(".dump.enc")]
    groups: dict[str, list[str]] = {}
    for key in dump_keys:
        parent, _, _ = key.rpartition("/")
        project = parent.rsplit("/", 1)[-1] if parent else ""
        groups.setdefault(project, []).append(key)

    key_set = set(keys)
    for per_project in groups.values():
        if len(per_project) <= keep:
            continue
        for dump_key in sorted(per_project)[: len(per_project) - keep]:
            stem = dump_key[:-len(".dump.enc")]
            pair = [dump_key, stem + ".sql.enc"]
            for key in pair:
                if key in key_set:
                    client.delete_object(Bucket=bucket, Key=key)
                    deleted += 1
    return deleted


def _report_errors(summary: dict, enabled: bool) -> None:
    if not enabled or not summary["errors"]:
        return
    from shared.infrastructure import sanitize

    detail = "\n".join(f"- {sanitize.redact_secrets(e)}" for e in summary["errors"][:10])
    logger.error("Falló la copia fuera del sitio:\n%s", detail)
