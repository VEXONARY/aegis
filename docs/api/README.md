# API

FastAPI expone los recursos consumidos por la app Expo bajo `/api`. El backend valida JWT, limita intentos, registra auditoría y aplica el filtro de propietario en cada acceso a cuentas, proyectos, jobs y artefactos.

## Rutas principales

- `/api/auth`: login por usuario, refresh de sesión, perfil, cambio de contraseña y TOTP.
- `/api/accounts`: cuentas de proveedor propias.
- `/api/projects`: proyectos y prueba de conexión PostgreSQL.
  - `GET /api/projects/{id}/connection`: comprueba si la base guardada responde ahora. Devuelve `estado` (`conectada`, `desconectada` o `sin_comprobar` cuando el servidor no tiene `psql`), `detalle`, `server_version` y `latency_ms`. Nunca devuelve la conexión. Tiempo máximo: 8 s.
- `/api/import`: importación de recursos Supabase.
- `/api/backups`: trabajos, historial y descargas.
- `/api/audit`: eventos de la cuenta autenticada.
- `/api/health`: estado del servicio.

La API exige PostgreSQL configurado por `DATABASE_URL`. No expone credenciales de servidor al cliente. La documentación OpenAPI se habilita solo con `API_DOCS_ENABLED=true`.

## Acceso por usuario

Las cuentas se crean y recuperan localmente desde el contenedor con `backend/admin_cli.py`. No hay registro público, verificación por correo ni recuperación por email.

| Método y ruta | Cuerpo | Respuestas |
|---|---|---|
| `POST /api/auth/login` | `username`, `password`, `code` (TOTP, si aplica). `identifier` se acepta como alias de `username`. | `200` con access token, refresh token y usuario; `400` si falta usuario o contraseña; `401` credenciales incorrectas o `totp_required`. |
| `POST /api/auth/refresh` | `refresh_token` | `200` con tokens rotados; `401` si la sesión venció o fue revocada. |
| `POST /api/auth/logout` | `refresh_token` (cabecera Bearer opcional) | `200` revoca la sesión. |
| `GET /api/auth/me` | Sesión autenticada | Devuelve id, usuario, rol y estado de TOTP. |
| `PATCH /api/auth/profile` | `username` (sesión autenticada) | `200` con el nombre actualizado; `400` si el formato no es válido; `409` si ya está en uso. |
| `POST /api/auth/change-password` | `current_password`, `new_password` (sesión autenticada) | `200` cambia la contraseña y revoca sesiones refresh; `400` si la actual no coincide, la nueva no cumple o repite la actual. Límite: 5 por minuto y 30 por hora por IP. |

El nombre de usuario admite de 3 a 32 letras, números, punto, guion y guion bajo, con unicidad sin distinguir mayúsculas. Las contraseñas tienen de 12 a 256 caracteres. Las cuentas existentes y sus sesiones no se eliminan al retirar los flujos de correo.
