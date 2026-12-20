"""Autenticación de la API mediante JWT, refresh token y TOTP."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse

from presentation.http import presenters
from presentation.http.dependencies import Container, container, get_current_user
from presentation.http.rate_limit import client_address, limiter
from services import audit as audit_srv
from services import app_users as app_users_srv
from services import email_brevo
from services import email_verification as verification_srv
from services import password_reset as password_reset_srv
from services import registration as registration_srv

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
INVALID_CODE = "El código no es correcto o ya venció. Revísalo o pide uno nuevo."
EMAIL_UNAVAILABLE = "Ahora no podemos enviar correos. Inténtalo de nuevo en unos minutos."
RESET_ACCEPTED = "Si hay una cuenta con ese correo, te enviamos un código para cambiar tu contraseña."


async def _json_body(request: Request) -> dict:
    # Un JSON mal formado lo convierte en 400 el manejador global de la app.
    data = await request.json()
    return data if isinstance(data, dict) else {}


def _text(data: dict, key: str) -> str:
    value = data.get(key)
    return value if isinstance(value, str) else ""


@router.post("/register")
@limiter.limit("10/hour")
async def register(request: Request):
    """Crea una cuenta pendiente y envía un código de verificación al correo.

    No inicia sesión: la cuenta solo puede entrar después de confirmar el
    correo. Si el correo ya está registrado, la respuesta es la misma.
    """
    data = await _json_body(request)
    try:
        outcome, user_id = registration_srv.register(
            _text(data, "username"), _text(data, "email"),
            _text(data, "password"), _text(data, "phone") or None,
        )
    except registration_srv.UsernameTaken as exc:
        return JSONResponse({"detail": str(exc)}, status_code=409)
    except registration_srv.RegistrationError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)
    except registration_srv.EmailUnavailable:
        audit_srv.log_action("account_register", "error", detalle="no se pudo enviar el correo")
        return JSONResponse({"detail": EMAIL_UNAVAILABLE}, status_code=503)
    audit_srv.log_action("account_register", "ok" if outcome == registration_srv.CREATED else outcome,
                         app_user_id=user_id)
    return JSONResponse({"detail": REGISTER_ACCEPTED}, status_code=202)


@router.post("/verify-email")
@limiter.limit("10/minute")
@limiter.limit("30/hour")
async def verify_email(request: Request):
    """Confirma el correo con el código recibido. Después, la cuenta puede entrar."""
    data = await _json_body(request)
    user_id = verification_srv.verify(_text(data, "email"), _text(data, "code"))
    if user_id is None:
        audit_srv.log_action("email_verify", "error", detalle="código incorrecto o vencido")
        return JSONResponse({"detail": INVALID_CODE}, status_code=400)
    audit_srv.log_action("email_verify", "ok", app_user_id=user_id)
    return JSONResponse({"ok": True, "detail": "Tu correo está confirmado. Ya puedes entrar."})


@router.post("/resend-code")
@limiter.limit("3/minute")
@limiter.limit("10/hour")
async def resend_code(request: Request):
    """Envía un código nuevo si la cuenta está pendiente (respuesta uniforme)."""
    data = await _json_body(request)
    try:
        outcome = verification_srv.resend(_text(data, "email"))
    except email_brevo.EmailDeliveryError:
        audit_srv.log_action("email_code_resend", "error", detalle="no se pudo enviar el correo")
        return JSONResponse({"detail": EMAIL_UNAVAILABLE}, status_code=503)
    audit_srv.log_action("email_code_resend", outcome)
    return JSONResponse({"detail": RESEND_ACCEPTED}, status_code=202)


@router.post("/forgot-password")
@limiter.limit("6/minute")
@limiter.limit("20/hour")
async def forgot_password(request: Request, background: BackgroundTasks):
    """Envía un código para cambiar la contraseña (respuesta siempre igual).

    El correo se envía en segundo plano: la respuesta tarda lo mismo exista o
    no la cuenta, y un fallo de Brevo tampoco revela nada.
    """
    data = await _json_body(request)
    try:
        outcome, deliver = password_reset_srv.request(_text(data, "email"))
    except password_reset_srv.RequestsBlocked as blocked:
        audit_srv.log_action("password_reset_request", "blocked")
        return JSONResponse(
            {"detail": str(blocked)},
            status_code=429,
            headers={"Retry-After": str(blocked.retry_after_seconds)},
        )
    if deliver is not None:
        background.add_task(deliver)
    audit_srv.log_action("password_reset_request", outcome)
    return JSONResponse({"detail": RESET_ACCEPTED}, status_code=202)


@router.post("/verify-reset-code")
@limiter.limit("10/minute")
@limiter.limit("30/hour")
async def verify_reset_code(request: Request):
    """Comprueba el código sin gastarlo, antes de pedir la contraseña nueva."""
    data = await _json_body(request)
    user_id = password_reset_srv.check(_text(data, "email"), _text(data, "code"))
    if user_id is None:
        audit_srv.log_action("password_reset_check", "error", detalle="código incorrecto o vencido")
        return JSONResponse({"detail": INVALID_CODE}, status_code=400)
    audit_srv.log_action("password_reset_check", "ok", app_user_id=user_id)
    return JSONResponse({"ok": True, "detail": "Código correcto. Ahora elige tu contraseña nueva."})


@router.post("/reset-password")
@limiter.limit("10/minute")
@limiter.limit("30/hour")
async def reset_password(request: Request):
    """Cambia la contraseña con el código recibido y cierra todas las sesiones."""
    data = await _json_body(request)
    try:
        user_id = password_reset_srv.reset(
            _text(data, "email"), _text(data, "code"), _text(data, "password")
        )
    except password_reset_srv.PasswordResetError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)
    if user_id is None:
        audit_srv.log_action("password_reset", "error", detalle="código incorrecto o vencido")
        return JSONResponse({"detail": INVALID_CODE}, status_code=400)
    audit_srv.log_action("password_reset", "ok", app_user_id=user_id)
    return JSONResponse({"ok": True, "detail": "Tu contraseña se cambió. Ya puedes entrar con la nueva."})


@router.post("/login")
@limiter.limit("5/minute")
@limiter.limit("60/hour")
async def login(request: Request, c: Container = Depends(container)):
    """Inicia sesión con correo y contraseña (solo cuentas verificadas).

    Solo se acepta el correo, nunca el nombre de usuario. «identifier» se
    admite como sinónimo de «email» para versiones anteriores de la app.
    """
    data = await _json_body(request)
    identifier = (_text(data, "email") or _text(data, "identifier")).strip()
    result = c.login.execute(
        identifier, _text(data, "password"), _text(data, "code"), client_address(request)
    )
    return JSONResponse(presenters.session_payload(
        result.user, c.tokens.create_access(result.user), result.refresh_token
    ))


@router.get("/me")
async def me(user: dict = Depends(get_current_user), c: Container = Depends(container)) -> dict:
    return presenters.me(user, c.get_me.execute(user["id"]))


@router.post("/refresh")
async def refresh_token(request: Request, c: Container = Depends(container)):
    """Renueva el access token usando el refresh token nativo."""
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001
        data = {}
    result = c.refresh_session.execute(data.get("refresh_token"))
    return JSONResponse(presenters.session_payload(
        result.user, c.tokens.create_access(result.user), result.refresh_token
    ))


@router.post("/totp/setup")
async def totp_setup(request: Request, user: dict = Depends(get_current_user)):
    """Genera un secreto TOTP pendiente para el usuario actual (devuelve QR).

    Si el 2FA ya está activo, exige el `code` actual para poder re-registrar
    el dispositivo: una sesión sin pasar el 2FA no puede desactivar el factor
    en silencio.
    """
    try:
        try:
            data = await request.json()
        except Exception:  # noqa: BLE001
            data = {}
        result = app_users_srv.generate_totp_secret(user["id"], data.get("code") or None)
    except app_users_srv.AppUserError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)
    audit_srv.log_action("totp_setup", "ok", app_user_id=user["id"])
    return {
        "secret": result["secret"],
        "otpauth_url": result["otpauth_url"],
        "qr_svg": _qr_svg_data_uri(result["otpauth_url"]),
    }


@router.post("/totp/confirm")
async def totp_confirm(request: Request, user: dict = Depends(get_current_user)):
    """Confirma el código y activa el 2FA del usuario actual."""
    data = await request.json()
    code = data.get("code") or ""
    try:
        app_users_srv.confirm_totp(user["id"], code)
    except app_users_srv.AppUserError as exc:
        audit_srv.log_action("totp_confirm", "error", app_user_id=user["id"],
                             detalle=str(exc))
        return JSONResponse({"detail": str(exc)}, status_code=400)
    audit_srv.log_action("totp_confirm", "ok", app_user_id=user["id"])
    return {"ok": True}


@router.post("/totp/disable")
async def totp_disable(request: Request, user: dict = Depends(get_current_user)):
    """Desactiva el 2FA del usuario actual (requiere un código válido)."""
    data = await request.json()
    code = data.get("code") or ""
    try:
        app_users_srv.disable_totp(user["id"], code)
    except app_users_srv.AppUserError as exc:
        audit_srv.log_action("totp_disable", "error", app_user_id=user["id"],
                             detalle=str(exc))
        return JSONResponse({"detail": str(exc)}, status_code=400)
    audit_srv.log_action("totp_disable", "ok", app_user_id=user["id"])
    return {"ok": True}


@router.post("/logout")
async def logout(request: Request, c: Container = Depends(container)):
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001
        data = {}
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    access_token = token.strip() if scheme.lower() == "bearer" else ""
    c.logout.execute(access_token or None, data.get("refresh_token"))
    return JSONResponse({"ok": True})
