"""Autenticación de la API mediante JWT, refresh token y TOTP."""

from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse

from presentation.http.dependencies import get_current_user
from presentation.http.rate_limit import client_address, limiter
from infrastructure.config import settings
from infrastructure.security import jwt
from infrastructure.security.jwt import create_token
from services import access_blacklist
from services import audit as audit_srv
from services import refresh_tokens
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
BAD_CREDENTIALS = "Correo o contraseña incorrectos."
RESET_ACCEPTED = "Si hay una cuenta con ese correo, te enviamos un código para cambiar tu contraseña."


def _user_payload(user: dict) -> dict:
    return {"id": user["id"], "username": user["username"], "rol": user["rol"],
            "email": user.get("email"),
            "totp_enabled": bool(user.get("totp_enabled"))}


def _session_payload(user: dict, refresh: str) -> dict:
    return {
        "access_token": create_token(user),
        "refresh_token": refresh,
        "expires_in": settings().jwt_ttl_seconds,
        "token_type": "bearer",
        "user": _user_payload(user),
    }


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
async def login(request: Request):
    """Inicia sesión con correo y contraseña (solo cuentas verificadas).

    Solo se acepta el correo, nunca el nombre de usuario. «identifier» se
    admite como sinónimo de «email» para versiones anteriores de la app.
    """
    data = await _json_body(request)
    identifier = (_text(data, "email") or _text(data, "identifier")).strip()
    password = _text(data, "password")
    ip = client_address(request)
    if not identifier or not password:
        return JSONResponse(
            {"detail": "Escribe tu correo y tu contraseña."}, status_code=400
        )
    if not app_users_srv.looks_like_email(identifier):
        return JSONResponse(
            {"detail": "Inicia sesión con tu correo electrónico, no con tu nombre de usuario."},
            status_code=400,
        )

    key = app_users_srv.lockout_key(identifier)
    if app_users_srv.get_lock_seconds(key, ip) > 0:
        audit_srv.log_action("app_login", "error", detalle="intento sobre cuenta bloqueada")
        # Respuesta uniforme: no revela si la cuenta existe ni si está bloqueada.
        return JSONResponse({"detail": BAD_CREDENTIALS}, status_code=401)

    user = app_users_srv.authenticate(identifier, password)
    if user is None:
        attempts, locked_now = app_users_srv.record_failed_login(key, ip)
        audit_srv.log_action("app_login", "error",
                             detalle=f"credenciales incorrectas (fallo #{attempts})")
        if locked_now:
            logging.getLogger("security").warning(
                "Bloqueo temporal de inicio de sesión por %s min tras varios fallos.",
                app_users_srv.LOCKOUT_MINUTES,
            )
        return JSONResponse({"detail": BAD_CREDENTIALS}, status_code=401)

    # La contraseña ya es correcta: indicar que falta confirmar el correo no
    # revela nada a quien no la conoce.
    if not user.get("email_verified"):
        audit_srv.log_action("app_login", "error", app_user_id=user["id"],
                             detalle="correo sin verificar")
        return JSONResponse(
            {"detail": "Antes de entrar, confirma tu correo con el código que te enviamos.",
             "email_verification_required": True, "email": user.get("email")},
            status_code=403,
        )

    # 2FA: si la cuenta tiene TOTP activo, el primer paso solo valida la contraseña.
    code = _text(data, "code").strip()
    if user.get("totp_enabled") and not app_users_srv.verify_totp_code(user["id"], code):
        attempts, locked_now = app_users_srv.record_failed_login(key, ip)
        audit_srv.log_action(
            "app_login_2fa", "error", app_user_id=user["id"],
            detalle=f"código 2FA inválido (fallo #{attempts})",
        )
        if locked_now:
            logging.getLogger("security").warning(
                "Bloqueo temporal de inicio de sesión por %s min tras fallos de 2FA.",
                app_users_srv.LOCKOUT_MINUTES,
            )
        return JSONResponse(
            {"detail": "El código de verificación (2FA) es incorrecto.",
             "totp_required": True},
            status_code=401,
        )

    app_users_srv.reset_failed_logins(key, ip)
    payload = _session_payload(user, refresh_tokens.refresh_store.create(user))
    audit_srv.log_action("app_login", "ok", app_user_id=user["id"])
    return JSONResponse(payload)


@router.get("/me")
async def me(user: dict = Depends(get_current_user)) -> dict:
    totp = app_users_srv.totp_enabled_for(user["id"])
    raw = app_users_srv.get_app_user_by_id(user["id"]) or {}
    return {"id": user["id"], "username": user["username"], "rol": user["rol"],
            "email": raw.get("email"), "totp_enabled": totp}


@router.post("/refresh")
async def refresh_token(request: Request):
    """Renueva el access token usando el refresh token nativo."""
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001
        data = {}
    raw = data.get("refresh_token")
    rotated = refresh_tokens.refresh_store.validate_and_rotate(raw) if raw else None
    if rotated is None:
        return JSONResponse({"detail": "Sesión expirada."}, status_code=401)
    new_refresh, entry = rotated
    raw_user = app_users_srv.get_app_user_by_id(entry["user_id"])
    # Si el usuario fue eliminado o desactivado, se rechaza la renovación y se
    # revoca la sesión: no seguimos rotando tokens de forma inútil.
    if raw_user is None or not raw_user.get("activo"):
        refresh_tokens.refresh_store.revoke(new_refresh)
        return JSONResponse({"detail": "Sesión expirada."}, status_code=401)
    return JSONResponse(_session_payload(raw_user, new_refresh))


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
async def logout(request: Request):
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001
        data = {}
    raw = data.get("refresh_token")
    if raw:
        refresh_tokens.refresh_store.revoke(raw)
    # Invalida también el access token presente (si lo hay) en el header.
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        try:
            claims = jwt.decode_token(token.strip())
        except jwt.InvalidToken:
            pass
        else:
            if claims.get("jti"):
                access_blacklist.blacklist.revoke(claims["jti"], int(claims.get("exp", 0)))
    return JSONResponse({"ok": True})
