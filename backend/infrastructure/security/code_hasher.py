"""HMAC-SHA256 con SESSION_SECRET para los códigos enviados por correo."""

from __future__ import annotations

import hashlib
import hmac

from shared.infrastructure.config import settings


class HmacCodeHasher:
    def digest(self, message: str) -> str:
        key = settings().session_secret.encode("utf-8")
        return hmac.new(key, message.encode("utf-8"), hashlib.sha256).hexdigest()
