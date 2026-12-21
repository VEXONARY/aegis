# Backend con clean architecture — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorganizar `backend/` en `domain` / `application` / `infrastructure` / `presentation` / `bootstrap` sin cambiar el comportamiento de la API.

**Architecture:** Se migra un contexto cada vez (auditoría → identidad → cuentas → proyectos → backups). Cada contexto obtiene entidades, puertos, casos de uso, repositorios PostgreSQL y rutas delgadas. Mientras dura la migración, el módulo viejo de `services/` queda como fachada fina que delega en el contenedor. Las fachadas se borran en la última tarea.

**Tech Stack:** Python 3.14, FastAPI 0.168, psycopg 3 + psycopg-pool (síncrono), APScheduler 3, pytest 9.

**Spec:** `docs/superpowers/specs/2026-12-19-backend-clean-architecture-design.md`

## Global Constraints

- La API no cambia: rutas, métodos, códigos de estado, cuerpos JSON, claves extra (`totp_required`, `email_verification_required`, `email`, `ok`), cabecera `Retry-After` y textos `detail` idénticos.
- El esquema y las migraciones (`backend/db/`) no se tocan. El SQL se mueve **literal** a los repositorios: el adaptador traduce `?` → `%s` y `datetime('now')`, y debe seguir haciéndolo.
- `domain/` solo importa la biblioteca estándar y `domain.*`. `application/` solo importa `domain.*` y `application.*`.
- Peticiones HTTP: se mantiene el parseo manual (`_json_body`, `_text`, `as_bool`), sin modelos Pydantic de entrada.
- Casos de uso síncronos: clase con dependencias en `__init__` y un único `execute(...)`.
- Entidades: `@dataclass(frozen=True, slots=True)` con los nombres de columna en español tal como están (`nombre`, `activo`, `rol`…).
- Cada tarea termina con la suite completa en verde (línea base: **328 passed**, 0 skipped) y uno o más commits `refactor(backend): …` en español con `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Comando de pruebas (venv del scratchpad y contenedor `aegis-test-pg`): `sh C:/Users/walth/AppData/Local/Temp/claude/s/626567924271/scratchpad/t.sh`. Equivale a `cd backend && pytest -p no:cacheprovider -q` con `TEST_DATABASE_URL=postgresql://aegis_test:…@127.0.0.1:55432/aegis_test?sslmode=disable`.
- Prohibido debilitar el cifrado (Fernet en conexiones, PAT, TOTP y backups), la redacción de secretos (`redact_secrets`, `mask_dsn`), el filtro por `owner_user_id`, la blacklist de JWT, el bloqueo de login, los límites (`slowapi`, throttle, `connection_limits`) o la protección DNS/IP interna de `providers.postgres`.

## Review Focus

1. **Cuerpos de error con claves extra o cabeceras.** El login 2FA, el correo sin verificar y la recuperación bloqueada (429 con `Retry-After`) tienen que salir byte a byte iguales a hoy → Task 1, `test_error_contract.py`.
2. **Una ruta desaparece o cambia de método al mover routers** → Task 1 crea `tests/snapshots/openapi_paths.json`. La prueba compara el conjunto `(método, ruta, status codes)` en cada tarea.
3. **Estado en memoria que se filtra entre pruebas** (intentos de login, blacklist, `connection_limits`, throttle) al pasar a instancias del contenedor → Task 3 añade `reset_container()` a la fixture autouse. Task 4 añade una prueba en la que dos fallos de login en pruebas distintas no se suman.
4. **Aislamiento por propietario perdido al reescribir consultas** (usuario B lee el proyecto, la cuenta, el job o el backup de A) → hoy lo cubren `test_owner_isolation.py` y `test_backup_download.py`. Task 7 añade `test_backup_job_de_otro_propietario_da_404`.
5. **El arranque se rompe y ninguna prueba lo ve** (`main.py` no está cubierto) → Task 8 añade `test_bootstrap.py`, que ejecuta `bootstrap.startup.prepare()` contra la base de pruebas e importa `main`.

---

## Mapa de archivos (paso intermedio, tareas 1–7)

> El estado final es la **estructura modular estilo Nest** del spec («Estructura modular final»). Las tareas 8 y 9 la implementan; este mapa describe solo el paso intermedio.

