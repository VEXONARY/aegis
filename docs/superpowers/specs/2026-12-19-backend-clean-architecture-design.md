# Backend con clean architecture — diseño

Fecha: 2026-12-19 · Rama: `refactor/clean-architecture` (sale de `feature_auth`)

## Intención

El backend es difícil de leer y entender, y cada funcionalidad nueva lo complica más. Los servicios mezclan reglas de negocio con SQL, los handlers HTTP deciden permisos y escriben la auditoría, y todo circula como `dict`. Queremos un backend donde se sepa **dónde va cada cosa**: una regla de negocio en un sitio, una consulta SQL en otro y un endpoint en otro. Añadir una funcionalidad debe ser seguir un patrón conocido.

## Objetivos

- Separar el código en cuatro capas con dependencias hacia dentro: `domain` ← `application` ← `infrastructure` / `presentation`.
- Un caso de uso por acción de negocio, con un nombre que diga lo que hace (`RequestPasswordReset`, `EnqueueBackup`).
- Sacar todo el SQL de los servicios y llevarlo a repositorios PostgreSQL.
- Handlers HTTP delgados: leen la petición, llaman a un caso de uso y traducen el resultado o el error a HTTP.
- Un único sitio donde se conectan las implementaciones (composition root).

## No objetivos

- No cambiar la API: rutas, códigos de estado, cuerpos JSON y mensajes `detail` siguen siendo idénticos. La app móvil no se toca.
- No cambiar el esquema ni las migraciones de PostgreSQL.
- No pasar a async/ORM: el acceso a datos sigue siendo psycopg síncrono con el pool actual.
- No añadir funcionalidades nuevas.

## Anti-objetivos (fracaso aunque funcione)

- Más capas de las que ayudan: interfaces sin un segundo uso real ni valor para las pruebas, o clases que solo reenvían llamadas. Si una capa no aclara nada, no se crea.
- Perder seguridad: el cifrado de conexiones y backups, la redacción de secretos, el aislamiento por `owner_user_id`, la revocación de tokens, los bloqueos de login y los límites de peticiones deben comportarse exactamente igual.
- Dejar el código a medias entre dos estructuras sin decir qué falta.

## Restricciones

- Convenciones del repo (`AGENTS.md`): Python con 4 espacios y `snake_case`; handlers delgados; la conexión a la base solo en el servidor; nada de secretos en Git.
- Las pruebas parchean rutas de módulo concretas (`runner.subprocess`, `postgres.shutil`, `email_brevo.deliver`, `postgres._getaddrinfo`…). Cada archivo que se mueva obliga a actualizar esas pruebas en el mismo commit.
- Un commit por cambio lógico, con el estilo `refactor(backend): …`. Cada commit deja las pruebas pasando.
- Entorno local: ahora mismo no están instaladas las dependencias (`psycopg` falta) ni hay `TEST_DATABASE_URL`, y Docker Desktop está parado. Sin PostgreSQL, las pruebas con datos se saltan. Antes de empezar hace falta un entorno virtual con `requirements-dev.txt` y, para tener una red de seguridad real, una base de pruebas desechable (por ejemplo un contenedor `postgres` con una base `aegis_test`).

## Enfoques considerados

1. **Clean architecture con capas globales y subcarpetas por contexto (elegido).** `domain/`, `application/`, `infrastructure/` y `presentation/`, cada una dividida por contexto (`identity`, `accounts`, `projects`, `backups`, `audit`). Las capas se ven a simple vista y siguen el diseño que propusimos y aprobaste.
2. **Por módulos verticales** (`modules/identity/{domain,application,...}`). Junta todo lo de una funcionalidad, pero repite la estructura de capas en cada módulo y esconde las capas, que es justo lo que queremos que se lea.
3. **Mínimo: solo repositorios.** Sacar el SQL a repositorios y dejar los servicios tal cual. Es barato, pero no arregla los handlers gordos ni da un sitio claro a las reglas de negocio.

