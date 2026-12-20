"""Entidades → dicts con la forma exacta que hoy devuelve la API."""

from __future__ import annotations

from domain.accounts.entities import Account
from domain.audit.entities import AuditEntry
from domain.identity.entities import AppUser
from domain.projects.entities import ConnectionTest, Project
from shared.infrastructure.config import settings


def audit_entry(e: AuditEntry) -> dict:
    """Columnas de `audit_log`, `app_user`, `project_slug`, `fecha` y `origen`."""
    return {
        "id": e.id,
        "app_user_id": e.app_user_id,
        "project_id": e.project_id,
        "accion": e.accion,
        "resultado": e.resultado,
        "detalle": e.detalle,
        "timestamp": e.timestamp,
        "app_user": e.app_user,
        "project_slug": e.project_slug,
        "fecha": e.timestamp,
        "origen": f"App · {e.app_user}" if e.app_user else "Sistema",
    }


def app_user(u: AppUser) -> dict:
    """Usuario para la API y las fachadas: nunca incluye hash ni secretos TOTP."""
    return {
        "id": u.id,
        "username": u.username,
        "rol": u.rol,
        "activo": u.activo,
        "created_at": u.created_at,
        "totp_enabled": u.totp_enabled,
        "email": u.email,
        "phone": u.phone,
        "email_verified": u.email_verified,
    }


def session_user(u: AppUser) -> dict:
    return {"id": u.id, "username": u.username, "rol": u.rol,
            "email": u.email, "totp_enabled": u.totp_enabled}


def session_payload(user: AppUser, access_token: str, refresh_token: str) -> dict:
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_in": settings().jwt_ttl_seconds,
        "token_type": "bearer",
        "user": session_user(user),
    }


def me(current: dict, user: AppUser | None) -> dict:
    """`current` viene de `get_current_user`; `user`, de la BD (puede faltar)."""
    return {"id": current["id"], "username": current["username"], "rol": current["rol"],
            "email": user.email if user else None,
            "totp_enabled": bool(user and user.totp_enabled)}


def account(a: Account) -> dict:
    """Cuenta para la API: solo la máscara del PAT, nunca el PAT."""
    return {
        "id": a.id,
        "nombre": a.nombre,
        "provider": a.provider,
        "activo": a.activo,
        "created_at": a.created_at,
        "pat_masked": a.pat_masked,
        "has_pat": a.has_pat,
    }


def project(p: Project) -> dict:
    """Proyecto para la API: la conexión va enmascarada y sin contraseña."""
    return {
        "id": p.id,
        "slug": p.slug,
        "nombre": p.nombre,
        "provider": p.provider,
        "account_id": p.account_id,
        "account_nombre": p.account_nombre,
        "project_ref": p.project_ref,
        "activo": p.activo,
        "created_at": p.created_at,
        "schedule": p.schedule,
        "backup_options": p.backup_options,
        "connection_masked": p.connection_masked,
        "connection_info": p.connection_info,
        "ultimo_backup": p.ultimo_backup,
        "tamaño_archivo": p.ultimo_tamano,
    }


def connection_test(result: ConnectionTest) -> dict:
    return {
        "ok": result.ok,
        "detalle": result.detalle,
        "host": result.host,
        "database": result.database,
        "server_version": result.server_version,
        "latency_ms": result.latency_ms,
    }
