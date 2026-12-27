"""SharedModule: los adaptadores transversales que usan varios módulos.

Equivale a un CoreModule de NestJS. No conoce ningún dominio: crea una sola
vez lo que comparten los módulos y se lo pasa en su constructor.

Qué va en `shared/`: configuración, base de datos,
cifrado de secretos, cliente PostgreSQL y lo que usa más de un módulo. Lo que
solo usa un módulo vive en ese módulo.

exports:
    secret_cipher  cifra secretos en reposo: PAT (accounts) y conexiones (projects)
"""

from __future__ import annotations

from shared.application.ports import SecretCipher
from shared.infrastructure.secret_cipher import FernetSecretCipher


class SharedModule:
    def __init__(self) -> None:
        # --- providers / exports ---
        self.secret_cipher: SecretCipher = FernetSecretCipher()