Elegido el 1 por ser el diseño aprobado. Además, agrupa por contexto dentro de cada capa, con lo que se obtiene la mayor parte de la ventaja del 2.

> **Cambio de decisión (2026-12-20, pedido por el usuario):** la arquitectura final es **clean architecture modular por dominio, al estilo NestJS** (variante del enfoque 2). Cada dominio es un módulo autocontenido con su propio archivo de módulo, que declara lo que crea (*providers*), lo que expone (*exports*), lo que necesita de otros módulos (*imports*) y su router (*controller*). La sección «Estructura modular final» manda sobre «Estructura objetivo»; esta última describe solo el paso intermedio (tareas 1–7).

## Estructura modular final (manda)

```
backend/
  main.py                        # run(): logging, prepare(), scheduler, worker y uvicorn (Dockerfile sin cambios)
  app_module.py                  # como AppModule: crea los módulos en orden, conecta el relé
                                 # ScheduleSync y entrega los routers; prepare() para el arranque
  shared/                        # como un CoreModule: lo transversal, sin dominio de negocio
    shared_module.py             # crea secret_cipher y email_sender
    domain/                      # DomainError y subtipos, forma de un correo (email_address)
    application/ports.py         # EmailSender, SecretCipher (secretos en reposo: PAT y conexiones)
    infrastructure/              # config, database (pool + migraciones), crypto, secret_cipher,
                                 # sanitize, brevo, postgres_client/
    presentation/                # create_app, traductor de errores, dependencies (auth), parse,
                                 # rate_limit, throttle
  modules/
    <dominio>/                   # audit, accounts, identity, projects, backups
      <dominio>_module.py        # class <Dominio>Module: imports en __init__, providers, exports, controller
      domain/                    # entidades y reglas puras
      application/ports.py       # Protocols que necesita el módulo
      application/use_cases/     # un archivo por caso de uso
      infrastructure/            # repositorios PostgreSQL y adaptadores propios del dominio
      presentation/controller.py # `router = APIRouter(...)` a nivel de módulo (= controller de Nest)
      presentation/presenters.py # entidad → dict de respuesta (= DTOs)
  db/                            # esquema y migraciones (sin cambios)
```

Lo transversal que solo usa un dominio vive en ese módulo: el hasher de contraseñas, los JWT, el reloj, el TOTP y las plantillas de correo están en `modules/identity/infrastructure/`. `shared/` guarda configuración, base de datos, transporte de correo, cifrado de secretos, cliente PostgreSQL y lo que usa más de un módulo.

Forma de un módulo (equivalente a `@Module({ imports, providers, controllers, exports })`):

```python
class AuditModule:
    def __init__(self, shared: SharedModule) -> None:               # imports
        # --- providers ---
        repository: AuditRepository = PostgresAuditRepository()    # privados

        # --- exports ---
        self.log_action = LogAction(repository)
        self.list_audit = ListAudit(repository)

        # --- controller ---
        self.router = controller.router                             # APIRouter del módulo
```

Los providers son variables locales salvo que otro módulo o la composición los necesiten; si quedan públicos, el docstring del módulo dice por qué (`accounts.repository` para el `AccountResolver` de projects, `identity.login_lockout` porque su estado vive en memoria y las pruebas lo leen).

Piezas que cruzan módulos:
- **Autenticación.** `shared/presentation/dependencies.get_current_user` solo lee la cabecera `Authorization`; el caso de uso `identity.resolve_session` valida el token (firma, lista negra, usuario activo, siempre contra la base) y devuelve `{"id", "username", "rol"}`. Su `Unauthorized` se traduce a 401 con `WWW-Authenticate: Bearer`.
- **Sesión.** `Login` y `RefreshSession` emiten también el access token (`LoginResult.access_token`); el controller solo presenta.
- **Cifrado.** Un único puerto `SecretCipher` (Fernet con `ENCRYPTION_KEY`) para PAT y conexiones. Los casos de uso cifran al guardar; el repositorio de proyectos recibe el mismo cipher y es el único que descifra la conexión.
- **Programación de backups.** Projects no conoce a backups: exporta un relé `schedule_sync` (`ScheduleSyncRelay`) que `app_module.py` conecta con `backups.scheduler`.
- **Worker.** `BackupsModule.requested_jobs_worker()` devuelve el bucle del worker; `main.py` lo lanza como tarea sin importar la infraestructura de backups.

