"""Estado de un proyecto en la Management API de Supabase."""

from __future__ import annotations

import httpx

from modules.projects.infrastructure.providers import supabase_api as api_srv

SUPABASE_API = "https://api.supabase.com"


def check_supabase_api(project_ref: str, pat: str) -> tuple[bool, str]:
    """Consulta el estado del proyecto en la Management API de Supabase.

    Solo se invoca para proyectos con proveedor 'supabase'. Bloqueante
    (httpx síncrono); usarla con `asyncio.to_thread`.
    """
    headers = {"Authorization": f"Bearer {pat}", "Accept": "application/json"}
    try:
        resp = httpx.get(f"{SUPABASE_API}/v1/projects/{project_ref}/status", headers=headers, timeout=20)
    except httpx.HTTPError as exc:
        return False, api_srv._request_error_message(exc)
    if resp.status_code == 200:
        data = resp.json()
        status = data.get("status", "desconocido")
        return True, f"Management API: proyecto {project_ref} -> {status}."
    if resp.status_code in (401, 403):
        return False, "Management API: el Personal Access Token no es válido o no tiene permisos."
    return False, api_srv._http_error_message(resp)
