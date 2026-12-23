# Despliegue

Consulta el [plan de migración a instancias propias](plan-autohospedado.md) para conocer los cambios propuestos y las pruebas del piloto.

El contenedor ejecuta FastAPI y el planificador. PostgreSQL debe estar disponible y la conexión (`DB_*` o `DATABASE_URL`) configurada antes del arranque. El ejemplo de Compose publica la API solo en loopback; para acceso remoto se recomienda una red privada.

## Variables necesarias

Define la conexión a la base (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE`), `ENCRYPTION_KEY`, `BACKUP_ENCRYPTION_KEY` y `SESSION_SECRET` en el entorno privado del servidor. Configura `BACKUP_DIR`; si se usa almacenamiento remoto, añade las variables `OFFSITE_*`.

## Operación

```sh
docker compose up -d --build
docker compose logs -f backend
```

Las migraciones PostgreSQL se aplican al inicio. Comprueba `/api/health`, revisa logs y valida periódicamente la restauración de un backup cifrado.
