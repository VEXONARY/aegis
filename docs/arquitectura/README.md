# Arquitectura

El producto consta de una app Expo, una API FastAPI privada y PostgreSQL. La API valida sesiones, aplica aislamiento por propietario y coordina conexiones, copias y tareas programadas.

El backend sigue una **clean architecture modular por dominio, al estilo NestJS**: cada dominio es un módulo autocontenido con sus capas, y un archivo de módulo declara qué crea, qué expone y qué necesita de otros módulos.

## Estructura del backend

```
backend/
  main.py              run(): logging, prepare(), scheduler, worker de backups y uvicorn
  app_module.py        AppModule: compone los módulos; prepare() deja base y disco listos
  shared/              lo transversal, sin dominio de negocio (como un CoreModule)
    shared_module.py   cifrado de secretos (PAT y conexiones) y envío de correo
    domain/            errores de dominio (NotFound, Conflict…)
    application/       puertos transversales (EmailSender, SecretCipher)
    infrastructure/    config, base de datos, crypto, sanitize, Brevo, postgres_client/
    presentation/      create_app, traductor de errores, dependencies (auth), límites
  modules/<dominio>/
    <dominio>_module.py   imports (constructor), providers, exports y router
    domain/               entidades y reglas puras
    application/          ports.py (Protocols) y use_cases/ (una clase por caso de uso)
    infrastructure/       repositorios PostgreSQL y adaptadores propios
    presentation/         controller.py (APIRouter) y presenters.py (entidad → JSON)
  db/                  esquema y migraciones PostgreSQL
```

## Módulos

| Módulo | Responsabilidad | Usa de otros módulos |
|---|---|---|
| `shared` | Configuración, PostgreSQL, cifrado, correo, cliente PostgreSQL genérico (DSN, bloqueo de redes internas, variables de libpq), app FastAPI y autenticación. | — |
| `audit` | Registrar acciones, listarlas y purgarlas. | — |
| `accounts` | Cuentas Supabase (PAT cifrado) y grupos PostgreSQL directos. | audit |
| `identity` | Usuarios, login, sesiones, verificación de correo, recuperación de contraseña y 2FA. | audit |
| `projects` | Proyectos, conexiones, proveedores (PostgreSQL y Supabase) e importación. | audit, accounts |
| `backups` | Backups pedidos y programados, historial, descarga, copia S3 y purga de retención. | audit, identity, projects |

`app_module.py` los crea en ese orden (shared → audit → accounts → identity → projects → backups). Como projects no conoce a backups, exporta un relé `schedule_sync` que `app_module.py` conecta con el scheduler de backups. El scheduler y el worker de backups reciben sus casos de uso desde la composición; la infraestructura nunca importa `app_module`.

## Reglas de dependencia

Las vigila `backend/tests/test_architecture.py`:

- `domain` solo importa la biblioteca estándar, `shared.domain` y el `domain` de los módulos.
- `application` importa además `shared.application` y el `application` de los módulos; nunca infraestructura, presentación, FastAPI ni psycopg.
- `infrastructure` no importa `presentation`.
- De otro módulo solo se usan sus casos de uso, puertos y entidades (`domain`/`application`); su tipo `<Otro>Module` solo en el archivo de módulo. Nunca su `infrastructure` ni su `presentation`.
- `shared/` no importa ningún módulo.
- Solo `main.py`, `shared/presentation/dependencies.py` y las pruebas importan `app_module`.
- No se usan imports relativos y no vuelven los paquetes viejos (`services`, `backup`, `core`, `api`).

## Cómo añadir una funcionalidad

1. Entidad o regla nueva en `modules/<dominio>/domain/` (Python puro).
2. Si necesita I/O, un puerto (`Protocol`) en `application/ports.py`.
3. El caso de uso en `application/use_cases/<accion>.py`: dependencias en `__init__`, un `execute()`, errores de dominio con el mensaje para el usuario.
4. El adaptador (repositorio PostgreSQL, cliente externo) en `infrastructure/`.
5. El cableado en `<dominio>_module.py`: crea el adaptador y exporta el caso de uso.
6. La ruta en `presentation/controller.py` (`m: AppModule = Depends(app_module)` → `m.<dominio>.<caso>.execute(...)`) y su forma JSON en `presenters.py`.
7. La prueba unitaria del caso de uso con fakes en `tests/unit/` y, si toca datos, una de integración con la fixture `db`.

## Arranque

`python main.py` llama a `run()`: configura el logging y ejecuta `app_module.prepare()` (migraciones, cifrado de secretos TOTP heredados, purga de retención, barrido de backups sin cifrar, copia remota opcional y trabajos en curso marcados como interrumpidos). Después levanta FastAPI junto al scheduler (backups programados y purga semanal) y al worker de backups pedidos desde la app.

## Seguridad

La app no recibe credenciales de PostgreSQL del servidor. Las cadenas de conexión, PAT, secretos TOTP y copias se cifran antes de persistirse; los endpoints verifican el propietario en cada lectura y escritura. Las conexiones a bases de usuario de la prueba de conexión, la comprobación de estado y `pg_dump` pasan por `shared/infrastructure/postgres_client`, que resuelve el destino (`resolve_destination`), bloquea redes internas salvo las autorizadas en `CONNECTION_ALLOWED_NETWORKS` y entrega la contraseña por variables de entorno, no en la línea de comandos. Hueco conocido: la prueba opcional de la importación Supabase (`test_connection` en `modules/projects/infrastructure/providers/supabase_api.py`) ejecuta `psql` con la URI completa en `argv` y sin `resolve_destination`; queda pendiente como tarea aparte. Los schemas agrupan módulos y sus permisos; no sustituyen el control por `owner_user_id`.
