"""Textos que comparten varios casos de uso del módulo identity.

`*_DETAIL` va al log de auditoría; el resto es el `detail` que ve el usuario.
"""

INVALID_CODE = "El código no es correcto o ya venció. Revísalo o pide uno nuevo."
INVALID_CODE_DETAIL = "código incorrecto o vencido"
EMAIL_FAILED_DETAIL = "no se pudo enviar el correo"
