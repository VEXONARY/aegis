"""Controller del módulo identity: autenticación con JWT, refresh token y TOTP."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from modules.identity.presentation import presenters
from shared.infrastructure.config import settings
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


REGISTER_ACCEPTED = "Te enviamos un código a tu correo. Escríbelo para activar tu cuenta."
RESEND_ACCEPTED = "Si tu cuenta está pendiente de confirmar, te enviamos un código nuevo."
RESET_ACCEPTED = "Si hay una cuenta con ese correo, te enviamos un código para cambiar tu contraseña."


async def _json_body(request: Request) -> dict:
    # Un JSON mal formado lo convierte en 400 el manejador global de la app.
    data = await request.json()
    return data if isinstance(data, dict) else {}


def _text(data: dict, key: str) -> str:
    value = data.get(key)
    return value if isinstance(value, str) else ""


def _require_public_registration() -> None:
    if not settings().public_registration_enabled:
        raise HTTPException(
            status_code=403,
            detail="El registro público está deshabilitado en esta instancia.",
        )


@router.post("/register")
@limiter.limit("10/hour")
async def register(request: Request, m: AppModule = Depends(app_module)):
    """Crea una cuenta pendiente y envía un código de verificación al correo.

    No inicia sesión: la cuenta solo puede entrar después de confirmar el
    correo. Si el usuario o el correo ya tienen una cuenta confirmada,
    responde 409 con el motivo.
    """
    _require_public_registration()
    data = await _json_body(request)
    m.identity.register.execute(
        _text(data, "username"), _text(data, "email"),
        _text(data, "password"), _text(data, "phone") or None,
    )
    return JSONResponse({"detail": REGISTER_ACCEPTED}, status_code=202)


@router.post("/availability")
@limiter.limit("20/minute")
@limiter.limit("120/hour")
async def availability(request: Request, m: AppModule = Depends(app_module)):
    """Dice si un nombre de usuario y un correo están libres para registrarse.

    La app lo llama al salir de cada campo del registro. Va por POST para que el
    correo no quede en la URL ni en los registros de acceso. Cada campo vale
    true (libre), false (en uso) o null (no se envió).
    """
    _require_public_registration()
    data = await _json_body(request)
    return m.identity.check_availability.execute(_text(data, "username"), _text(data, "email"))


@router.post("/verify-email")
@limiter.limit("10/minute")
@limiter.limit("30/hour")
async def verify_email(request: Request, m: AppModule = Depends(app_module)):
    """Confirma el correo con el código recibido. Después, la cuenta puede entrar."""
    data = await _json_body(request)
    m.identity.verify_email.execute(_text(data, "email"), _text(data, "code"))
    return JSONResponse({"ok": True, "detail": "Tu correo está confirmado. Ya puedes entrar."})


@router.post("/resend-code")
@limiter.limit("3/minute")
@limiter.limit("10/hour")
async def resend_code(request: Request, m: AppModule = Depends(app_module)):
    """Envía un código nuevo si la cuenta está pendiente (respuesta uniforme)."""
    _require_public_registration()
    data = await _json_body(request)
    m.identity.resend_code.execute(_text(data, "email"))
    return JSONResponse({"detail": RESEND_ACCEPTED}, status_code=202)


@router.post("/forgot-password")
@limiter.limit("6/minute")
@limiter.limit("20/hour")
async def forgot_password(request: Request, background: BackgroundTasks,
                          m: AppModule = Depends(app_module)):
    """Envía un código para cambiar la contraseña (respuesta siempre igual).

    El correo se envía en segundo plano: la respuesta tarda lo mismo exista o
    no la cuenta, y un fallo de Brevo tampoco revela nada.
    """
    data = await _json_body(request)
    _, deliver = m.identity.request_password_reset.execute(_text(data, "email"))
    if deliver is not None:
        background.add_task(deliver)
    return JSONResponse({"detail": RESET_ACCEPTED}, status_code=202)


@router.post("/verify-reset-code")
@limiter.limit("10/minute")
@limiter.limit("30/hour")
async def verify_reset_code(request: Request, m: AppModule = Depends(app_module)):
    """Comprueba el código sin gastarlo, antes de pedir la contraseña nueva."""
    data = await _json_body(request)
    m.identity.check_reset_code.execute(_text(data, "email"), _text(data, "code"))
    return JSONResponse({"ok": True, "detail": "Código correcto. Ahora elige tu contraseña nueva."})


@router.post("/reset-password")
@limiter.limit("10/minute")
@limiter.limit("30/hour")
async def reset_password(request: Request, m: AppModule = Depends(app_module)):
    """Cambia la contraseña con el código recibido y cierra todas las sesiones."""
    data = await _json_body(request)
    m.identity.reset_password.execute(
        _text(data, "email"), _text(data, "code"), _text(data, "password")
    )
    return JSONResponse({"ok": True, "detail": "Tu contraseña se cambió. Ya puedes entrar con la nueva."})


@router.post("/login")
@limiter.limit("5/minute")
@limiter.limit("60/hour")
async def login(request: Request, m: AppModule = Depends(app_module)):
    """Inicia sesión con nombre de usuario o correo y contraseña.

    El cliente actual envía «username». «identifier» y «email» se mantienen
    como alias para versiones anteriores y clientes que usan correo.
    """
    data = await _json_body(request)
    identifier = (
        _text(data, "username") or _text(data, "identifier") or _text(data, "email")
    ).strip()
    result = m.identity.login.execute(
        identifier, _text(data, "password"), _text(data, "code"), client_address(request)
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