Orden de composición en `app_module.py`: shared → audit → accounts → identity → projects → backups. `AppModule` sustituye al contenedor central (`bootstrap/container.py`): mantiene `get_app_module()` (perezoso y con candado) y `reset_app_module()` para las pruebas, y los routers obtienen los casos de uso a través de `shared/presentation/dependencies.py`.

Reglas (las vigila `tests/test_architecture.py`):
- Dentro de cada módulo: `domain` solo importa stdlib, `shared.domain` y su propio `domain`; `application` importa además su `application` y `domain`, nunca infraestructura, presentación, FastAPI ni psycopg; `infrastructure` no importa `presentation`.
- Entre módulos: un módulo usa de otro solo sus casos de uso, puertos y entidades (`modules.<otro>.application.*`, `modules.<otro>.domain.*`) y, en su archivo de módulo, el tipo `<Otro>Module` para el constructor. Nunca su `infrastructure` ni su `presentation`. Las capas internas siguen sus reglas: el `domain` de un módulo puede usar el `domain` de otro, pero no su `application`.
- `presentation` de un módulo usa sus casos de uso, no su propia `infrastructure`.
- `shared/` no importa ningún `modules.*`.
- Ningún archivo importa `app_module` salvo `main.py`, `shared/presentation/dependencies.py` y las pruebas.
- `main.py` y `app_module.py` solo importan de `modules.*` los archivos de módulo (`<m>_module.py`), además de `shared`.

## Diseño (paso intermedio, tareas 1–7)

### Estructura objetivo (`backend/`)

```
domain/                    # Python puro: sin FastAPI, psycopg, httpx ni os.environ
  shared/errors.py         # DomainError base y subtipos: NotFound, Conflict, Forbidden, Invalid, RateLimited
  identity/                # AppUser, reglas de contraseña/email/teléfono, TOTP puro
  accounts/                # Account (cuenta Supabase con PAT)
  projects/                # Project, validación de DSN y slug, opciones de backup, horario
  backups/                 # BackupJob, BackupRecord, estados
  audit/                   # AuditEntry
application/
  ports/                   # Protocols: repositorios, EmailSender, Clock, Cipher, PasswordHasher,
                           # TokenService, BackupRunner, Scheduler, OffsiteStorage, ProviderGateway
  identity/                # register, verify_email, resend_code, login, refresh, logout,
                           # forgot/verify/reset_password, totp_setup/confirm/disable, me
  accounts/                # CRUD de cuentas
  projects/                # CRUD, restore, test_connection, connection_status, import
  backups/                 # enqueue, get_job, list, download, run_requested, run_scheduled, retention
  audit/                   # list_audit, log_action
infrastructure/
  config.py                # Settings (hoy core/config.py)
  persistence/postgres/    # pool y migraciones (hoy core/db.py) + un repositorio por agregado
  security/                # crypto, hashing, jwt, sanitize, blacklist y lockout en memoria
  email/                   # Brevo + plantillas (hoy email_brevo y auth_emails)
  providers/               # postgres y supabase (hoy services/providers + supabase_api)
  backup/                  # runner pg_dump, offsite S3, cleanup, monitor, scheduler APScheduler
presentation/
  http/
    app.py                 # create_app, middlewares y handlers de error (hoy api/app.py)
    dependencies.py        # get_current_user, require_admin y proveedores de casos de uso
    errors.py              # DomainError → HTTPException con el mismo status y detail de hoy
    rate_limit.py, throttle.py, parse.py
    routes/                # auth, accounts, projects, import_projects, backups, audit
bootstrap/
  container.py             # crea una vez los adaptadores y los casos de uso
  main.py                  # lo que hoy hace main.py (arranque, scheduler, purga, uvicorn)
main.py                    # queda como entrada mínima: `python main.py` y el Dockerfile no cambian
```

