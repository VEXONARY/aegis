# Auditoría de seguridad — 2026-12-16

Alcance: backend FastAPI (`backend/`), app Expo (`mobile/`), despliegue Docker, configuración de Brevo y dependencias. Rama `feature_auth` (commit `9adb581`), que es la que corre hoy en el contenedor `aegis`. Revisión de código y comprobaciones de solo lectura: no se cambió nada ni se tocó la base del VPS.

> Las rutas de código citadas son las de ese commit, anteriores a la arquitectura modular. Equivalencias actuales: `api/rate_limit.py` → `backend/shared/presentation/rate_limit.py`; `backup/runner.py` → `backend/modules/backups/infrastructure/runner.py`; `services/app_users.py` → `backend/modules/identity/infrastructure/users_repository.py`; `core.crypto` → `backend/shared/infrastructure/crypto.py`. `services/storage.ts` es de la app (`mobile/services/`) y no cambió.

## Resumen

| # | Severidad | Hallazgo |
|---|---|---|
| 1 | Alta | La IP del cliente se puede falsificar y, en Docker, todos los clientes comparten la misma IP — **falsificación corregida** (`ed123ce`) |
| 2 | Alta | Dependencias del backend con vulnerabilidades conocidas (Starlette, python-multipart, cryptography) — **corregido** (`0e25cbf`) |
| 3 | Media | El nombre de la base permite inyectar parámetros de conexión en `psql` y `pg_dump` — **corregido** (`a4cbf97`) |
| 4 | Media | La prueba de conexión sirve para explorar la red interna del servidor — **corregido** (`a4cbf97`, `f4d6afe`) |
| 5 | Media | El secreto TOTP se guarda sin cifrar — **corregido** |
| 6 | Media | En la versión web, los tokens de sesión viven en `localStorage` |
| 7 | Baja | `SESSION_SECRET` sin longitud mínima y usado para dos fines |
| 8 | Baja | `psql` y `pg_dump` heredan todos los secretos del entorno del servidor |
| 9 | Baja | Códigos TOTP reutilizables durante su ventana; sin detección de reutilización de refresh tokens |
| 10 | Baja | Los contadores de bloqueo viven en memoria |
| 11 | Baja | Vulnerabilidades en herramientas de desarrollo de la app (npm) |
| 12 | Info | Remitente de Brevo en un dominio gratuito (Gmail) |
| 13 | Info | Falta recuperar la contraseña y añadir correo a la cuenta antigua |

## Hallazgos

### 1. IP del cliente falsificable y compartida (Alta)

**Qué pasa.** Todos los límites por IP (slowapi en login, registro, verificación y reenvío; el mini-WAF; el bloqueo por cuenta + IP) usan `client_address()` en `api/rate_limit.py`, que toma la última dirección de `X-Forwarded-For` sin comprobar quién la envía. Además, uvicorn arranca con `proxy_headers=True` y `FORWARDED_ALLOW_IPS` incluye `172.16.0.0/12`.

**Comprobado.** En los registros del contenedor, las peticiones de fuera llegan desde `172.18.0.1`, la puerta de enlace de Docker, que está dentro de ese rango de confianza. Por eso:

- Cualquier cliente puede enviar `X-Forwarded-For: <IP inventada>` y obtener límites nuevos en cada petición: se saltan el límite de 5 intentos por minuto, el bloqueo de 8 fallos por cuenta + IP y el mini-WAF. Solo queda el bloqueo de 30 fallos por cuenta.
- Sin esa cabecera, todos los clientes comparten la IP `172.18.0.1`: una sola persona que agote el límite (por ejemplo, 120 peticiones por minuto) deja a todos los demás con errores 429.

**Cómo corregirlo.**
- Usar solo `request.client.host` (uvicorn ya aplica `X-Forwarded-For` cuando el proxy es de confianza) y no leer la cabecera en la app.
- Limitar `FORWARDED_ALLOW_IPS` a la IP exacta del proxy inverso, si lo hay, o a `127.0.0.1`.
- Para conocer la IP real en Docker, poner delante un proxy inverso (Caddy o Nginx) que reescriba `X-Forwarded-For`, o usar `network_mode: host`.

