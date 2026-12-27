# Seguridad

- PostgreSQL es obligatorio y solo el backend conoce los datos de conexión (`DB_*` o `DATABASE_URL`).
- Cada cuenta queda aislada por `owner_user_id`; todas las operaciones de recursos aplican ese filtro.
- Los proyectos y cuentas ajenos responden como inexistentes, sin revelar su existencia.
- Los PAT y las cadenas de conexión se cifran en reposo; se redactan en logs y errores.
- Las contraseñas se almacenan con PBKDF2-SHA256, TOTP es opcional (su secreto se guarda cifrado con `ENCRYPTION_KEY`) y los refresh tokens se rotan.
- Límites por IP reducen intentos de acceso y tráfico excesivo. La IP es siempre la de la conexión; solo un proxy de confianza (`FORWARDED_ALLOW_IPS`, por defecto `127.0.0.1`) puede indicar otra con `X-Forwarded-For`.

## Inicio de sesión y administración de cuentas

- Las cuentas se provisionan y recuperan localmente desde el contenedor mediante `admin_cli.py`. No existe alta pública ni recuperación por correo.
- El acceso usa nombre de usuario y contraseña. Si la cuenta tiene TOTP, exige el código de la app de autenticación.
- Si el usuario no existe, el backend calcula PBKDF2 sobre un hash ficticio para reducir diferencias de tiempo.
- Los intentos tienen bloqueo temporal por IP y por cuenta. La respuesta es uniforme para usuario inexistente, contraseña incorrecta o cuenta bloqueada.
- Las contraseñas se almacenan con PBKDF2-SHA256 y tienen un máximo de longitud para limitar abuso de recursos. El cambio requiere la contraseña actual y revoca las sesiones refresh.
- Auditoría registra el inicio de sesión y el cambio de contraseña sin guardar contraseñas ni códigos TOTP.

- Conexiones a bases de usuarios: host, usuario, base y modo SSL se validan (sin «=» ni cadenas de conexión incrustadas) y, antes de conectar, se rechazan las direcciones internas (este equipo, redes privadas, Docker, Tailscale, enlace local) salvo las de `CONNECTION_ALLOWED_NETWORKS`. La IP comprobada se fija con `PGHOSTADDR`. La prueba de conexión admite 10 intentos por minuto y 60 por hora por cuenta.
- Las copias se cifran antes de persistirse; los archivos temporales en claro se eliminan al iniciar.
- No guardes claves, `.env`, cadenas de conexión ni backups dentro del control de versiones.

Última auditoría: [auditoría 2026-12-16](auditoria-2026-12-16.md).