```
backend/
  main.py                                  # 3 líneas: from bootstrap.main import run; run()
  bootstrap/container.py                   # Container, get_container(), reset_container()
  bootstrap/startup.py                     # prepare(): init_db, cifrado TOTP legado, purga, sweep, offsite
  bootstrap/main.py                        # logging, scheduler, worker de jobs, uvicorn
  domain/shared/errors.py
  domain/{audit,identity,accounts,projects,backups}/entities.py
  domain/identity/rules.py                 # looks_like_email, normalize_email/phone, validate_registration
  domain/projects/rules.py                 # slugify, validate_provider, validate_backup_options, validate_schedule
  application/ports/{audit,identity,accounts,projects,backups,email,clock}.py
  application/{audit,identity,accounts,projects,backups}/*.py   # un archivo por caso de uso
  infrastructure/config.py
  infrastructure/persistence/postgres/database.py               # antes core/db.py
  infrastructure/persistence/postgres/{audit,users,email_codes,password_resets,refresh_sessions,
                                       token_revocations,accounts,projects,backup_jobs,backup_history}_repository.py
  infrastructure/security/{crypto,passwords,jwt,sanitize,login_lockout,access_blacklist}.py
  infrastructure/email/{brevo.py,templates.py}
  infrastructure/providers/{base,postgres,supabase,supabase_api,pg_errors,registry,connection_limits}.py
  infrastructure/backup/{runner,offsite,cleanup,monitor,scheduler}.py
  presentation/http/{app,dependencies,errors,parse,rate_limit,throttle}.py
  presentation/http/presenters.py          # entidad → dict de respuesta actual
  presentation/http/routes/{auth,accounts,projects,import_projects,backups,audit}.py
  tests/... (mismos archivos, imports actualizados) + test_architecture.py, test_openapi_contract.py,
            test_error_contract.py, test_bootstrap.py, tests/unit/test_*_use_cases.py
```

---

### Task 1: Red de seguridad, errores de dominio y traductor HTTP

**Files:**
- Create: `backend/domain/__init__.py`, `backend/domain/shared/__init__.py`, `backend/domain/shared/errors.py`
- Create: `backend/tests/test_openapi_contract.py`, `backend/tests/snapshots/openapi_paths.json`, `backend/tests/test_error_contract.py`, `backend/tests/test_architecture.py`
- Create: `backend/presentation/__init__.py`, `backend/presentation/http/__init__.py`, `backend/presentation/http/errors.py`
- Modify: `backend/api/app.py` (registrar el handler)

**Interfaces:**
- Produces, en `domain/shared/errors.py`:
  `class DomainError(Exception): __init__(self, message: str, *, extra: dict | None = None, retry_after: int | None = None)`, con atributos `message`, `extra`, `retry_after`.
  Subclases sin cuerpo: `InvalidInput`, `Unauthorized`, `Forbidden`, `NotFound`, `Conflict`, `RateLimited`, `Unavailable`.
- Produces, en `presentation/http/errors.py`: `STATUS_BY_ERROR: dict[type[DomainError], int]` = {InvalidInput: 400, Unauthorized: 401, Forbidden: 403, NotFound: 404, Conflict: 409, RateLimited: 429, Unavailable: 503}; `def register_error_handlers(app: FastAPI) -> None`. Responde `JSONResponse({"detail": e.message, **e.extra}, status)` y añade `Retry-After: str(e.retry_after)` si existe.

- [ ] **Step 1:** Escribe `test_openapi_contract.py::test_rutas_iguales_a_snapshot`. Construye la app, recorre `app.routes` y obtiene la lista ordenada de `[método, path]` (sin HEAD), y compara con el JSON. Si la variable de entorno `UPDATE_SNAPSHOT=1` está puesta, escribe el JSON en vez de comparar. Genera el snapshot con la app actual y verifica que la prueba pasa.
- [ ] **Step 2:** Escribe `test_error_contract.py`. Usa `TestClient` y la fixture `db` y fija cuerpo, código y cabeceras **actuales** de:
  - (a) login con 2FA activo y código malo → 401 `{"detail": "El código de verificación (2FA) es incorrecto.", "totp_required": true}`;
  - (b) login de un usuario sin verificar → 403 con `email_verification_required: true` y `email`;
  - (c) cuarta petición de forgot-password → 429 con `Retry-After`;
  - (d) `GET /api/projects/999999` como admin → 404 `{"detail": "Proyecto no encontrado."}`.

  Reutiliza los helpers de `test_email_auth.py`, `test_totp.py` y `test_password_reset.py`. Ejecútalo: debe PASAR contra el código actual.
- [ ] **Step 3:** Escribe `tests/unit/test_domain_errors.py`:
  - `test_handler_traduce_cada_error`: una app mínima con una ruta por subclase. Comprueba los status de `STATUS_BY_ERROR`, que `extra` se mezcla en el cuerpo y que `retry_after` genera la cabecera.

  Ejecútalo: FALLA (el módulo no existe).
- [ ] **Step 4:** Implementa `errors.py` en las dos capas según las Interfaces y llama a `register_error_handlers(app)` en `create_app()`.
- [ ] **Step 5:** Escribe `test_architecture.py::test_dependencias_entre_capas`. Usa `ast` para leer los imports de cada `.py` bajo `domain/`, `application/`, `infrastructure/` y `presentation/`, y falla si:
  - `domain` importa algo fuera de stdlib o `domain`;
  - `application` importa `infrastructure`, `presentation`, `bootstrap`, `fastapi` o `psycopg`;
  - `infrastructure` importa `presentation`;
  - un archivo de `presentation` distinto de `dependencies.py` importa `bootstrap`.

  Los paquetes viejos no se vigilan hasta la Task 8.
