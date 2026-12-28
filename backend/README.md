# Backend de Aegis

API privada FastAPI que gestiona usuarios, conexiones PostgreSQL, copias de seguridad y su programación. PostgreSQL es **obligatorio** para el catálogo de la aplicación (cuentas, sesiones, proyectos, trabajos, historial y auditoría). El cliente móvil nunca recibe credenciales de PostgreSQL ni claves de cifrado del servidor.

Este directorio es el punto de entrada del servicio: contiene la composición de módulos, los casos de uso, los adaptadores PostgreSQL y de `pg_dump`, el esquema y las migraciones, la CLI de administración local y las pruebas.

## Qué hace

- **Identidad y sesiones**: alta local de administradores, login con usuario/contraseña y TOTP opcional, JWT de acceso de corta duración, refresh tokens rotativos, revocación, perfil y cambio de contraseña.
- **Cuentas y proyectos**: cuentas de proveedores (Supabase), grupos de conexión y proyectos PostgreSQL/Supabase con validación de conexión y estado actual de la base.
- **Importación**: lista y crea proyectos desde un token de acceso (PAT) de Supabase.
- **Backups**: encola copias manuales, ejecuta copias programadas con cron por proyecto, genera `.dump` y `.sql` con `pg_dump`, los cifra en disco, sirve descargas y mantiene retención local y opcionalmente remota (S3 compatible).
- **Auditoría y operación**: registra acciones, purga datos antiguos, expone `/api/health`, `/api/ready` y `/api/instance`, y ofrece un modo de mantenimiento que detiene planificador, worker y escrituras.

## Requisitos

- Python 3.12 (ver `requirements.txt`).
- PostgreSQL 16 o compatible para el catálogo de Aegis, accesible desde el servidor.
- `pg_dump` y `pg_restore` instalados en el servidor (el `Dockerfile` instala `postgresql-client-18` desde el repositorio PGDG).
- Claves únicas de cifrado y sesión generadas antes del primer arranque.

## Puesta en marcha

```sh
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Completa DB_*, ENCRYPTION_KEY, BACKUP_ENCRYPTION_KEY y SESSION_SECRET en .env
python main.py
```

Genera las claves Fernet y el secreto de sesión:

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # ENCRYPTION_KEY
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # BACKUP_ENCRYPTION_KEY
python -c "import secrets; print(secrets.token_urlsafe(48))"                               # SESSION_SECRET
```

`ENCRYPTION_KEY` cifra PAT y cadenas de conexión; `BACKUP_ENCRYPTION_KEY` cifra los archivos de backup. Son independientes y **no se pueden cambiar una vez guardados datos** sin migrar o perder el acceso a lo cifrado. Cambiar `ENCRYPTION_KEY` también obliga a reconfigurar el 2FA.

### Primer administrador

No hay registro público. Se crea localmente, sin exponer una ruta HTTP:

```sh
cd backend
python admin_cli.py bootstrap
```

Para recuperar una cuenta administradora existente: `python admin_cli.py reset-admin` (pide la contraseña por entrada oculta y revoca las sesiones refresh anteriores). En Docker se ejecuta con `docker compose run --rm --entrypoint python backend admin_cli.py bootstrap`.

## Configuración

`shared/infrastructure/config.py` carga `backend/.env` y valida los valores al arrancar. Los secretos admiten la variante `<NOMBRE>_FILE` para leerlos desde un archivo (usado por `docker-compose.internal-postgres.yml`).

| Variable | Uso |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE` | Conexión a la base del catálogo (`DB_SSLMODE=require` por defecto). Alternativa: `DATABASE_URL` si `DB_HOST` está vacío. |
| `DB_POOL_MAX_SIZE` | Máximo de conexiones reutilizables del pool (5 por defecto). |
| `ENCRYPTION_KEY`, `BACKUP_ENCRYPTION_KEY` | Claves Fernet obligatorias; el servicio no arranca si son inválidas. |
| `SESSION_SECRET` | Secreto obligatorio para firmar tokens de sesión. |
| `BACKUP_DIR`, `BACKUP_KEEP_COUNT`, `BACKUP_TIMEOUT_SECONDS`, `BACKUP_MIN_FREE_MB` | Directorio de copias cifradas, retención local por proyecto, límite de `pg_dump` y espacio libre mínimo. |
| `AUDIT_RETENTION_DAYS`, `HISTORY_RETENTION_DAYS` | Retención antes de la purga semanal (365 días por defecto). |
| `OFFSITE_*` | Copia remota opcional a almacenamiento S3/R2/B2/MinIO (`OFFSITE_ENABLED=on`). |
| `API_HOST`, `API_PORT`, `CORS_ALLOWED_ORIGINS`, `API_DOCS_ENABLED` | Escucha de la API, orígenes web autorizados y activación de `/api/docs`. |
| `FORWARDED_ALLOW_IPS` | IP exacta del proxy inverso autorizado a enviar `X-Forwarded-For`; `*` se rechaza. |
| `CONNECTION_ALLOWED_NETWORKS`, `CONNECTION_ALLOWED_PORTS` | CIDR internos permitidos como destino de copias (vacío por defecto: solo redes públicas; puerto `5432` por defecto). |
| `JWT_TTL_MINUTES`, `REFRESH_TTL_DAYS`, `PBKDF2_ITERATIONS` | Duración de sesiones y coste del hash de contraseñas. |
| `THROTTLE_*` | Límites anti-ráfaga por IP para `/api/*`. |
| `MAINTENANCE_MODE`, `INSTANCE_ID`, `LOG_LEVEL` | Modo de mantenimiento, identificador persistente de instancia y nivel de log. |

