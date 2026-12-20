# Seguridad

- PostgreSQL es obligatorio y solo el backend conoce los datos de conexión (`DB_*` o `DATABASE_URL`).
- Cada cuenta queda aislada por `owner_user_id`; todas las operaciones de recursos aplican ese filtro.
- Los proyectos y cuentas ajenos responden como inexistentes, sin revelar su existencia.
- Los PAT y las cadenas de conexión se cifran en reposo; se redactan en logs y errores.
- Las contraseñas se almacenan con PBKDF2-SHA256, TOTP es opcional (su secreto se guarda cifrado con `ENCRYPTION_KEY`) y los refresh tokens se rotan.
- Límites por IP reducen intentos de acceso y tráfico excesivo. La IP es siempre la de la conexión; solo un proxy de confianza (`FORWARDED_ALLOW_IPS`, por defecto `127.0.0.1`) puede indicar otra con `X-Forwarded-For`.

## Registro e inicio de sesión

- **Correo verificado.** Una cuenta nueva no puede entrar hasta confirmar su correo con el código enviado por Brevo. Las cuentas creadas antes de este cambio (sin correo) quedan habilitadas.
- **Códigos guardados como hash.** El código de 6 dígitos se guarda como HMAC-SHA256 con `SESSION_SECRET` y el id de la cuenta; quien lea la base no puede usarlo. Se compara en tiempo constante (`hmac.compare_digest`).
- **Un solo uso, caducidad y límites.** El código vence en 10 minutos (configurable), se borra al usarse, admite 5 intentos y pedir otro invalida el anterior. Entre envíos hay 60 s y como mucho 5 envíos por cuenta al día, para que el reenvío no sirva para inundar un buzón.
- **Correo y usuario en uso, a la vista (decisión del 2026-12-20).** El registro responde `409` si el usuario o el correo ya tienen una cuenta confirmada, y `POST /api/auth/availability` lo dice antes de enviar. Es un cambio buscado: antes el correo duplicado respondía igual que un alta nueva, pero la persona solo se enteraba al esperar el correo. A cambio, cualquiera puede comprobar si un correo tiene cuenta; lo frenan los límites por IP (registro 10/h; disponibilidad 20/min y 120/h). La verificación y el reenvío siguen respondiendo igual para correos desconocidos, y el login devuelve el mismo `401` para usuario inexistente, contraseña incorrecta o cuenta bloqueada.
- **Tiempo de respuesta uniforme.** Si la cuenta no existe, el login calcula igualmente un PBKDF2 sobre un hash ficticio, de modo que la respuesta no es más rápida.
- **Restablecer la contraseña por correo.** El código de 6 dígitos se guarda como HMAC con un propósito propio (no vale como código de verificación), se compara en tiempo constante, admite 5 intentos, vence y sirve una vez. La petición responde siempre igual y envía el correo en segundo plano, así que ni el texto ni el tiempo revelan si la cuenta existe. Tras 3 peticiones de código seguidas para un mismo correo, las siguientes se bloquean 15 minutos; el bloqueo vale para cualquier correo, exista o no la cuenta, y el correo se guarda solo como hash HMAC (`identity.password_reset_requests`). Al cambiarla se cierran todas las sesiones, se quita el bloqueo por intentos y se avisa al dueño por correo.
- **Login solo con correo.** El nombre de usuario no sirve para entrar; las cuentas sin correo no pueden iniciar sesión hasta tener uno verificado.
- **Sin secuestro de cuentas pendientes.** Registrarse de nuevo con un correo pendiente solo reenvía su código: no cambia la contraseña de la cuenta, que podría quedar en manos de quien se adelantó. Las cuentas pendientes se eliminan a las 24 horas para que nadie reserve un usuario o correo ajeno.
- **Límites por IP y por cuenta.** Además de los límites por IP de cada ruta, el bloqueo temporal (15 min) se aplica tras 8 fallos desde la misma IP sobre una cuenta y tras 30 fallos desde cualquier IP, que frena ataques distribuidos sin que un tercero pueda dejar fuera al dueño con pocos intentos. Correo y usuario comparten el mismo contador.
- **Contraseñas.** Entre 12 y 256 caracteres, con al menos una minúscula, una mayúscula, un número y un carácter especial (el espacio no cuenta); una contraseña enorme se rechaza sin calcular PBKDF2. Se exige al registrarse y al restablecerla; las cuentas existentes siguen entrando con su contraseña.
- **Auditoría.** Se registran `account_register`, `email_verify`, `email_code_resend` y `app_login` con su resultado. Nunca se guarda el código, la contraseña ni el texto escrito como usuario.
- **Correo sin secretos a la vista.** El código no va en el asunto (se vería en notificaciones). La clave de Brevo viaja solo en la cabecera `api-key`, no aparece en errores ni logs, y la URL de la API debe ser HTTPS.
- **La app no pone el correo en la URL** durante la verificación; lo guarda solo en memoria.
- Conexiones a bases de usuarios: host, usuario, base y modo SSL se validan (sin «=» ni cadenas de conexión incrustadas) y, antes de conectar, se rechazan las direcciones internas (este equipo, redes privadas, Docker, Tailscale, enlace local) salvo las de `CONNECTION_ALLOWED_NETWORKS`. La IP comprobada se fija con `PGHOSTADDR`. La prueba de conexión admite 10 intentos por minuto y 60 por hora por cuenta.
- Las copias se cifran antes de persistirse; los archivos temporales en claro se eliminan al iniciar.
- No guardes claves, `.env`, cadenas de conexión ni backups dentro del control de versiones.

Última auditoría: [auditoría 2026-12-16](auditoria-2026-12-16.md).