- [ ] **Step 6:** Ejecuta la suite: 328 + las nuevas, todas en verde.
- [ ] **Step 7:** Commit: `refactor(backend): errores de dominio, traductor HTTP y pruebas de contrato`.

### Task 2: Mover lo transversal sin cambiar lógica

Mover sin tocar el contenido, salvo imports. Un commit por bloque.

**Files (git mv):**
- `core/config.py` → `infrastructure/config.py`
- `core/db.py` → `infrastructure/persistence/postgres/database.py`
- `core/crypto.py` → `infrastructure/security/crypto.py`
- `core/security.py` → `infrastructure/security/passwords.py`
- `core/jwt.py` → `infrastructure/security/jwt.py`
- `core/sanitize.py` → `infrastructure/security/sanitize.py`
- `api/app.py`, `api/deps.py`, `api/parse.py`, `api/rate_limit.py`, `api/throttle.py`, `api/routes/*` → `presentation/http/` (`deps.py` pasa a llamarse `dependencies.py`)
- Modify: todos los imports del backend y de `tests/`, incluido `tests/conftest.py` (`import core.config as cfg` → `import infrastructure.config as cfg`, y el `db` de la fixture).
- Borrar `core/`, `api/` y `notify/` (vacío) cuando queden vacíos.

**Interfaces:**
- Produces: `infrastructure.config.settings()`, `infrastructure.persistence.postgres.database` (misma API: `connect`, `fetch_one`, `fetch_all`, `execute`, `execute_many`, `init_db`, `close_pool`), `presentation.http.app.create_app()` y `presentation.http.dependencies.get_current_user / require_admin`.

- [ ] **Step 1:** Mueve `core/` con `git mv` y actualiza los imports. Busca con `grep -rn "from core\|import core" backend` hasta que no quede nada.
- [ ] **Step 2:** Ejecuta la suite y confirma que está en verde. Commit: `refactor(backend): mover core a infrastructure`.
- [ ] **Step 3:** Mueve `api/` y actualiza los imports, incluido `monkeypatch.setattr(api.shutil…)` y `limiter` en las pruebas. Busca con `grep -rn "from api\|import api" backend` hasta que no quede nada. `Dockerfile` y `main.py` siguen funcionando: `main.py` importa `presentation.http.app`.
- [ ] **Step 4:** Suite en verde (incluido el snapshot OpenAPI). Commit: `refactor(backend): mover api a presentation/http`.

### Task 3: Contenedor y contexto de auditoría

**Files:**
- Create: `bootstrap/__init__.py`, `bootstrap/container.py`
- Create: `domain/audit/entities.py`, `application/ports/audit.py`, `application/audit/log_action.py`, `application/audit/list_audit.py`, `infrastructure/persistence/postgres/audit_repository.py`, `presentation/http/presenters.py`
- Modify: `presentation/http/routes/audit.py`, `presentation/http/dependencies.py`, `tests/conftest.py`
- Modify: `services/audit.py` → fachada (cada función delega en `get_container()`); se borra en la Task 8.
- Test: `tests/unit/test_audit_use_cases.py`

**Interfaces:**
- Produces:
  - `AuditEntry(id: int, fecha: str, accion: str, resultado: str, app_user_id: int | None, project_id: int | None, detalle: str | None, username: str | None, project_slug: str | None)`. Los campos se ajustan a las columnas reales que devuelve hoy `list_audit`; el presenter debe producir exactamente el dict actual.
  - `AuditRepository(Protocol)` con:
    - `add(accion, resultado, app_user_id, project_id, detalle) -> None`
    - `list(limit, offset, owner_user_id) -> list[AuditEntry]`
    - `count(owner_user_id: int | None) -> int`
    - `purge_older_than(days: int) -> int`
  - `LogAction(repo).execute(accion: str, resultado: str, *, app_user_id=None, project_id=None, detalle=None) -> None`. Aplica `redact_secrets` a `detalle` igual que hoy: la redacción pasa a `domain/shared/redaction.py` si es pura; si no, entra por un puerto `Redactor`.
  - `ListAudit(repo).execute(user: dict, limit: int, offset: int) -> tuple[list[AuditEntry], int]`.
  - `class Container` con `@cached_property` por adaptador y por caso de uso (`container.log_action`, `container.list_audit`, …); `get_container() -> Container` (instancia única creada al primer uso); `reset_container() -> None`.
  - `presentation.http.dependencies.container() -> Container`, para usar como `Depends(container)`.
  - `presenters.audit_entry(e: AuditEntry) -> dict`.