Al terminar desaparecen `api/`, `core/`, `services/`, `backup/` y `notify/`. `db/` (esquema y migraciones SQL) se queda donde está.

### Reglas de dependencia

- `domain` no importa nada del proyecto fuera de `domain`.
- `application` importa `domain` y sus propios `ports`. Nunca importa `infrastructure` ni `presentation`.
- `infrastructure` implementa los puertos y puede importar `domain` y `application.ports`.
- `presentation` llama a los casos de uso que le entrega `bootstrap` mediante `Depends`. No toca repositorios ni SQL.
- Una prueba automática (`tests/test_architecture.py`) recorre los imports y falla si se rompe alguna de estas reglas.

### Piezas y cómo se escriben

- **Entidades:** `@dataclass(frozen=True)` con los campos de la tabla. Los repositorios las crean desde las filas; la capa HTTP las convierte en el mismo dict que se devuelve hoy, con funciones `to_response()` en `presentation/http/schemas/`.
- **Casos de uso:** una clase por acción con sus puertos en `__init__` y un método `execute(...)`. Son síncronos, como hoy: los handlers async los llaman igual que ahora llaman a los servicios (directo o con `asyncio.to_thread` donde hoy ya se hace).
- **Puertos:** `typing.Protocol`. Solo se crean para lo que tiene I/O (base, correo, reloj, red, sistema de archivos, subprocess) o cuya implementación se cambia en las pruebas.
- **Errores:** los casos de uso lanzan subtipos de `DomainError` con el mensaje en español de hoy. `presentation/http/errors.py` los traduce a HTTP con un handler global. Los handlers dejan de usar `try/except` uno por uno.
- **Estado en memoria** (blacklist de tokens, intentos fallidos de login, `connection_limits`, throttle): pasa a objetos con instancia única creados en `bootstrap/container.py`. Las pruebas los reinician igual que hoy.
- **Contenedor y pruebas** (decisión de implementación): el contenedor se crea al primer uso y lee `settings()` en ese momento. `reset_container()` lo descarta, y la fixture `db` lo llama a la vez que hoy pone `cfg._settings = None`, para que cada prueba use la configuración y la base que acaba de preparar.
- **Peticiones HTTP:** se mantiene el parseo manual actual. Pasar a modelos Pydantic cambiaría los 400 por 422 y el formato de `detail`, y la app depende de ese texto.

### Orden de migración (un contexto cada vez, con las pruebas en verde en cada paso)

1. Estructura de carpetas, `domain/shared/errors.py`, handler de errores y prueba de arquitectura (que de momento solo vigila las carpetas nuevas).
2. Infraestructura compartida: config, db, crypto, security, jwt y sanitize se mueven a `infrastructure/`, actualizando imports y pruebas.
3. Auditoría.
4. Identidad: usuarios, registro, verificación de email, recuperación de contraseña, refresh tokens, blacklist, TOTP y correos.
5. Cuentas Supabase.
6. Proyectos, proveedores, límites de conexión e importación.
7. Backups: jobs, historial, runner, scheduler, offsite, cleanup y monitor.
8. Arranque (`bootstrap/`), borrar los paquetes viejos, prueba de arquitectura sobre todo el backend, actualizar `docs/arquitectura/README.md` y `AGENTS.md` (la línea de `backend/services/`) y las notas del vault de Obsidian.

## Lo que queda para quien implemente

- Los nombres exactos de los casos de uso y los repositorios, si siguen la estructura de arriba.
- Dónde agrupar o separar archivos pequeños dentro de cada contexto.
- Cuándo una función sin I/O se queda como función de dominio y no como caso de uso.
