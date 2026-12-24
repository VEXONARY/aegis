"""Punto de entrada: `python main.py` (también el CMD del Dockerfile).

`run()` configura el logging, prepara la base y el disco (`app_module.prepare`)
y sirve la API con uvicorn, junto al scheduler (backups programados y purga
semanal) y al worker de los backups pedidos desde la app.
"""

from __future__ import annotations

import asyncio
import logging
from logging.handlers import RotatingFileHandler
from zoneinfo import ZoneInfo

import uvicorn
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app_module import AppModule, get_app_module, prepare
from shared.infrastructure import database as db_core
from shared.infrastructure.config import settings
from shared.presentation.app import create_app


def _setup_logging() -> None:
    cfg = settings()
    log_dir = cfg.backup_dir.parent / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(getattr(logging, cfg.log_level, logging.INFO))
    formatter = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)
    file_handler = RotatingFileHandler(
        log_dir / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


async def retention_purge_job(m: AppModule, log: logging.Logger) -> None:
    try:
        removal = await asyncio.to_thread(m.backups.purge_retention.execute)
        log.info("Purga de retención: audit=%d history=%d sessions=%d",
                 removal["audit"], removal["history"], removal["sessions"])
    except Exception:  # noqa: BLE001
        log.exception("Falló la purga de retención")


def setup_scheduler(m: AppModule, log: logging.Logger) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=ZoneInfo("UTC"))
    scheduler.add_job(
        retention_purge_job,
        CronTrigger(day_of_week="mon", hour=4, minute=0, timezone=ZoneInfo("UTC")),
        args=[m, log], id="retention_weekly", misfire_grace_time=3600, coalesce=True,
    )
    scheduler.start()
    log.info("Purga semanal programada (lunes 04:00 UTC)")
    return scheduler


async def _serve(log: logging.Logger) -> None:
    cfg = settings()
    app = create_app()
    server = uvicorn.Server(uvicorn.Config(
        app, host=cfg.api_host, port=cfg.api_port, log_level="info",
        # La app aplica ProxyHeadersMiddleware con FORWARDED_ALLOW_IPS.
        proxy_headers=False,
    ))
    scheduler = None
    jobs_task = None
    if cfg.maintenance_mode:
        log.warning("Modo de mantenimiento activo; planificador y worker de copias detenidos.")
    else:
        m = get_app_module()
        scheduler = setup_scheduler(m, log)
        m.backups.scheduler.bind(scheduler)
        m.backups.scheduler.resync()
        jobs_task = asyncio.create_task(m.backups.requested_jobs_worker())
    log.info("API escuchando en %s:%s", cfg.api_host, cfg.api_port)
    try:
        await server.serve()
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        if jobs_task is not None:
            jobs_task.cancel()
            try:
                await jobs_task
            except asyncio.CancelledError:
                pass
        db_core.close_pool()


def run() -> None:
    _setup_logging()
    log = logging.getLogger("main")
    prepare()
    asyncio.run(_serve(log))


if __name__ == "__main__":
    run()
