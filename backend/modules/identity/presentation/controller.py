"""Controller del módulo identity: autenticación con JWT, refresh token y TOTP."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from modules.identity.presentation import presenters
from shared.presentation.dependencies import app_module, get_current_user
from shared.presentation.rate_limit import client_address, limiter

if TYPE_CHECKING:
    from shared.presentation.dependencies import AppModule

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _qr_svg_data_uri(content: str) -> str:
    """Genera un QR en SVG (sin PIL) y lo codifica como data URI."""
    import io
    import urllib.parse

    import qrcode
    import qrcode.image.svg

    factory = qrcode.image.svg.SvgPathImage
    img = qrcode.make(content, image_factory=factory, box_size=6, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return "data:image/svg+xml;charset=utf-8," + urllib.parse.quote(buf.getvalue().decode("utf-8"))


async def _json_body(request: Request) -> dict:
    # Un JSON mal formado lo convierte en 400 el manejador global de la app.
    data = await request.json()
    return data if isinstance(data, dict) else {}


def _text(data: dict, key: str) -> str:
    value = data.get(key)
    return value if isinstance(value, str) else ""


@router.post("/login")
@limiter.limit("5/minute")
@limiter.limit("60/hour")
async def login(request: Request, m: AppModule = Depends(app_module)):
    """Inicia sesión con nombre de usuario y contraseña."""
    data = await _json_body(request)
    username = (
        _text(data, "username") or _text(data, "identifier")
    ).strip()
    result = m.identity.login.execute(
        username, _text(data, "password"), _text(data, "code"), client_address(request)
    )
    return JSONResponse(presenters.session_payload(result))


@router.get("/me")
async def me(user: dict = Depends(get_current_user), m: AppModule = Depends(app_module)) -> dict:
    return presenters.me(user, m.identity.get_me.execute(user["id"]))


@router.patch("/profile")
async def update_profile(request: Request, user: dict = Depends(get_current_user),
                         m: AppModule = Depends(app_module)) -> dict:
    """Actualiza el nombre de usuario de la cuenta autenticada."""
    data = await _json_body(request)
    username = m.identity.update_username.execute(user["id"], _text(data, "username"))
    return {"username": username}


@router.post("/change-password")
@limiter.limit("5/minute")
@limiter.limit("30/hour")
async def change_password(request: Request, user: dict = Depends(get_current_user),
                          m: AppModule = Depends(app_module)) -> dict:
    """Cambia la contraseña validando la actual y revoca las sesiones guardadas."""
    data = await _json_body(request)
    m.identity.change_password.execute(
        user["id"], _text(data, "current_password"), _text(data, "new_password")
    )
    return {"ok": True, "detail": "La contraseña se cambió. Vuelve a iniciar sesión."}


@router.post("/refresh")
async def refresh_token(request: Request, m: AppModule = Depends(app_module)):
    """Renueva el access token usando el refresh token nativo."""
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001
        data = {}
    result = m.identity.refresh_session.execute(data.get("refresh_token"))
    return JSONResponse(presenters.session_payload(result))


@router.post("/totp/setup")
async def totp_setup(request: Request, user: dict = Depends(get_current_user),
                     m: AppModule = Depends(app_module)):
    """Genera un secreto TOTP pendiente para el usuario actual (devuelve QR).

    Si el 2FA ya está activo, exige el `code` actual para poder re-registrar
    el dispositivo: una sesión sin pasar el 2FA no puede desactivar el factor
    en silencio.
    """
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001
        data = {}
    result = m.identity.totp_setup.execute(user["id"], data.get("code") or None)
    return {
        "secret": result["secret"],
        "otpauth_url": result["otpauth_url"],
        "qr_svg": _qr_svg_data_uri(result["otpauth_url"]),
    }


@router.post("/totp/confirm")
async def totp_confirm(request: Request, user: dict = Depends(get_current_user),
                       m: AppModule = Depends(app_module)):
    """Confirma el código y activa el 2FA del usuario actual."""
    data = await request.json()
    m.identity.totp_confirm.execute(user["id"], data.get("code") or "")
    return {"ok": True}


@router.post("/totp/disable")
async def totp_disable(request: Request, user: dict = Depends(get_current_user),
                       m: AppModule = Depends(app_module)):
    """Desactiva el 2FA del usuario actual (requiere un código válido)."""
    data = await request.json()
    m.identity.totp_disable.execute(user["id"], data.get("code") or "")
    return {"ok": True}


@router.post("/logout")
async def logout(request: Request, m: AppModule = Depends(app_module)):
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001
        data = {}
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    access_token = token.strip() if scheme.lower() == "bearer" else ""
    m.identity.logout.execute(access_token or None, data.get("refresh_token"))
    return JSONResponse({"ok": True})
