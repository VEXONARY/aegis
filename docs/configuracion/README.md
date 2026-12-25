# Configuración

Copia `backend/.env.example` a `backend/.env`. Configura valores únicos para `ENCRYPTION_KEY`, `BACKUP_ENCRYPTION_KEY` y `SESSION_SECRET`.

`ENCRYPTION_KEY` y `BACKUP_ENCRYPTION_KEY` deben ser claves Fernet (32 bytes en base64 url-safe, 44 caracteres). El servicio no arranca si alguna está mal formada. Genera cada una con:

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Cambiar una clave impide descifrar lo que ya se cifró con la anterior: hazlo solo antes de guardar conexiones o backups, o tras migrar los datos. Cambiar `ENCRYPTION_KEY` también obliga a volver a configurar el 2FA, porque su secreto se guarda cifrado con ella.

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
| `CONNECTION_ALLOWED_NETWORKS` | Redes internas a las que Aegis puede conectarse para respaldar bases, separadas por comas (por ejemplo `192.168.1.0/24,100.64.0.0/10`). Vacío por defecto: solo direcciones públicas. Una red mal escrita impide arrancar. |
| `CONNECTION_ALLOWED_PORTS` | Puertos permitidos para las redes internas autorizadas. Por defecto, solo `5432`. Separa varios valores con comas, por ejemplo `5432,6432`. |
| `FORWARDED_ALLOW_IPS` | IP del proxy inverso que puede indicar la IP real del cliente con `X-Forwarded-For` (por defecto `127.0.0.1`). No pongas rangos por los que entren clientes, como la red de Docker `172.16.0.0/12`, ni `*` (se rechaza al arrancar): cualquiera podría falsificar su IP y saltarse los límites. |
| `JWT_TTL_MINUTES`, `REFRESH_TTL_DAYS` | Duración de sesiones. |
| `BREVO_API_KEY` | Clave de la API v3 de Brevo (empieza por `xkeysib-`) para enviar los códigos de verificación. Sin ella, el registro de cuentas nuevas responde que el envío de correos no está disponible. |
| `EMAIL_SENDER_ADDRESS`, `EMAIL_SENDER_NAME` | Remitente de los correos; debe ser un correo o dominio verificado en Brevo. Obligatorio si hay `BREVO_API_KEY`. |
| `EMAIL_CODE_TTL_MINUTES` | Minutos de validez del código (entre 5 y 60; 10 por defecto). |
| `BREVO_API_URL` | Solo para pruebas con un simulador. Por defecto `https://api.brevo.com/v3`; solo admite `http://` en `localhost`. |

El servicio no arranca si `BREVO_API_KEY` no tiene el formato de la API v3 (por ejemplo, si es una clave SMTP `xsmtpsib-`), si falta un remitente válido o si `BREVO_API_URL` no usa HTTPS. El error nunca repite la clave.

Los datos de conexión a la base (`DB_*` o `DATABASE_URL`) y las claves son secretos exclusivos del servidor. La app móvil solo necesita `EXPO_PUBLIC_API_URL`.
