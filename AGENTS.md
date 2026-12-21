# Guía del repositorio

## Estructura

- `backend/` contiene la API FastAPI organizada en módulos por dominio (`modules/`), lo transversal (`shared/`), la composición (`app_module.py`), el arranque (`main.py`) y las migraciones (`db/`).
- `backend/tests/` contiene pruebas pytest; las pruebas con datos requieren `TEST_DATABASE_URL` y crean esquemas temporales.
- `mobile/` contiene la app Expo/React Native para iOS, Android y navegador. Llama a la API mediante `EXPO_PUBLIC_API_URL`.
- `docs/` contiene arquitectura, API, persistencia, seguridad, despliegue y guías de uso.
- `data/` es para backups y datos de ejecución, no para código fuente.

## Comandos

- Desarrollo de app: `cd mobile && npm install && npx expo start`.
- Verificación móvil: `cd mobile && npm run typecheck`.
- Backend: crea `backend/.env` desde `.env.example`, configura PostgreSQL y ejecuta `python main.py`.
- Pruebas backend: `cd backend && pytest -p no:cacheprovider` con una base dedicada en `TEST_DATABASE_URL`.
- Despliegue: `docker compose up -d --build`.

## Convenciones

- Python: 4 espacios y `snake_case`; componentes React Native en `PascalCase`, funciones en `camelCase`.
- Backend con clean architecture modular por dominio (estilo NestJS): mantén los handlers HTTP delgados; los casos de uso van en `backend/modules/<dominio>/application/use_cases/`, los adaptadores (repositorios, clientes externos) en `backend/modules/<dominio>/infrastructure/`, el cableado en `<dominio>_module.py` y lo transversal en `backend/shared/`. Ver `docs/arquitectura/README.md`.
- Mantén el acceso del cliente a la API en `mobile/services/`.
- Sigue el formato cercano; no hay un formateador global configurado.

## Seguridad

- La conexión a la base (`DB_*` o `DATABASE_URL`) debe apuntar a PostgreSQL y permanecer solo en el servidor.
- Nunca guardes `.env`, tokens, cadenas de conexión o backups generados en Git.
- Mantén el cifrado y la redacción de secretos en los flujos de conexión y backups.
