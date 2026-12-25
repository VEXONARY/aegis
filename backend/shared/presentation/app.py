"""Aplicación FastAPI REST consumida por la app móvil nativa."""

from __future__ import annotations

import json as _json
import logging
import os
import shutil
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
from slowapi.errors import RateLimitExceeded

from shared.infrastructure.config import settings
from shared.infrastructure import database as db_core
from shared.presentation.dependencies import app_module
from shared.presentation.errors import register_error_handlers
from shared.presentation.rate_limit import _client_address, limiter, should_log_rate_limit
from shared.presentation.throttle import throttle

DOCS_URL = "/api/docs"
REDOC_URL = "/api/redoc"
OPENAPI_URL = "/api/openapi.json"


def create_app() -> FastAPI:
    docs_enabled = settings().api_docs_enabled
    app = FastAPI(
        title="Supabase Backups API",
        description="API REST para la app móvil de backups PostgreSQL.\n\n"
                    "Autentícate con el botón **Authorize**: pega SOLO el token JWT "
                    "(login en `POST /api/auth/login`); la API lo envía como `Bearer`.",
        version="1.0.0",
        docs_url=DOCS_URL if docs_enabled else None,
        redoc_url=REDOC_URL if docs_enabled else None,
        openapi_url=OPENAPI_URL if docs_enabled else None,
    )

    app.state.limiter = limiter

    async def _rate_limit_handler(request, exc: RateLimitExceeded):
        if should_log_rate_limit():
            ip = _client_address(request)
            logging.getLogger("security").warning(
                "Límite de login superado desde IP %s", ip
            )
        return JSONResponse(
            {"detail": "Demasiados intentos. Espera un momento e inténtalo de nuevo."},
            status_code=429,
        )

    app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)
    register_error_handlers(app)

    @app.exception_handler(_json.JSONDecodeError)
    async def _invalid_json_handler(request, exc: _json.JSONDecodeError):
        # Cuerpo no-JSON: responder 400 y no 500 (un 500 alimenta escáneres
        # y llena de stacktraces los logs).
        return JSONResponse(
            {"detail": "El cuerpo de la petición debe ser JSON válido."},
            status_code=400,
        )

    @app.middleware("http")
    async def _security_headers(request, call_next):
        """Cabeceras de seguridad básicas en todas las respuestas de la API."""
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Content-Security-Policy", "frame-ancestors 'none'"
        )
        response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
        return response

    @app.middleware("http")
    async def _maintenance_mode(request, call_next):
        if settings().maintenance_mode and request.method not in {"GET", "HEAD", "OPTIONS"}:
            return JSONResponse(
                {"detail": "Aegis está en mantenimiento. Inténtalo de nuevo más tarde."},
                status_code=503,
                headers={"Retry-After": "120"},
            )
        return await call_next(request)

    @app.middleware("http")
    async def _throttle_middleware(request, call_next):
        """Mini-WAF por IP: corta escaneos y ráfagas anómalas hacia /api/*."""
        if request.url.path.startswith("/api/"):
            ip = _client_address(request)
            crossed = throttle.hit(ip)
            if crossed:
                logging.getLogger("security").warning(
                    "Se bloqueó temporalmente tráfico excesivo desde IP %s", ip
                )
                return JSONResponse(
                    {"detail": "Demasiadas peticiones. Intenta de nuevo en unos segundos."},
                    status_code=429,
                )
            if throttle.is_blocked(ip):
                return JSONResponse(
                    {"detail": "Demasiadas peticiones. Intenta de nuevo en unos segundos."},
                    status_code=429,
                )
        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings().cors_allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        # Idempotency-Key: la app la envía al pedir una copia (POST /backup-jobs).
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        # Chrome pide permiso expreso cuando una web pública (p. ej. la app en
        # https://…expo.app) llama a la API en una IP privada o de Tailscale.
        # Solo se concede a los orígenes de la lista.
        allow_private_network=True,
    )

    # La capa más externa: corrige `request.client` con X-Forwarded-For solo
    # si la conexión viene de un proxy de confianza. Así los límites por IP
    # (slowapi, mini-WAF y bloqueo de login) no se pueden falsificar.
    app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=settings().forwarded_allow_ips)

    # Esquema de seguridad Bearer para el botón "Authorize" de Swagger.
    # Solo afecta a la documentación: la autenticación real la hacen las
    # dependencias de shared/presentation/dependencies.py.
    if docs_enabled:
        _setup_bearer_auth(app)

    # Los controllers de los módulos, en el orden que fija AppModule.
    for router in app_module().routers():
        app.include_router(router)

    @app.get("/api/health")
    async def health():
        return {"status": "ok"}

    @app.get("/api/ready")
    async def readiness():
        checks: dict[str, str] = {}
        try:
            db_core.fetch_one("SELECT 1 AS ready")
            checks["database"] = "ok"
            migration_dir = Path(settings().package_dir) / "db" / "migrations" / "postgres"
            expected = {
                path.stem.split("_", 1)[0]
                for path in migration_dir.glob("*.sql")
            }
            applied = {
                str(row["version"])
                for row in db_core.fetch_all("SELECT version FROM public.schema_migrations")
            }
            checks["migrations"] = "ok" if expected <= applied else "pending"
        except Exception:  # noqa: BLE001 - readiness nunca divulga detalles de conexión
            checks.setdefault("database", "unavailable")
            checks.setdefault("migrations", "unavailable")

        backup_dir = settings().backup_dir
        checks["storage"] = "ok" if backup_dir.is_dir() and os.access(backup_dir, os.W_OK) else "unavailable"
        checks["pg_dump"] = "ok" if shutil.which("pg_dump") else "unavailable"
        checks["pg_restore"] = "ok" if shutil.which("pg_restore") else "unavailable"
        is_ready = all(status == "ok" for status in checks.values())
        return JSONResponse(
            {"status": "ready" if is_ready else "not_ready", "checks": checks},
            status_code=200 if is_ready else 503,
        )

    @app.get("/api/instance")
    async def instance_info():
        cfg = settings()
        return {
            "api_version": app.version,
            "api_compatibility": 1,
            "instance_id": cfg.instance_id,
            "public_registration_enabled": cfg.public_registration_enabled,
            "maintenance_mode": cfg.maintenance_mode,
        }

    return app


def _setup_bearer_auth(app: FastAPI) -> None:
    """Añade el esquema HTTP Bearer al OpenAPI para el botón Authorize.

    No cambia la autorización en runtime (la manejan las dependencias de
    `shared/presentation/dependencies.py` leyendo el header `Authorization`), solo enriquece la
    documentación de Swagger/ReDoc.
    """
    def _openapi() -> dict:
        if app.openapi_schema:
            return app.openapi_schema
        schema = FastAPI.openapi(app)
        schema.setdefault("components", {}).setdefault("securitySchemes", {})["bearerAuth"] = {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        }
        schema["security"] = [{"bearerAuth": []}]
        app.openapi_schema = schema
        return schema

    app.openapi = _openapi  # type: ignore[method-assign]


app = create_app()