**Estado (2026-12-16, `ed123ce`).** Corregida la falsificación: la app solo usa `request.client.host`; `ProxyHeadersMiddleware` corre dentro de la app y solo acepta `X-Forwarded-For` de `FORWARDED_ALLOW_IPS`, que por defecto es `127.0.0.1` y no admite `*`. Pruebas: cambiar la cabecera ya no evita el 429 y un proxy de confianza sí indica la IP real. **Queda abierto:** con Docker Desktop en Windows las conexiones publicadas siguen llegando desde la puerta de enlace (`172.18.0.1`), así que todos los clientes comparten límite. Para separarlos hace falta un proxy inverso que conozca la IP real y cuya IP se ponga en `FORWARDED_ALLOW_IPS`, o desplegar en Linux sin el proxy de espacio de usuario de Docker.

### 2. Dependencias del backend con vulnerabilidades (Alta)

`pip-audit` sobre `backend/requirements.txt` (las mismas versiones instaladas en el contenedor):

| Paquete | Versión | Avisos | Corregido en |
|---|---|---|---|
| starlette (vía fastapi 0.115.6) | 0.41.3 | 7 | 1.3.1 |
| python-multipart | 0.0.20 | 6 | 0.0.31 |
| cryptography | 44.0.0 | 7 | 50.0.0 |
| jinja2 | 3.1.5 | 1 | 3.1.6 |
| python-dotenv | 1.0.1 | 1 | 1.2.2 |

Starlette y python-multipart procesan cada petición HTTP, así que son las más urgentes. Actualizar `fastapi` arrastra Starlette. Después hay que ejecutar la suite completa.

**Estado (2026-12-16, `0e25cbf`).** Corregido: fastapi 0.168.1 (starlette 1.10.0), uvicorn 0.58.0, python-multipart 0.0.34, cryptography 51.0.1, jinja2 3.1.6 y python-dotenv 1.2.4. `pip-audit` no encuentra vulnerabilidades, pasan las 246 pruebas y la imagen Docker se construye y arranca. Falta reconstruir el contenedor en producción.

### 3. Inyección de parámetros de conexión por el nombre de la base (Media)

**Comprobado.** `build_dsn(dbname='dbname=postgres host=10.0.0.5 sslmode=disable', ...)` pasa la validación y `psql_command` genera `--dbname 'dbname=postgres host=10.0.0.5 sslmode=disable'`. Cuando el valor de `--dbname` contiene `=`, libpq lo interpreta como una cadena de conexión completa. Con eso se puede:

- cambiar el host real (y saltarse cualquier filtro futuro por host);
- desactivar el cifrado (`sslmode=disable`);
- indicar archivos del servidor (`passfile`, `sslkey`, `sslrootcert`, `service`).

Afecta a la prueba de conexión, a la comprobación del estado y a `pg_dump` (`backup/runner.py`).

**Cómo corregirlo.** Rechazar `=` y caracteres de control en el nombre de la base, el usuario y el host al validar, o pasar a `psql` y `pg_dump` una cadena construida con `psycopg.conninfo.make_conninfo`, que entrecomilla cada valor. Hay que quitar también el modo antiguo `--dbname <cadena>` para conexiones que no son URI.

**Estado (2026-12-16, `a4cbf97`).** Corregido: host, usuario, nombre de la base y `sslmode` se validan al leer o construir la conexión (sin `=`, prefijos `postgres://`, caracteres de control, rutas de socket ni varios hosts) y `pg_dump` ya no acepta cadenas «clave=valor».

### 4. La prueba de conexión permite explorar la red interna (Media)

`POST /api/projects/test-connection` conecta a cualquier host y puerto que indique el usuario, y la respuesta distingue «servidor no encontrado», «conexión rechazada», «tiempo agotado» y «contraseña incorrecta». Desde que el registro es abierto, cualquiera con un correo puede crear una cuenta y usar el servidor para:

