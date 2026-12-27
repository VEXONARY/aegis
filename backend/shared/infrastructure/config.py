"""Configuración central del sistema.

Carga las variables de entorno desde un archivo `.env` (raíz del proyecto)
y las expone de forma tipada. Todas las credenciales viven aquí y nunca
hardcodeadas en el código.
"""

from __future__ import annotations

import base64
import binascii
import ipaddress
import os
from pathlib import Path

from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo


PROJECT_ROOT = Path(__file__).resolve().parents[2]  # backend/
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"


class Settings:
    def __init__(self, env_file: Path | None = None) -> None:
        env_file = env_file or DEFAULT_ENV_FILE
        if env_file.exists():
            load_dotenv(env_file)

        self.package_dir = PROJECT_ROOT

        self.encryption_key: str = self._fernet_key("ENCRYPTION_KEY")

        self.backup_encryption_key: str = self._fernet_key("BACKUP_ENCRYPTION_KEY")

        self.api_docs_enabled: bool = os.getenv("API_DOCS_ENABLED", "").strip().lower() in ("1", "true", "yes", "on")

        try:
            self.pbkdf2_iterations: int = int(os.getenv("PBKDF2_ITERATIONS", "600000"))
        except ValueError:
            self.pbkdf2_iterations = 600_000

        # Access JWT de corta duración + refresh token rotativo para la app móvil.
        self.jwt_ttl_seconds: int = self._int_env("JWT_TTL_MINUTES", 60) * 60
        self.refresh_ttl_seconds: int = self._int_env("REFRESH_TTL_DAYS", 7) * 24 * 3600

        # Mini-WAF por IP (A5): corta ráfagas anómalas hacia /api/*.
        self.throttle_max_requests: int = self._int_env("THROTTLE_MAX_REQUESTS", 120)
        self.throttle_window_seconds: int = self._int_env("THROTTLE_WINDOW_SECONDS", 60)
        self.throttle_block_seconds: int = self._int_env("THROTTLE_BLOCK_SECONDS", 120)

        self.session_secret: str = self._required("SESSION_SECRET")
        self.instance_id: str | None = self._optional_file("INSTANCE_ID")
        self.maintenance_mode: bool = self._bool_env("MAINTENANCE_MODE", False)

        # Cadena de conexión de psycopg para la base de la app (URL o «clave=valor»).
        self.database_url: str = self._database_conninfo()
        # Conexiones simultáneas máximas a la base de la app (el pooler de Supabase limita clientes).
        self.db_pool_max_size: int = max(1, self._int_env("DB_POOL_MAX_SIZE", 5))
        self.backup_dir: Path = Path(os.getenv("BACKUP_DIR", str(PROJECT_ROOT / "data" / "backups")))

        self.backup_keep_count: int = self._int_env("BACKUP_KEEP_COUNT", 10)
        self.backup_timeout_seconds: int = self._int_env("BACKUP_TIMEOUT_SECONDS", 600)
        self.backup_min_free_mb: int = self._int_env("BACKUP_MIN_FREE_MB", 1024)
        # Retención de tablas de log (purga semanal automática).
        self.audit_retention_days: int = self._int_env("AUDIT_RETENTION_DAYS", 365)
        self.history_retention_days: int = self._int_env("HISTORY_RETENTION_DAYS", 365)

        self.api_host: str = os.getenv("API_HOST", "0.0.0.0")
        self.api_port: int = self._int_env("API_PORT", 8080)
        self.cors_allowed_origins: list[str] = [
            origin.strip().rstrip("/")
            for origin in os.getenv(
                "CORS_ALLOWED_ORIGINS",
                "http://localhost:8081,http://127.0.0.1:8081",
            ).split(",")
            if origin.strip()
        ]

        # Proxies de confianza: solo una conexión que venga de estas IP puede
        # indicar la IP real del cliente con X-Forwarded-For. Debe ser la IP
        # exacta del proxy inverso, nunca un rango por el que entren clientes
        # (en Docker todos llegan desde la puerta de enlace 172.x).
        self.forwarded_allow_ips: str = (
            os.getenv("FORWARDED_ALLOW_IPS", "").strip() or "127.0.0.1"
        )
        if "*" in [part.strip() for part in self.forwarded_allow_ips.split(",")]:
            raise RuntimeError(
                "FORWARDED_ALLOW_IPS no puede ser «*»: cualquiera podría falsificar su IP. "
                "Indica solo la IP del proxy inverso, por ejemplo 127.0.0.1."
            )

        self.log_level: str = os.getenv("LOG_LEVEL", "INFO").strip().upper()

        # Copia fuera del sitio (S3 / R2 / B2 / MinIO). Requiere OFFSITE_ENABLED=on.
        self.offsite_enabled: bool = os.getenv("OFFSITE_ENABLED", "").strip().lower() in ("1", "true", "yes", "on")
        self.offsite_endpoint: str = os.getenv("OFFSITE_ENDPOINT", "").strip()
        self.offsite_region: str = os.getenv("OFFSITE_REGION", "auto").strip()
        self.offsite_access_key: str = os.getenv("OFFSITE_ACCESS_KEY", "")
        self.offsite_secret_key: str = os.getenv("OFFSITE_SECRET_KEY", "")
        self.offsite_bucket: str = os.getenv("OFFSITE_BUCKET", "").strip()
        self.offsite_prefix: str = os.getenv("OFFSITE_PREFIX", "backups").strip() or "backups"
        self.offsite_keep_count: int = self._int_env("OFFSITE_KEEP_COUNT", 30)

        # Redes internas a las que se permite conectar para respaldar bases
        # (por defecto ninguna: solo direcciones públicas).
        self.connection_allowed_networks: list = self._networks("CONNECTION_ALLOWED_NETWORKS")
        self.connection_allowed_ports: set[int] = self._ports("CONNECTION_ALLOWED_PORTS", {5432})


    @staticmethod
    def _required(name: str) -> str:
        value = os.getenv(name, "").strip()
        if not value:
            secret_file = os.getenv(f"{name}_FILE", "").strip()
            if secret_file:
                try:
                    value = Path(secret_file).read_text(encoding="utf-8").strip()
                except OSError:
                    raise RuntimeError(
                        f"No se pudo leer el archivo de secreto configurado en {name}_FILE."
                    ) from None
        if not value:
            raise RuntimeError(
                f"Falta la variable de entorno obligatoria {name!r}. "
                f"Revisa el archivo .env o define {name} o un archivo mediante {name}_FILE."
            )
        return value

    @staticmethod
    def _optional_file(name: str) -> str | None:
        value = os.getenv(name, "").strip()
        secret_file = os.getenv(f"{name}_FILE", "").strip()
        if not value and secret_file:
            try:
                value = Path(secret_file).read_text(encoding="utf-8").strip()
            except OSError:
                raise RuntimeError(
                    f"No se pudo leer el archivo de configuración indicado en {name}_FILE."
                ) from None
        return value or None

    @staticmethod
    def _bool_env(name: str, default: bool) -> bool:
        value = os.getenv(name)
        if value is None or not value.strip():
            return default
        return value.strip().lower() in {"1", "true", "yes", "on"}

    @classmethod
    def _fernet_key(cls, name: str) -> str:
        """Exige una clave Fernet válida al arrancar en lugar de fallar al cifrar."""
        value = cls._required(name)
        try:
            valid = len(base64.urlsafe_b64decode(value.encode("ascii"))) == 32
        except (binascii.Error, UnicodeEncodeError, ValueError):
            valid = False
        if not valid:
            raise RuntimeError(
                f"La variable {name!r} no es una clave Fernet válida (32 bytes en base64 url-safe). "
                "Genera una con: python -c \"from cryptography.fernet import Fernet; "
                "print(Fernet.generate_key().decode())\""
            )
        return value

    @classmethod
    def _database_conninfo(cls) -> str:
        """Conexión a la base de la app desde DB_HOST, DB_PORT, DB_NAME, DB_USER,
        DB_PASSWORD y DB_SSLMODE. Si no hay DB_HOST, se usa DATABASE_URL."""
        if os.getenv("DB_HOST", "").strip():
            port = os.getenv("DB_PORT", "").strip() or "5432"
            if not port.isdigit():
                raise RuntimeError("DB_PORT debe ser un número de puerto, por ejemplo 5432.")
            return make_conninfo(
                host=cls._required("DB_HOST"),
                port=port,
                dbname=cls._required("DB_NAME"),
                user=cls._required("DB_USER"),
                password=cls._required("DB_PASSWORD"),
                sslmode=os.getenv("DB_SSLMODE", "").strip() or "require",
            )
        url = os.getenv("DATABASE_URL", "").strip()
        if not url:
            raise RuntimeError(
                "Falta la conexión a la base de datos: define DB_HOST, DB_PORT, DB_NAME, "
                "DB_USER, DB_PASSWORD y DB_SSLMODE en el archivo .env (usa .env.example)."
            )
        if not url.startswith(("postgres://", "postgresql://")):
            raise RuntimeError("DATABASE_URL debe usar el protocolo PostgreSQL.")
        return url

    @staticmethod
    def _networks(name: str) -> list:
        networks = []
        for part in os.getenv(name, "").split(","):
            part = part.strip()
            if not part:
                continue
            try:
                networks.append(ipaddress.ip_network(part, strict=False))
            except ValueError:
                raise RuntimeError(
                    f"{name} tiene una red no válida: {part!r}. Usa redes separadas por comas, "
                    "por ejemplo 10.0.0.0/8,192.168.1.0/24."
                ) from None
        return networks

    @staticmethod
    def _ports(name: str, default: set[int]) -> set[int]:
        raw = os.getenv(name, "").strip()
        if not raw:
            return set(default)
        ports: set[int] = set()
        for part in raw.split(","):
            value = part.strip()
            try:
                port = int(value)
            except ValueError:
                raise RuntimeError(f"{name} contiene un puerto no válido: {value!r}.") from None
            if not 1 <= port <= 65535:
                raise RuntimeError(f"{name} debe contener puertos entre 1 y 65535.")
            ports.add(port)
        return ports

    @staticmethod
    def _int_env(name: str, default: int) -> int:
        try:
            return int(os.getenv(name, default))
        except ValueError:
            return default


def get_settings(env_file: Path | None = None) -> Settings:
    return Settings(env_file)


_settings: Settings | None = None


def settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
