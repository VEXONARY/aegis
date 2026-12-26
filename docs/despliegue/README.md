# Despliegue

Consulta el [plan de migración a instancias propias](plan-autohospedado.md) para conocer los cambios propuestos y las pruebas del piloto.

El contenedor ejecuta FastAPI y el planificador. PostgreSQL debe estar disponible y la conexión (`DB_*` o `DATABASE_URL`) configurada antes del arranque. El ejemplo de Compose publica la API solo en loopback; para acceso remoto se recomienda una red privada.

## Instancia nueva con PostgreSQL interno

Este procedimiento es solo para un clon nuevo. Mantén cada instancia en su propio directorio clonado. No lo ejecutes sobre una instancia que ya tenga `backend/.env`, claves o archivos en `data/`. Para esa instalación conserva sus claves y sigue un procedimiento de actualización.

1. Ejecuta `scripts/init-instance.sh --new`. Genera los secretos en `data/secrets/` con permisos restringidos y prepara `backend/.env` desde la plantilla. El comando se detiene si detecta una instalación existente.
2. Inicia la instancia con un nombre Compose propio y el catálogo privado persistente.

   ```sh
   docker compose -p aegis-mi-equipo \
     -f docker-compose.yml -f docker-compose.internal-postgres.yml \
     up -d --build
   ```

   El puerto de PostgreSQL no se publica en el host. Los volúmenes y contenedores quedan separados por el nombre del proyecto Compose. Se puede ajustar `AEGIS_POSTGRES_DB`, `AEGIS_POSTGRES_USER` y `AEGIS_IMAGE_TAG` en el `.env` local de Compose.

   Para alojar dos instancias en el mismo equipo, usa un clon y nombre Compose distintos para cada una. En el `.env` local de cada clon define un puerto host libre, por ejemplo `API_PORT=18080` y `API_BIND_ADDRESS=127.0.0.1`. Para conectar el móvil, publica la API mediante HTTPS o enlázala solo a una interfaz privada accesible por la app, con el firewall limitado a esa red. No expongas PostgreSQL al host.
3. Crea el primer administrador desde el contenedor, sin exponer una ruta de alta pública.

   ```sh
   docker compose -p aegis-mi-equipo \
     -f docker-compose.yml -f docker-compose.internal-postgres.yml \
     run --rm --entrypoint python backend admin_cli.py bootstrap
   ```

   Para recuperar una cuenta administradora usa la acción `reset-admin` del mismo comando. La contraseña se solicita en una entrada oculta y las sesiones renovables anteriores se revocan.

El registro público queda desactivado por defecto. Para abrirlo deliberadamente, cambia `PUBLIC_REGISTRATION_ENABLED` en la configuración local de backend. `/api/health` indica que el proceso responde y `/api/ready` comprueba el catálogo, migraciones, almacenamiento y herramientas PostgreSQL. `/api/instance` informa la versión de API, el identificador persistente de la instancia y sus estados públicos. `MAINTENANCE_MODE=true` detiene el planificador y los workers, y bloquea peticiones que escriben.

## Configurar la app móvil

Cada clon configura `EXPO_PUBLIC_API_URL` en `mobile/.env` antes de compilar. Para EAS, define esa variable en el entorno del perfil de compilación. La dirección debe ser HTTPS en una compilación de producción. La app verifica `/api/instance` al arrancar y el usuario entra con su nombre de usuario y contraseña. La dirección no se solicita durante el inicio de sesión.

El operador puede cambiar la instancia desde **Mi cuenta → Cambiar**. Esa opción queda fuera del flujo habitual de acceso. También puede escanear un QR con la dirección de la API. El QR se puede generar localmente desde el contenedor, sin incluir usuarios, contraseñas ni tokens.

```sh
printf '%s' 'https://aegis.ejemplo.com/api' | docker compose \
  -p aegis-mi-equipo -f docker-compose.yml -f docker-compose.internal-postgres.yml \
  run --rm --no-deps -T --entrypoint qr backend --ascii
```

La app consulta `/api/instance` y comprueba la compatibilidad e identidad de la instancia configurada. Como `EXPO_PUBLIC_API_URL` queda incluida en el binario, es configuración pública de despliegue y no debe llevar credenciales. Cambiarla en una instalación nueva requiere volver a compilar su app.

## Conexión a PostgreSQL

Todas las copias se ejecutan en el servidor de Aegis. La app móvil solo se conecta a la API de esa instancia para administrar proyectos, solicitar copias y consultar su estado. El teléfono no necesita conectividad directa a PostgreSQL.

El servidor Aegis debe resolver el host y alcanzar PostgreSQL por la ruta configurada. Desde Docker, `127.0.0.1` apunta al contenedor de Aegis. Para PostgreSQL instalado en el equipo anfitrión, configura una dirección LAN o Tailscale accesible desde el contenedor y permite conexiones desde su red Docker.

Para destinos privados, autoriza CIDR concretos en `CONNECTION_ALLOWED_NETWORKS` y deja `CONNECTION_ALLOWED_PORTS` en `5432` salvo que el proveedor use otro puerto conocido. El contenedor también necesita una ruta, DNS y reglas de cortafuegos funcionales. La autorización de CIDR no crea conectividad Tailscale ni abre el cortafuegos.

Las credenciales de cada base se configuran desde la app y se almacenan cifradas por Aegis. Las variables `DB_*` corresponden únicamente a la base interna de catálogo de Aegis.

## Variables necesarias

Define la conexión a la base (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE`), `ENCRYPTION_KEY`, `BACKUP_ENCRYPTION_KEY` y `SESSION_SECRET` en el entorno privado del servidor. Configura `BACKUP_DIR`; si se usa almacenamiento remoto, añade las variables `OFFSITE_*`.

## Operación

```sh
docker compose up -d --build
docker compose logs -f backend
```

Las migraciones PostgreSQL se aplican al inicio. Comprueba `/api/health`, revisa logs y valida periódicamente la restauración de un backup cifrado.