- ver qué puertos responden en `localhost`, la red de Docker, la LAN y la tailnet (incluido el PostgreSQL del VPS);
- probar contraseñas contra servidores internos, limitado solo por el mini-WAF, que además se salta con el hallazgo 1.

**Cómo corregirlo.**
- Bloquear por defecto las direcciones privadas, de loopback, link-local y de Tailscale (`100.64.0.0/10`), resolviendo el DNS antes de conectar. Si hace falta respaldar bases internas, permitirlas solo con una lista explícita en la configuración.
- Añadir un límite por usuario a la prueba de conexión.
- Considerar si el registro debe seguir abierto a cualquiera o solo por invitación.

**Estado (2026-12-16, `a4cbf97`, `f4d6afe`).** Corregido:
- Antes de conectar se resuelve el host y se rechaza si alguna de sus direcciones no es pública (loopback, privada, enlace local, Tailscale/CGNAT, reservada, multicast). Se pueden autorizar redes con `CONNECTION_ALLOWED_NETWORKS`.
- `PGHOSTADDR` fija la IP comprobada, así que un cambio de DNS entre la comprobación y la conexión no lleva a otra máquina.
- Se aplica a la prueba de conexión, al estado de las bases y a `pg_dump`.
- La prueba de conexión admite 10 intentos por minuto y 60 por hora por cuenta.

Queda pendiente decidir si el registro debe seguir abierto a cualquiera.

### 5. Secreto TOTP sin cifrar (Media)

`totp_secret` y `totp_pending_secret` se guardan en claro en `identity.app_users` (`services/app_users.py`). Quien lea la base, por ejemplo con una copia robada, puede generar los códigos de 2FA de cualquier cuenta. Se pueden cifrar con `core.crypto.encrypt` (Fernet, `ENCRYPTION_KEY`), como ya se hace con los PAT y las conexiones, con una migración para cifrar los secretos existentes.

**Estado (2026-12-16).** Corregido: `totp_secret` y `totp_pending_secret` se guardan cifrados con Fernet (`ENCRYPTION_KEY`). Los secretos antiguos en claro se cifran al arrancar el servicio; si un secreto no se puede descifrar (por ejemplo, tras cambiar la clave), el código se rechaza sin errores. Cambiar `ENCRYPTION_KEY` obliga a volver a configurar el 2FA.

### 6. Tokens en `localStorage` en la web (Media)

En iOS y Android la sesión se guarda en `expo-secure-store`. En el navegador, `services/storage.ts` usa `localStorage`, así que cualquier script inyectado en la página (XSS, una extensión o una dependencia comprometida) puede leer el refresh token, que dura 7 días. No se encontró ningún punto de inyección (no hay `dangerouslySetInnerHTML` ni `eval`), pero la versión web tampoco sirve una Content-Security-Policy.

Mitigaciones: CSP estricta para la web; refresh token más corto en web; o, a medio plazo, mover el refresh token a una cookie `HttpOnly; Secure; SameSite=Strict` solo en web.

### 7. `SESSION_SECRET` sin longitud mínima y con dos usos (Baja)

`SESSION_SECRET` firma los JWT y también es la clave HMAC de los códigos de verificación. La configuración solo exige que no esté vacío. El valor actual tiene 64 caracteres, que es suficiente, pero un valor corto permitiría falsificar sesiones. Conviene exigir al menos 32 caracteres al arrancar y derivar claves separadas para cada uso (por ejemplo, HMAC del secreto con la etiqueta «jwt» o «email-code»).

### 8. Los subprocesos heredan los secretos (Baja)

`_run_psql` y `_dump_command` copian `os.environ` completo, incluidos `DB_PASSWORD`, `SESSION_SECRET`, `ENCRYPTION_KEY`, `BACKUP_ENCRYPTION_KEY` y `BREVO_API_KEY`. `psql` y `pg_dump` no los envían, pero cualquier fallo o un futuro uso de `PG*` los expondría. Basta pasar un entorno mínimo: `PATH`, `HOME`, `LANG` y las variables `PG*` necesarias.

### 9. Reutilización de TOTP y de refresh tokens (Baja)