Ver la referencia completa en [`docs/configuracion/README.md`](../docs/configuracion/README.md) y la plantilla en [`.env.example`](.env.example).

## Arquitectura

Sigue una **clean architecture modular por dominio, estilo NestJS**: cada dominio es autocontenido y un archivo `<dominio>_module.py` declara qué construye, qué exporta y qué necesita de otros módulos. `backend/tests/test_architecture.py` vigila las reglas de dependencia.

```
backend/
  main.py              run(): logging, prepare(), scheduler, worker y uvicorn
  app_module.py        AppModule: compone módulos, conecta el relé ScheduleSync y prepare()
  admin_cli.py         alta y recuperación local de administradores
  shared/              transversal sin dominio de negocio
    shared_module.py   cifrado de secretos (SecretCipher)
    domain/            errores de dominio
    application/       puertos transversales
    infrastructure/    config, database, crypto, postgres_client/, rate limit
    presentation/      create_app, errores, dependencies (auth), throttle
  modules/<dominio>/
    <dominio>_module.py   providers / exports / controller
    domain/               entidades y reglas puras
    application/          ports.py (Protocol) y use_cases/ (una clase por caso)
    infrastructure/       repositorios PostgreSQL y adaptadores externos
    presentation/         controller.py y presenters.py (entidad → JSON)
  db/                  schema.postgres.sql y migrations/postgres/
  tests/               unitarias, integración y arquitectura
```

| Módulo | Responsabilidad |
|---|---|
| `shared` | Configuración, pool PostgreSQL, cifrado de secretos, cliente PostgreSQL genérico (bloqueo de redes internas, contraseña por entorno), FastAPI y autenticación Bearer. |
| `audit` | Registro, listado y purga de eventos. |
| `accounts` | Cuentas de proveedor con PAT cifrado y grupos de conexión. |
| `identity` | Usuarios, login, sesiones, 2FA, perfil, cambio de contraseña y hashing. |
| `projects` | Proyectos, conexiones, importación Supabase, validación de cron y relé `schedule_sync`. |
| `backups` | Cola de trabajos, ejecución `pg_dump`, descargas, copia S3, programación y retención. |

`AppModule` instancia los módulos en orden de dependencias: `shared → audit → accounts → identity → projects → backups`. `projects` no conoce a `backups`; expone un relé `schedule_sync` que `app_module.py` conecta con el scheduler de `backups`.

### Arranque

`python main.py` llama a `run()`:

1. Configura logging (consola y `data/logs/app.log` rotativo).
2. Ejecuta `app_module.prepare()`: aplica migraciones, crea `BACKUP_DIR`, cifra secretos TOTP heredados, purga retención, elimina restos de backups sin cifrar, sincroniza la copia remota si está activada y marca como `interrupted` los trabajos que dejó a medias el proceso anterior.
3. Levanta FastAPI con uvicorn y, salvo en modo mantenimiento:
   - `AsyncIOScheduler` en UTC con la purga semanal (lunes 04:00 UTC).
   - Sincronización de los cron de backups por proyecto.
   - `requested_jobs_worker()`, bucle que consume la cola de backups pedidos desde la app.

### Cómo funciona una petición

Los controllers son delgados: reciben `Depends(app_module)` y delegan en `m.<dominio>.<caso_de_uso>.execute(...)`. `get_current_user` (`shared/presentation/dependencies.py`) solo lee la cabecera `Authorization`; `identity.resolve_session` comprueba firma JWT, lista negra y usuario activo contra PostgreSQL. Las rutas de escritura administrativa usan `require_admin` y todos los casos de uso filtran por `owner_user_id`.

### Cómo funciona un backup

