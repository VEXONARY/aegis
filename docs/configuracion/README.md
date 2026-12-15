# Configuración

Copia `backend/.env.example` a `backend/.env`. Configura valores únicos para `ENCRYPTION_KEY`, `BACKUP_ENCRYPTION_KEY` y `SESSION_SECRET`.

`ENCRYPTION_KEY` y `BACKUP_ENCRYPTION_KEY` deben ser claves Fernet (32 bytes en base64 url-safe, 44 caracteres). El servicio no arranca si alguna está mal formada. Genera cada una con:

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Cambiar una clave impide descifrar lo que ya se cifró con la anterior: hazlo solo antes de guardar conexiones o backups, o tras migrar los datos.

| Variable | Uso |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE` | Conexión obligatoria a PostgreSQL. `DB_PORT` vale `5432` y `DB_SSLMODE` vale `require` si no se indican. |
| `DATABASE_URL` | Alternativa en una sola URI; solo se usa si `DB_HOST` está vacío. |
| `DB_POOL_MAX_SIZE` | Conexiones simultáneas máximas que el backend mantiene abiertas y reutiliza (por defecto 5). Ajústalo al límite de clientes del pooler. |
| `BACKUP_DIR` | Directorio de archivos de backup cifrados. |
| `BACKUP_KEEP_COUNT` | Cantidad local máxima por proyecto. |
| `BACKUP_TIMEOUT_SECONDS` | Tiempo límite de `pg_dump`. |
| `BACKUP_MIN_FREE_MB` | Espacio libre mínimo antes de iniciar una copia. |
| `OFFSITE_*` | Destino S3 compatible opcional. |
| `API_HOST`, `API_PORT` | Dirección de escucha de la API. |
| `CORS_ALLOWED_ORIGINS` | Orígenes web autorizados por CORS, separados por comas. Por defecto permite `http://localhost:8081` y `http://127.0.0.1:8081` para Expo Web local. |
| `API_DOCS_ENABLED` | Habilita o deshabilita OpenAPI. |
| `JWT_TTL_MINUTES`, `REFRESH_TTL_DAYS` | Duración de sesiones. |

Los datos de conexión a la base (`DB_*` o `DATABASE_URL`) y las claves son secretos exclusivos del servidor. La app móvil solo necesita `EXPO_PUBLIC_API_URL`.
