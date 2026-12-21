"""Textos de los correos de la cuenta (español, sencillos y sin datos sensibles)."""

from __future__ import annotations

from html import escape

_BRAND = "#7C5CFF"


def _wrap(title: str, body_html: str) -> str:
    return (
        '<div style="font-family:Arial,Helvetica,sans-serif;background:#0F0B1E;padding:32px">'
        '<div style="max-width:480px;margin:0 auto;background:#1A1430;border-radius:16px;'
        'padding:28px;color:#EDE9FF">'
        f'<h1 style="font-size:20px;margin:0 0 16px;color:#FFFFFF">{escape(title)}</h1>'
        f"{body_html}"
        '<p style="font-size:12px;color:#9C94C4;margin-top:28px">Aegis · Copias de seguridad '
        "de tus bases de datos</p></div></div>"
    )


def verification_code(username: str, code: str, minutes: int) -> tuple[str, str, str]:
    """Devuelve (asunto, html, texto) del correo con el código de verificación."""
    # El código no va en el asunto: se vería en notificaciones de bloqueo y
    # en los registros de los servidores de correo.
    subject = "Tu código para confirmar tu correo en Aegis"
    text = (
        f"Hola {username}:\n\n"
        f"Tu código para confirmar tu correo en Aegis es: {code}\n\n"
        f"Vence en {minutes} minutos y solo sirve una vez.\n"
        "Si no creaste una cuenta en Aegis, ignora este mensaje.\n"
    )
    html = _wrap(
        "Confirma tu correo",
        f'<p style="font-size:15px">Hola {escape(username)}:</p>'
        '<p style="font-size:15px">Escribe este código en la app para activar tu cuenta:</p>'
        f'<p style="font-size:34px;letter-spacing:8px;font-weight:bold;color:{_BRAND};'
        f'text-align:center;margin:24px 0">{escape(code)}</p>'
        f'<p style="font-size:13px;color:#C9C2EE">Vence en {minutes} minutos y solo sirve una vez. '
        "Si no creaste una cuenta en Aegis, ignora este mensaje.</p>",
    )
    return subject, html, text


def account_exists() -> tuple[str, str, str]:
    """Aviso al dueño cuando alguien intenta registrarse con su correo."""
    subject = "Alguien intentó crear una cuenta con tu correo"
    text = (
        "Hola:\n\n"
        "Alguien intentó crear una cuenta nueva en Aegis con este correo, pero ya tienes una.\n"
        "Si fuiste tú, entra con tu correo y tu contraseña. Si la olvidaste, toca\n"
        "«¿Olvidaste tu contraseña?» en la app para cambiarla.\n"
        "Si no fuiste tú, no tienes que hacer nada: tu cuenta sigue protegida.\n"
    )
    html = _wrap(
        "Ya tienes una cuenta",
        '<p style="font-size:15px">Alguien intentó crear una cuenta nueva en Aegis con este '
        "correo, pero ya tienes una.</p>"
        '<p style="font-size:15px">Si fuiste tú, entra con tu correo y tu contraseña. Si la '
        "olvidaste, toca «¿Olvidaste tu contraseña?» en la app para cambiarla. Si no fuiste "
        "tú, no tienes que hacer nada: tu cuenta sigue protegida.</p>",
    )
    return subject, html, text


def password_reset_code(username: str, code: str, minutes: int) -> tuple[str, str, str]:
    """Devuelve (asunto, html, texto) del correo con el código para cambiar la contraseña."""
    subject = "Tu código para cambiar tu contraseña de Aegis"
    text = (
        f"Hola {username}:\n\n"
        f"Tu código para cambiar tu contraseña de Aegis es: {code}\n\n"
        f"Vence en {minutes} minutos y solo sirve una vez.\n"
        "Si no pediste cambiar tu contraseña, ignora este mensaje: tu contraseña\n"
        "actual sigue funcionando y nadie puede cambiarla sin este código.\n"
    )
    html = _wrap(
        "Cambia tu contraseña",
        f'<p style="font-size:15px">Hola {escape(username)}:</p>'
        '<p style="font-size:15px">Escribe este código en la app para elegir una contraseña nueva:</p>'
        f'<p style="font-size:34px;letter-spacing:8px;font-weight:bold;color:{_BRAND};'
        f'text-align:center;margin:24px 0">{escape(code)}</p>'
        f'<p style="font-size:13px;color:#C9C2EE">Vence en {minutes} minutos y solo sirve una vez. '
        "Si no pediste cambiar tu contraseña, ignora este mensaje: tu contraseña actual sigue "
        "funcionando y nadie puede cambiarla sin este código.</p>",
    )
    return subject, html, text


def password_changed(username: str) -> tuple[str, str, str]:
    """Aviso al dueño de que su contraseña se acaba de cambiar."""
    subject = "Tu contraseña de Aegis se cambió"
    text = (
        f"Hola {username}:\n\n"
        "La contraseña de tu cuenta de Aegis se acaba de cambiar y cerramos todas tus sesiones.\n"
        "Si fuiste tú, no tienes que hacer nada.\n"
        "Si no fuiste tú, toca «¿Olvidaste tu contraseña?» en la app para elegir otra cuanto antes.\n"
    )
    html = _wrap(
        "Tu contraseña se cambió",
        f'<p style="font-size:15px">Hola {escape(username)}:</p>'
        '<p style="font-size:15px">La contraseña de tu cuenta de Aegis se acaba de cambiar y '
        "cerramos todas tus sesiones.</p>"
        '<p style="font-size:15px">Si fuiste tú, no tienes que hacer nada. Si no fuiste tú, toca '
        "«¿Olvidaste tu contraseña?» en la app para elegir otra cuanto antes.</p>",
    )
    return subject, html, text


class AegisEmailTemplates:
    """Adaptador del puerto `EmailTemplates`."""

    def verification_code(self, username, code, minutes) -> tuple[str, str, str]:
        return verification_code(username, code, minutes)

    def account_exists(self) -> tuple[str, str, str]:
        return account_exists()

    def password_reset_code(self, username, code, minutes) -> tuple[str, str, str]:
        return password_reset_code(username, code, minutes)

    def password_changed(self, username) -> tuple[str, str, str]:
        return password_changed(username)