- **TOTP:** `pyotp.verify(..., valid_window=1)` acepta el mismo código varias veces durante unos 90 segundos. Guardar el último paso usado por cuenta evita reutilizarlo.
- **Refresh tokens:** un refresh token ya rotado simplemente falla. Si alguien lo presenta otra vez, es señal de robo y lo prudente sería revocar todas las sesiones del usuario.

### 10. Bloqueos en memoria (Baja)

Los contadores de fallos de login y los avisos de «ya tienes una cuenta» viven en memoria: se pierden al reiniciar el contenedor y no se comparten si algún día hay más de un proceso. Es aceptable con un solo proceso. Si se escala, habría que pasarlos a PostgreSQL.

### 11. Vulnerabilidades npm en herramientas de la app (Baja)

`npm audit --omit=dev`: 1 crítica (`cross-spawn` 7.0.0–7.1.0, inyección de comandos en Windows) y 3 moderadas (`minimatch` y `@expo/fingerprint`, vía `expo`). Son herramientas de compilación, no código que llegue al teléfono, pero se ejecutan en este PC con Windows. `npm audit fix` las corrige sin cambios mayores. Después hay que comprobar `npm run typecheck` y la app.

### 12. Remitente de Brevo en Gmail (Info)

La clave de Brevo es válida y tiene permisos limitados (Brevo responde «no autorizada» para leer la cuenta, lo cual es buena práctica). El remitente es una dirección `@gmail.com`: Gmail publica DMARC y Brevo no puede firmar con DKIM en nombre de `gmail.com`, así que es probable que los códigos acaben en spam o no lleguen. Conviene usar un dominio propio verificado en Brevo (SPF, DKIM y DMARC). El envío real aún no se ha probado.

### 13. Huecos funcionales con impacto en seguridad (Info)

- ~~No hay «Olvidé mi contraseña»~~ — **hecho (2026-12-17):** restablecimiento con un código por correo y los mismos límites que la verificación.
- ~~La cuenta creada antes de la migración `0004` no tiene correo~~ — **resuelto (2026-12-17):** se le guardó un correo confirmado al pasar el login a solo correo.
- Cambiar el correo o la contraseña debería pedir la contraseña actual y avisar al correo anterior.

## Lo que está bien

- **Aislamiento entre cuentas:** todas las rutas de cuentas, proyectos, historial, trabajos, auditoría y descargas filtran por `owner_user_id`, y los recursos ajenos responden 404.
- **Descargas:** resuelven la ruta real y comprueban que esté dentro de `BACKUP_DIR` (sin path traversal) y descifran sobre la marcha.
- **Secretos:**
  - PAT, conexiones y copias cifrados con Fernet.
  - Refresh tokens guardados como hash y rotados en una transacción.
  - Contraseñas con PBKDF2-SHA256 de 600 000 iteraciones y migración de hash al vuelo.
  - Revocación de access tokens al cerrar sesión.
- **Registro y login (rama `feature_auth`):** sin enumeración de correos, hash ficticio, códigos con HMAC, límites de intentos y reenvíos, auditoría sin datos sensibles.
- **API:**
  - Cabeceras de seguridad (`nosniff`, `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'`, `Referrer-Policy: no-referrer`).
  - CORS restringido y sin credenciales.
  - OpenAPI desactivado.
  - JSON mal formado responde 400 y no 500.
- **Docker:**
  - Usuario sin privilegios.
  - Sistema de archivos de solo lectura, `cap_drop: ALL` y `no-new-privileges`.
  - Puerto publicado solo en `127.0.0.1` por defecto.
  - `.env` excluido de la imagen.
- **Git:** no hay `.env`, claves, copias ni cadenas de conexión en el historial.
- **Base de la app:** conexión con `DB_SSLMODE=require`.

## Orden recomendado

1. Hallazgo 1 (IP real) y hallazgo 2 (actualizar dependencias): afectan a todo el tráfico.
2. Hallazgos 3 y 4: validar conexiones y bloquear redes internas antes de abrir el registro fuera de la red local.
3. Hallazgo 5 (cifrar TOTP) y 12 (remitente con dominio propio).
4. El resto, junto con la recuperación de contraseña.
