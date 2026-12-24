# API

FastAPI expone los recursos consumidos por la app Expo bajo `/api`. El backend valida JWT, limita intentos, registra auditoría y aplica el filtro de propietario en cada acceso a cuentas, proyectos, jobs y artefactos.

## Rutas principales

- `/api/auth`: registro con correo verificado, login, refresh, perfil y TOTP (detalle abajo).
- `/api/accounts`: cuentas de proveedor propias.
- `/api/projects`: proyectos y prueba de conexión PostgreSQL.
  - `GET /api/projects/{id}/connection`: comprueba si la base guardada responde ahora. Devuelve `estado` (`conectada`, `desconectada` o `sin_comprobar` cuando el servidor no tiene `psql`), `detalle`, `server_version` y `latency_ms`. Nunca devuelve la conexión. Tiempo máximo: 8 s.
- `/api/import`: importación de recursos Supabase.
- `/api/backups`: trabajos, historial y descargas.
- `/api/audit`: eventos de la cuenta autenticada.
- `/api/health`: estado del servicio.

La API exige PostgreSQL configurado por `DATABASE_URL`. No expone credenciales de servidor al cliente. La documentación OpenAPI se habilita solo con `API_DOCS_ENABLED=true`.

## Registro e inicio de sesión

| Método y ruta | Cuerpo | Respuestas |
|---|---|---|
| `POST /api/auth/register` | `username`, `email`, `password`, `phone` (opcional) | `202` con `detail` (también si el correo es de una cuenta pendiente: se reenvía su código); `400` dato no válido (la contraseña necesita de 12 a 256 caracteres con minúscula, mayúscula, número y carácter especial); `409` el usuario o el correo ya tienen una cuenta, con el motivo en `detail`; `503` no se puede enviar correo. No inicia sesión. Límite: 10 por hora por IP. |
| `POST /api/auth/availability` | `username` y/o `email` | `200` con `{"username": true\|false\|null, "email": true\|false\|null}`: `true` libre, `false` en uso, `null` no enviado. Un correo de cuenta pendiente cuenta como libre. La app lo llama al salir de cada campo del registro. Límite: 20 por minuto y 120 por hora por IP. |
| `POST /api/auth/verify-email` | `email`, `code` | `200` correo confirmado; `400` código incorrecto, vencido, agotado o correo desconocido (mismo mensaje). |
| `POST /api/auth/resend-code` | `email` | `202` con el mismo `detail` en todos los casos; `503` si Brevo falla. |
| `POST /api/auth/forgot-password` | `email` | `202` con el mismo `detail` siempre (exista o no la cuenta, y aunque Brevo falle). Solo las cuentas activas con el correo confirmado reciben un código de 6 dígitos, enviado en segundo plano. Límite: 6 por minuto y 20 por hora por IP; 60 s entre envíos y 5 al día por cuenta. Tras 3 peticiones seguidas para un mismo correo (exista o no la cuenta), responde `429` con `Retry-After` durante 15 minutos. |
| `POST /api/auth/verify-reset-code` | `email`, `code` | `200` si el código es válido, sin gastarlo (la app lo usa antes de pedir la contraseña nueva); `400` si es incorrecto o venció. Comparte con `reset-password` los 5 intentos por código; no envía correos ni cierra sesiones. |
| `POST /api/auth/reset-password` | `email`, `code`, `password` | `200` si el código es válido: cambia la contraseña, cierra todas las sesiones, quita el bloqueo por intentos y avisa por correo. `400` si el código es incorrecto, vencido o ya usado (5 intentos por código), o si la contraseña nueva no cumple los requisitos (en ese caso el código no se gasta). |
| `PATCH /api/auth/profile` | `username` (sesión autenticada) | `200` con el nombre actualizado; `400` si no cumple el formato; `409` si ya está en uso. El cambio se registra en auditoría. |
| `POST /api/auth/change-password` | `current_password`, `new_password` (sesión autenticada) | `200` cambia la contraseña y revoca las sesiones refresh; `400` si la contraseña actual no coincide, la nueva no cumple los requisitos o repite la actual. Límite: 5 por minuto y 30 por hora por IP. |
| `POST /api/auth/login` | `username` (nombre de usuario o correo), `password`, `code` (TOTP, si aplica). Se aceptan `identifier` y `email` por compatibilidad. | `200` con `access_token`, `refresh_token` y `user`; `400` si falta el usuario/correo o la contraseña; `401` credenciales incorrectas (mensaje uniforme) o `totp_required`; `403` con `email_verification_required: true` y `email` si la contraseña es correcta pero el correo no está confirmado. |

Reglas:

- `username`: 3 a 32 caracteres (letras, números, `.`, `_`, `-`), único sin distinguir mayúsculas.
- El nombre de usuario se puede cambiar desde el perfil; conserva las mismas reglas y unicidad que en el registro.
- `email`: único sin distinguir mayúsculas; se guarda en minúsculas.
- `password`: entre 12 y 256 caracteres.
- `phone`: opcional, de 7 a 15 dígitos con `+` inicial opcional; se guardan solo los dígitos.
- El código tiene 6 dígitos, caduca a los `EMAIL_CODE_TTL_MINUTES` (10 por defecto), sirve una vez y admite 5 intentos. Pedir otro invalida el anterior; hay 60 s de espera entre envíos y como mucho 5 envíos por cuenta cada 24 horas.
- Las cuentas que no confirman su correo en 24 horas se eliminan en el siguiente registro, liberando el usuario y el correo.
- Límites por IP: registro 10/hora; verificación 10/minuto y 30/hora; reenvío 3/minuto y 10/hora; login 5/minuto y 60/hora.

`/api/auth/me` y `/api/auth/refresh` incluyen `email` en el usuario.