1. **Solicitud**: `POST /api/projects/{id}/backup-jobs` (con `Idempotency-Key`) encola un trabajo y devuelve `queued`; el scheduler dispara los proyectos con cron.
2. **Ejecución**: el worker toma el trabajo, descifra la conexión y llama a `PgDumpBackupRunner` con un lock por proyecto.
3. **Volcado**: `pg_dump --format=custom --compress=9` con `shell=False`, contraseña entregada por variables de entorno de libpq, timeout y comprobación de espacio libre; genera `.dump` y `.sql` (este último con `pg_restore --file`, sin conexión).
4. **Cifrado y Persistencia**: ambos archivos se cifran con `BACKUP_ENCRYPTION_KEY` (Fernet) en `BACKUP_DIR/<slug>/` como `.dump.enc` y `.sql.enc`; el claro se borra. Se registra el resultado en historial y auditoría, y se aplica la retención local y la copia remota opcional.
5. **Descarga**: `GET /api/backups/{id}/download?format=dump|sql` descifra al vuelo para la app, que ofrece `.dump` para restaurar o `.sql` para leer.

## API

Bajo `/api` (documentación OpenAPI solo si `API_DOCS_ENABLED=true`):

| Prefijo | Contenido |
|---|---|
| `/api/auth` | `login`, `refresh`, `logout`, `me`, `profile`, `change-password`, `totp/setup`, `totp/confirm`, `totp/disable` |
| `/api/accounts` | cuentas de proveedor (altas, consulta, edición, baja) |
| `/api/projects` | proyectos, prueba y estado de conexión, alta/edición/archivado/restauración; meses anidados `/{id}/backup-jobs`, `/{id}/history` y `/{id}/device-backups` (herencia de ejecutor Android) |
| `/api/import` | `fetch` y `create` para importar proyectos de Supabase |
| `/api/backups` | estado de trabajos, listado y descarga de copias |
| `/api/audit` | eventos de auditoría del usuario autenticado |
| `/api/health`, `/api/ready`, `/api/instance` | estado del proceso, comprobación de base/migraciones/disco/`pg_dump`, y versión/compatibilidad/ID de instancia |

Detalle de rutas y respuestas en [`docs/api/README.md`](../docs/api/README.md).

## Seguridad

- El catálogo usa PostgreSQL con un `search_path` fijo (`identity, integrations, app, backups, audit, public`); el esquema y las migraciones están en `db/`.
- PAT y conexiones se cifran con `ENCRYPTION_KEY`; refresh tokens se guardan hasheados; los archivos de copia se cifran con `BACKUP_ENCRYPTION_KEY`.
- `shared/infrastructure/postgres_client` valida el destino antes de conectar (`resolve_destination`), bloquea redes internas salvo `CONNECTION_ALLOWED_NETWORKS` y pasa la contraseña por entorno, nunca en `argv`. Hueco conocido: la prueba opcional de importación Supabase en `modules/projects/infrastructure/providers/supabase_api.py` ejecuta `psql` con la URI completa; queda pendiente como tarea aparte.
- Middleware de cabeceras de seguridad, CORS restringido, `ProxyHeadersMiddleware` con `FORWARDED_ALLOW_IPS`, límite de intentos de login, mini-WAF por IP y modo mantenimiento.
- Ver más en [`docs/seguridad/README.md`](../docs/seguridad/README.md).

## Pruebas

```sh
cd backend
pytest -p no:cacheprovider
```

Las pruebas con datos requieren `TEST_DATABASE_URL` apuntando a una base PostgreSQL desechable (su nombre debe incluir `test`); sin esa variable se omiten. Nunca apuntes `TEST_DATABASE_URL` a datos reales: las fixtures limpian los schemas de Aegis. Incluyen pruebas unitarias con fakes, de integración y de reglas de arquitectura. Ver [`docs/pruebas/README.md`](../docs/pruebas/README.md).

## Docker y despliegue

El `Dockerfile` corre `python main.py` como usuario sin privilegios y `docker-compose.yml` publica la API solo en `127.0.0.1:8080` por defecto, montando `./data` para backups y logs. Para una instancia nueva con PostgreSQL interno:

```sh
scripts/init-instance.sh --new
docker compose -p aegis-mi-equipo \
  -f docker-compose.yml -f docker-compose.internal-postgres.yml up -d --build
```

Guía completa de despliegue, secretos y operación en [`docs/despliegue/README.md`](../docs/despliegue/README.md) y [`docs/operacion/README.md`](../docs/operacion/README.md).

## Documentación relacionada

- [Arquitectura](../docs/arquitectura/README.md)
- [API](../docs/api/README.md)
- [Persistencia PostgreSQL](../docs/datos/README.md)
- [Backups](../docs/backups/README.md)
- [Configuración](../docs/configuracion/README.md)
- [App móvil](../docs/movil/README.md)