- [ ] **Step 1:** Prueba unitaria con un `FakeAuditRepository` en memoria:
  - `test_log_action_redacta_secretos`: un `detalle` con `postgresql://u:secreto@h/db` no guarda `secreto`.
  - `test_list_audit_filtra_por_propietario_si_no_es_admin`: reproduce la regla que hoy aplica la ruta.

  Ejecútala: FALLA.
- [ ] **Step 2:** Implementa la entidad, el puerto, los dos casos de uso, el repositorio (SQL literal de `services/audit.py`), el contenedor y el presenter.
- [ ] **Step 3:** La ruta `/api/audit` pasa a usar `c.list_audit.execute(...)` y `presenters.audit_entry`. `services/audit.py` queda como fachada. En `conftest._reset_rate_limit`, añade `reset_container()` y, en la fixture `db`, llama a `reset_container()` junto a `cfg._settings = None`.
- [ ] **Step 4:** Suite en verde. Commit: `refactor(backend): contexto de auditoría con casos de uso y repositorio`.

### Task 4: Identidad — usuarios, login, sesiones y 2FA

**Files:**
- Create: `domain/identity/entities.py` (`AppUser`, `Session`), `domain/identity/rules.py`
- Create: `application/ports/identity.py`, `application/ports/clock.py`
- Create, en `application/identity/`: `login.py`, `refresh_session.py`, `logout.py`, `get_me.py`, `totp_setup.py`, `totp_confirm.py`, `totp_disable.py`, `encrypt_legacy_totp.py`
- Create: `infrastructure/persistence/postgres/{users,refresh_sessions,token_revocations}_repository.py`, `infrastructure/security/login_lockout.py`, `infrastructure/security/access_blacklist.py`, `infrastructure/security/totp.py`
- Modify: `presentation/http/routes/auth.py` (login, me, refresh, logout, totp/*) y `presentation/http/dependencies.py` (`get_current_user` usa `c.users` y `c.access_blacklist`)
- Modify: `services/app_users.py`, `services/refresh_tokens.py` y `services/access_blacklist.py` → fachadas
- Test: `tests/unit/test_identity_use_cases.py`; pruebas existentes con imports actualizados

**Interfaces:**
- Produces:
  - `AppUser(id, username, rol, activo, email, phone, email_verified, totp_enabled, password_hash, totp_secret)`. `password_hash` y `totp_secret` nunca salen en presenters.
  - Puertos:
    - `UserRepository`: `get_by_id`, `get_by_username`, `find_by_identifier`, `add`, `update`, `delete`, `count`, `username_taken`, `set_totp`.
    - `PasswordHasher`: `hash`, `verify`, `needs_rehash`.
    - `TokenService`: `create_access(user) -> str`, `decode(token) -> dict`.
    - `RefreshSessionStore`: `create`, `validate_and_rotate`, `revoke`, `revoke_user`, `purge_expired`.
    - `AccessBlacklist`: `revoke(jti, exp)`, `is_revoked(jti)`.
    - `LoginLockout`: `seconds_left(key, ip)`, `record_failure(key, ip) -> tuple[int, bool]`, `reset(key, ip)`, `clear(key)`.
    - `TotpService`: `new_secret`, `provisioning_uri`, `verify`.
    - `Cipher`: `seal`, `open`.
    - `Clock`: `now() -> float`.
  - `Login.execute(identifier: str, password: str, code: str, ip: str | None) -> LoginResult(user: AppUser, refresh_token: str)`. Lanza, con los mensajes literales de hoy:
    - `InvalidInput` (campos vacíos o identificador que no es un correo);
    - `Unauthorized(BAD_CREDENTIALS)` (cuenta bloqueada o contraseña mala);
    - `Forbidden(..., extra={"email_verification_required": True, "email": ...})`;
    - `Unauthorized(..., extra={"totp_required": True})`.

    Registra las mismas entradas de auditoría y los mismos logs `security`.
  - `RefreshSession.execute(refresh_token) -> LoginResult`, `Logout.execute(access_token, refresh_token, user_id) -> None`, `GetMe.execute(user_id) -> AppUser`.
  - `TotpSetup.execute(user_id, code) -> dict`, `TotpConfirm.execute(user_id, code)`, `TotpDisable.execute(user_id, code)`. Lanzan `InvalidInput` donde hoy se responde 400 con `AppUserError`.
  - `presenters.session_payload(user, access_token, refresh_token) -> dict`: idéntico a `_session_payload` actual.

- [ ] **Step 1:** Pruebas unitarias con fakes:
  - `test_login_bloqueado_responde_credenciales_incorrectas`
  - `test_login_2fa_malo_suma_fallo_y_pide_totp`
  - `test_login_correo_sin_verificar_da_forbidden_con_email`
  - `test_login_ok_resetea_fallos_y_crea_sesion`

  Ejecútalas: FALLAN.
- [ ] **Step 2:** Implementa entidades, puertos, adaptadores (SQL y lógica de bloqueo copiados de `app_users.py`, `refresh_tokens.py` y `access_blacklist.py`) y casos de uso. Conéctalos en el contenedor.
- [ ] **Step 3:** Adelgaza las rutas: parsear → `c.<caso>.execute` → presenter. Los `try/except` y los `JSONResponse` de error desaparecen; los traduce el handler de la Task 1.
- [ ] **Step 4:** Prueba `tests/test_login_lockout.py::test_fallos_no_se_filtran_entre_pruebas` (Review Focus 3). Dos pruebas seguidas con un fallo cada una: la segunda ve `attempts == 1`.
- [ ] **Step 5:** Suite en verde, incluido `test_error_contract.py`. Commits: `refactor(backend): casos de uso de login y sesiones` y `refactor(backend): casos de uso de 2FA`.

### Task 5: Identidad — registro, verificación de correo y recuperación de contraseña

**Files:**
- Create, en `application/identity/`: `register.py`, `verify_email.py`, `resend_code.py`, `request_password_reset.py`, `check_reset_code.py`, `reset_password.py`, `purge_identity.py`
- Create: `application/ports/email.py`, `infrastructure/email/brevo.py` (antes `services/email_brevo.py`), `infrastructure/email/templates.py` (antes `services/auth_emails.py`), `infrastructure/persistence/postgres/{email_codes,password_resets}_repository.py`
- Modify: rutas register, verify-email, resend-code, forgot-password, verify-reset-code y reset-password
- Modify: `tests/conftest.py::sent_emails` → parchea `infrastructure.email.brevo.deliver`. El resto de pruebas que parchean `email_brevo` también se actualizan.
- Delete: `services/registration.py`, `email_verification.py`, `password_reset.py`, `email_brevo.py` y `auth_emails.py`. Si `bootstrap`/`main.py` todavía los usa, déjalos como fachadas.

**Interfaces:**
- Consumes: `UserRepository`, `PasswordHasher`, `RefreshSessionStore`, `LoginLockout`, `LogAction` y `Clock` (Task 3/4).
- Produces:
  - `EmailSender(Protocol).send(to_email, to_name, subject, html, text) -> None`, que lanza `Unavailable(EMAIL_UNAVAILABLE)` si falla.
  - `EmailTemplates(Protocol)` con `verification_code`, `account_exists`, `password_reset_code` y `password_changed`, que devuelven `(subject, html, text)`.
  - `Register.execute(username, email, password, phone) -> Callable[[], None] | None`: devuelve la tarea de envío para `BackgroundTasks`.
  - `RequestPasswordReset.execute(email) -> tuple[str, Callable | None]`: lanza `RateLimited(msg, retry_after=...)` tras 3 peticiones (bloqueo de 15 minutos, migración 0006).
  - Los demás casos de uso devuelven lo mismo que su función actual. Lanzan `InvalidInput` en lugar de `RegistrationError` y `PasswordResetError`, y `Conflict` en lugar de `UsernameTaken`.
  - `domain/identity/rules.py`: `normalize_email`, `normalize_phone`, `looks_like_email` y `validate_registration(username, email, password, phone) -> None` (lanza `InvalidInput`), con la lógica pura que hoy está en `registration.py`.

- [ ] **Step 1:** Pruebas unitarias con fakes:
  - `test_registro_usuario_ocupado_da_conflict`
  - `test_cuarta_peticion_de_reset_da_rate_limited_con_retry_after`
  - `test_reset_con_codigo_valido_revoca_sesiones`

  Ejecútalas: FALLAN.
- [ ] **Step 2:** Implementa puertos, adaptadores y casos de uso, y conéctalos en el contenedor.
- [ ] **Step 3:** Adelgaza las rutas. La respuesta siempre igual de forgot-password y la tarea en segundo plano se conservan.
- [ ] **Step 4:** Suite en verde. Commits: `refactor(backend): registro y verificación de correo con casos de uso` y `refactor(backend): recuperación de contraseña con casos de uso`.

### Task 6: Cuentas Supabase

**Files:**
- Create: `domain/accounts/entities.py` (`Account(id, nombre, provider, owner_user_id, has_pat, created_at)`), `application/ports/accounts.py`, `application/accounts/{create,get,list,update,delete}_account.py`, `infrastructure/persistence/postgres/accounts_repository.py`
- Modify: `presentation/http/routes/accounts.py`; `services/accounts.py` → fachada (la usan importación y proyectos hasta la Task 7)

**Interfaces:**
- Produces:
  - `AccountRepository`: `add`, `get(account_id, owner_user_id)`, `list(owner_user_id)`, `update`, `delete`, `get_sealed_pat(account_id)` y `ensure_default_group(owner_user_id)`.
  - Casos de uso con las firmas de `services/accounts.py`, que lanzan `InvalidInput` (antes `AccountError` → 400) y `NotFound("Cuenta no encontrada.")`. Registran la auditoría que hoy hace la ruta.
  - El PAT se cifra con `Cipher` y nunca sale en presenters.

- [ ] **Step 1:** Prueba unitaria `test_crear_cuenta_cifra_pat_y_audita`. Ejecútala: FALLA.
- [ ] **Step 2:** Implementa y adelgaza las rutas.
- [ ] **Step 3:** Suite en verde. Commit: `refactor(backend): contexto de cuentas con casos de uso`.

### Task 7: Proyectos, proveedores e importación

**Files:**
- Create: `domain/projects/entities.py` (`Project`, `BackupOptions`), `domain/projects/rules.py`
- Create: `application/ports/projects.py`; en `application/projects/`: `create_project.py`, `get_project.py`, `list_projects.py`, `update_project.py`, `delete_project.py`, `restore_project.py`, `test_connection.py`, `connection_status.py`, `fetch_importable.py`, `import_projects.py`
- Create: `infrastructure/persistence/postgres/projects_repository.py`
- git mv: `services/providers/*` → `infrastructure/providers/` (`__init__.py` pasa a `registry.py`), `services/supabase_api.py`, `services/pg_errors.py` y `services/connection_limits.py` → `infrastructure/providers/`
- Modify: rutas de proyectos e importación, `conftest._dns_de_prueba` (parchea `infrastructure.providers.postgres._getaddrinfo`) y todas las pruebas que parchean `postgres.*`/`providers.*`
- Modify: `services/projects.py` → fachada (la usan `backup/*` hasta la Task 8)

**Interfaces:**
- Produces:
  - `Project(id, slug, nombre, provider, account_id, project_ref, schedule, backup_options, activo, owner_user_id, created_at, connection_masked)`. La conexión cifrada solo se obtiene con `ProjectRepository.get_connection(project_id, owner_user_id) -> str`.
  - `ProjectRepository`: `add`, `get`, `get_by_slug`, `list(only_active, provider, owner_user_id)`, `update`, `soft_delete`, `restore` y `get_connection`.
  - `ProviderGateway(Protocol)`: `validate_dsn`, `test_connection(dsn, timeout) -> ConnectionTest`, `cloud_status(project, pat)`, `list_supabase_projects(pat)`, `get_supabase_connection(pat, ref, password)`.
  - `ConnectionRateLimiter(Protocol).allow(user_id) -> bool`.
  - `ScheduleSync(Protocol).resync() -> None`: implementado por `infrastructure/backup/scheduler.py`; se llama tras crear, editar o borrar.
  - Casos de uso con las firmas de `services/projects.py`. `ListProjects.execute(user, estado, provider)` incluye la regla de rol que hoy está en la ruta (403 «Solo los administradores pueden ver proyectos desactivados.»). `TestConnection.execute(user, payload)` lanza `RateLimited` cuando `allow` es falso.
  - `domain/projects/rules.py`: `slugify`, `MAX_SLUG_LENGTH = 63`, `PROVIDERS = ("supabase", "postgres")`, `validate_provider`, `validate_backup_options` (solo `no_owner`/`no_privileges`), `validate_schedule` (CronTrigger) y `require_real_connection` (marcador `[YOUR-PASSWORD]`, esquema, host y lista blanca libpq exacta del módulo actual).

    La validación del horario usa APScheduler. Como `domain` no puede importar APScheduler, `validate_schedule` entra por un puerto `ScheduleValidator` implementado en infraestructura.

- [ ] **Step 1:** Pruebas unitarias:
  - `test_slug_y_parametros_libpq_prohibidos`: reglas puras con los mismos casos que `test_slug_schedule.py` y `test_connection_safety.py`.
  - `test_listar_eliminados_sin_admin_da_forbidden`
  - `test_probar_conexion_supera_limite_da_rate_limited`

  Ejecútalas: FALLAN.
- [ ] **Step 2:** Mueve los proveedores con `git mv` y actualiza los imports y los parches de las pruebas. Ejecuta la suite y confirma que está en verde. Commit: `refactor(backend): mover proveedores a infrastructure`.
- [ ] **Step 3:** Implementa dominio, puertos, repositorio y casos de uso; adelgaza las rutas de proyectos e importación.
- [ ] **Step 4:** Suite en verde. Commits: `refactor(backend): casos de uso de proyectos` y `refactor(backend): importación de proyectos con casos de uso`.

### Task 8: Reorganizar en módulos por dominio (estilo NestJS)

Movimiento estructural sin cambiar el comportamiento: lleva auditoría, cuentas, identidad y proyectos a `modules/<dominio>/` y lo transversal a `shared/`, y reparte el contenedor central entre archivos de módulo. Backups sigue en `backup/` y `services/` hasta la Task 9.

**Files:**
- git mv: `domain/shared/errors.py` → `shared/domain/errors.py`; `infrastructure/{config.py,persistence/postgres/database.py,security/*,email/*}` → `shared/infrastructure/` (lo que no es de un dominio concreto); `presentation/http/{app,errors,dependencies,parse,rate_limit,throttle}.py` → `shared/presentation/`
- git mv por dominio (`audit`, `accounts`, `identity`, `projects`):
  - `domain/<d>/*` → `modules/<d>/domain/`
  - `application/ports/<d>.py` → `modules/<d>/application/ports.py`
  - `application/<d>/*.py` → `modules/<d>/application/use_cases/`
  - repositorios y adaptadores propios → `modules/<d>/infrastructure/`: repositorios de `infrastructure/persistence/postgres/`, más `infrastructure/providers/*` → `modules/projects/infrastructure/providers/`, y `login_lockout`, `access_blacklist`, `totp`, `code_hasher` → `modules/identity/infrastructure/`
  - `presentation/http/routes/<d>.py` → `modules/<d>/presentation/controller.py` (las rutas de importación van a `modules/projects/presentation/import_controller.py`)
  - la parte de `presentation/http/presenters.py` de cada dominio → `modules/<d>/presentation/presenters.py`
- Create: `shared/shared_module.py`, `modules/<d>/<d>_module.py` (4) y `app_module.py`
- Delete: `bootstrap/container.py` (sustituido por `app_module.py`) y los directorios globales `domain/`, `application/`, `infrastructure/` y `presentation/` cuando queden vacíos. Los puertos genéricos (`Clock`, `Cipher`, `EmailSender`…) pasan a `shared/application/ports.py`.
- Modify: `services/*` (fachadas) para que deleguen en `get_app_module().<d>.<caso>`; `main.py`; `tests/conftest.py` (`reset_app_module()`; parches de `_getaddrinfo` y `brevo.deliver` en sus rutas nuevas); todos los imports de las pruebas
- Rewrite: `tests/test_architecture.py` con las reglas del spec («Reglas»). Además recoge los menores de la Task 1: exige que cada capa vigilada contenga algún `.py` y que `application` solo importe stdlib, `shared.domain`, `shared.application` y su propio módulo o las exportaciones permitidas de otros.

**Interfaces:**
- Produces:
  - `shared.shared_module.SharedModule`, con atributos para los adaptadores transversales que hoy crea el contenedor.
  - `modules.<d>.<d>_module.<D>Module(shared, ...imports)`. Expone como atributos los mismos casos de uso que hoy expone `Container` (mismos nombres) y `router: APIRouter`.
  - `app_module.AppModule`, con atributos `shared`, `audit`, `accounts`, `identity` y `projects` y el método `routers() -> list[APIRouter]`.
  - `app_module.get_app_module() -> AppModule` (perezoso, con `threading.Lock` doble comprobación) y `reset_app_module() -> None`.
  - `shared.presentation.dependencies.app_module() -> AppModule`, para `Depends`, más `get_current_user` y `require_admin` con el mismo comportamiento.
  - `shared.presentation.app.create_app()` monta los routers de `get_app_module().routers()` sin cambiar el orden actual de `include_router`.

- [ ] **Step 1:** Reescribe `test_architecture.py` con las reglas modulares. Ejecútalo: FALLA (la estructura aún no existe o viola las reglas).
- [ ] **Step 2:** Mueve `shared/` con `git mv` y actualiza los imports. Suite en verde. Commit: `refactor(backend): mover lo transversal a shared`.
- [ ] **Step 3:** Por dominio, en este orden: audit, accounts, identity y projects. Mueve sus archivos con `git mv`, crea `<d>_module.py` con los providers y exports que hoy cablea `Container` y haz que el controller use `Depends(app_module)`. Tras cada dominio, la suite en verde y un commit `refactor(backend): módulo <d>`. Mientras no estén todos, `Container` puede delegar en los módulos ya creados.
- [ ] **Step 4:** Crea `app_module.py` y borra `bootstrap/container.py` y los directorios globales vacíos. Suite en verde, incluidas `test_architecture`, `test_openapi_contract` y `test_error_contract`. Commit: `refactor(backend): AppModule compone los módulos`.

### Task 9: Módulo de backups, arranque y limpieza final

> Estructura modular: donde abajo dice `domain/backups/`, `application/backups/`, `infrastructure/backup/` o `infrastructure/persistence/postgres/backup_*`, léase `modules/backups/{domain,application/use_cases,infrastructure}/`, con `modules/backups/backups_module.py` y `modules/backups/presentation/controller.py`. `bootstrap/startup.py` y `bootstrap/main.py` pasan a `app_module.py` (función `prepare()`) y `main.py` (función `run()`). `ScheduleSync` (`infrastructure/backup/schedule_sync.py` de la Task 7) se reapunta al scheduler movido. Las reglas de arquitectura son las del spec. Los menores diferidos al final de la Task 8 de antes también aplican aquí (ver el ledger).


**Files:**
- Create: `domain/backups/entities.py` (`BackupJob`, `BackupRecord`), `application/ports/backups.py`
- Create, en `application/backups/`: `enqueue_backup.py`, `get_job.py`, `list_backups.py`, `download_backup.py`, `run_requested_jobs.py`, `run_scheduled_backup.py`, `purge_retention.py`, `project_history.py`
- Create: `infrastructure/persistence/postgres/{backup_jobs,backup_history}_repository.py`
- git mv: `backup/runner.py`, `offsite.py`, `cleanup.py`, `monitor.py` y `scheduler_jobs.py` (este último como `scheduler.py`) → `infrastructure/backup/`
- Create: `bootstrap/startup.py`, `bootstrap/main.py`; `main.py` queda en 3 líneas
- Modify: rutas de backups y `POST /api/projects/{id}/backup-jobs`; pruebas que parchean `runner.*` y `api.shutil`
- Delete: `services/` y `backup/` completos (incluidas las fachadas)
- Modify: `tests/test_architecture.py` (vigila todo el backend y prohíbe que reaparezcan `services`, `core`, `api` y `backup`), `AGENTS.md` (la línea de `backend/services/` pasa a «casos de uso en `backend/application/`, adaptadores en `backend/infrastructure/`»), `docs/arquitectura/README.md` (nueva tabla de módulos y reglas de dependencia), `.dockerignore` si hace falta, y las notas `Aegis/` del vault de Obsidian (bitácora y decisión)
- Test: `tests/test_bootstrap.py`, `tests/unit/test_backup_use_cases.py`

**Interfaces:**
- Produces:
  - `BackupJobRepository`: `create(project_id, requested_by, key)`, que lanza `Conflict` donde hoy `ValueError` → 409; `get(job_id, owner_user_id)`; `claim_next()`; `finish(...)`; `interrupt_running() -> int`.
  - `BackupHistoryRepository`: `record`, `recent`, `last_ok` y `purge_older_than`.
  - `BackupRunner(Protocol).run(project: Project, connection: str) -> BackupResult`.
  - `OffsiteStorage(Protocol).sync_new_backups(report_errors: bool) -> dict`.
  - `EnqueueBackup.execute(user, project_id, idempotency_key)`: lanza `InvalidInput("Envía una cabecera Idempotency-Key válida.")` y `NotFound("Proyecto no encontrado.")`.
  - `PurgeRetention.execute() -> dict` con las claves `audit`, `history`, `sessions` y `password_resets`.
  - `bootstrap.startup.prepare() -> None`.
  - `bootstrap.main.run() -> None`.

- [ ] **Step 1:** Pruebas:
  - `test_backup_use_cases.py::test_encolar_sin_idempotency_key_da_invalid` y `::test_encolar_proyecto_inactivo_da_not_found`.
  - `test_backup_download.py::test_backup_job_de_otro_propietario_da_404` (Review Focus 4).
  - `test_bootstrap.py::test_prepare_contra_base_de_pruebas` (usa `db`, llama a `prepare()` con offsite desactivado) y `::test_main_importa`.

  Ejecútalas: las nuevas FALLAN.
- [ ] **Step 2:** Mueve `backup/` con `git mv` y actualiza imports y parches. Suite en verde. Commit: `refactor(backend): mover motor de backups a infrastructure`.
- [ ] **Step 3:** Implementa los casos de uso y los repositorios de backups y adelgaza las rutas. El worker `run_forever` y el scheduler llaman a los casos de uso del contenedor. Suite en verde. Commit: `refactor(backend): casos de uso de backups`.
- [ ] **Step 4:** Extrae `bootstrap/startup.py` y `bootstrap/main.py` de `main.py`. `prepare()` sustituye el `UPDATE ... interrupted` en crudo por `c.backup_jobs.interrupt_running()`. Suite en verde. Commit: `refactor(backend): arranque en bootstrap`.
- [ ] **Step 5:** Borra `services/` y `backup/`. Amplía `test_architecture.py`. Busca con `grep -rn "from services\|from backup\|from core\|from api" backend` hasta que no quede nada. Suite en verde. Commit: `refactor(backend): quitar paquetes legados`.
- [ ] **Step 6:** Construye la imagen (`docker compose build backend`) y comprueba que el contenedor arranca y que `GET /api/health` responde `{"status":"ok"}`. Reconstruir requiere permiso del usuario, porque sustituye la imagen `aegis:latest` que tiene corriendo; si no lo da, se omite y se dice.
- [ ] **Step 7:** Actualiza `AGENTS.md` y `docs/arquitectura/README.md`. Commit: `docs(backend): arquitectura limpia`. Actualiza el vault.
