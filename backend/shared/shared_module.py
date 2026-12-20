"""SharedModule: los adaptadores transversales que usan varios módulos.

Equivale a un CoreModule de NestJS. No conoce ningún dominio: crea una sola
vez lo que comparten los módulos y se lo pasa en su constructor.

exports:
    secret_cipher  cifra secretos en reposo: PAT (accounts) y conexiones (projects)
    email_sender   envía correo transaccional con Brevo
"""

from __future__ import annotations

from shared.application.ports import EmailSender, SecretCipher
from shared.infrastructure.brevo import BrevoEmailSender
from shared.infrastructure.secret_cipher import FernetSecretCipher


class SharedModule:
    def __init__(self) -> None:
        self.secret_cipher: SecretCipher = FernetSecretCipher()
        self.email_sender: EmailSender = BrevoEmailSender()
