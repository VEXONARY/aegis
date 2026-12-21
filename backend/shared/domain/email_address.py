"""Forma de una dirección de correo (la usan la configuración y el módulo identity)."""

from __future__ import annotations

import re

# Correo razonable: algo@dominio.tld, sin espacios. La comprobación real la
# hace el código de verificación que llega al buzón.
EMAIL_PATTERN = re.compile(r"[^@\s]{1,64}@[^@\s]+\.[A-Za-z]{2,}")
