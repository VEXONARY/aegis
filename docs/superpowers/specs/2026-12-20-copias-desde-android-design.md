# Copias de bases privadas desde la app Android — Diseño

Fecha: 2026-12-20 · Rama base: `refactor/clean-architecture`

## Intención

Aegis se va a lanzar para cualquiera: quien descargue la app debe poder respaldar
sus bases estén donde estén — **en internet**, en **su red local** o en **su
propio Tailscale** — sin instalar nada más.

Hoy todas las copias las hace el servidor de Aegis (`pg_dump` en el contenedor).
El servidor solo alcanza lo que alcanza su máquina, así que la red local o el
tailnet de otra persona le son inalcanzables. Abrirle las redes privadas tampoco
sirve: no llegaría a las redes de los demás y expondría la red del propio
servidor a cualquier cuenta (SSRF). La protección actual
(`shared/infrastructure/postgres_client/connection.py: resolve_destination`) se
queda tal cual.

La idea: **las bases privadas las respalda el propio móvil Android**, que sí está
dentro de esa red cuando la persona está en casa o con Tailscale activo. Las
bases públicas siguen como hoy, en el servidor.

## Objetivos

1. En Android, crear una conexión a una base de la red local o de Tailscale y
   hacer copias manuales desde la app.
2. Copias programadas de esas bases, ejecutadas por Android en segundo plano
   «en cuanto se pueda» (sin hora exacta garantizada).
3. Las copias hechas por el móvil se suben a Aegis y desde ahí se comportan
   igual que las del servidor: historial, descarga, cifrado en disco,
   retención y copia externa (S3).
4. Las bases públicas siguen exactamente igual (servidor, hora exacta, todas
   las plataformas).

## No objetivos (por ahora)

- iPhone: no puede ejecutar `pg_dump`. En iOS y en la web, las conexiones
  «de dispositivo» se ven (historial, descargas) pero no se pueden ejecutar.
- App de escritorio / agente siempre encendido (siguiente paso posible).
- Restaurar desde el móvil.
- Otros motores que no sean PostgreSQL.

## Anti-objetivos (sería un fracaso aunque funcione)

- Que el servidor de Aegis se conecte a una red privada por cualquier vía.
- Que la contraseña de una base de dispositivo llegue al servidor.
- Que una cuenta pueda subir una copia a un proyecto de otra cuenta.
- Que las copias de bases públicas empeoren o cambien de comportamiento.

## Enfoques considerados

| Enfoque | Qué supone | Por qué no / por qué sí |
|---|---|---|
| Abrir redes privadas en el servidor | Cambiar `CONNECTION_ALLOWED_NETWORKS` | Descartado: no llega a las redes de otros y expone la del servidor. |
| Agente Docker / app de escritorio | Instalar algo en un equipo de la red | Fiable y con hora exacta, pero no cumple «solo descargar la app». Queda para después. |
| Móvil como túnel hacia el servidor | El servidor hace `pg_dump` a través del móvil | Solo con la app abierta; mueve el tráfico al revés; no sirve para programadas. |
| **Móvil hace la copia (elegido)** | La APK lleva `pg_dump`; la copia se sube cifrada en tránsito y se cifra en disco en el servidor | Cumple «solo descargar» en Android, programadas en segundo plano. Coste: APK propia y binario nativo. |

El usuario eligió: copias de bases privadas desde la app Android + bases en la
nube desde el servidor como hoy.

## Cómo lo vive la persona

- **Nueva conexión:** al escribir el host, la app lo resuelve **en el propio
  móvil**. Si es privado (loopback, RFC 1918, enlace local, Tailscale
  100.64.0.0/10, o un nombre que solo resuelve en el móvil, como MagicDNS
  `*.ts.net` o `*.local`), muestra: «Esta base está en tu red: las copias las
  hará este móvil cuando esté conectado a ella». Si es pública: «Las copias las
  hace Aegis en la nube» (flujo actual).
- **Probar conexión** en una base de dispositivo la hace el móvil, no el servidor.
- **Hacer copia ahora:** la ejecuta el móvil; se ve el progreso
  («Copiando… / Subiendo… / Lista») y aparece en el historial.
- **Programadas:** misma pantalla de horario que hoy. El móvil las ejecuta
  cuando le toca y se cumplen las condiciones (red alcanzable; por defecto solo
  wifi). Si una copia programada lleva más de un periodo sin hacerse, el
  historial muestra «Pendiente: este móvil no ha podido conectar con la base».
- **En otro dispositivo** (web, iPhone u otro Android) la conexión aparece con
  la etiqueta «Copias desde: Android de <nombre>», con historial y descargas,
  sin botón de copiar. En otro Android se puede «Usar también este móvil»
  volviendo a escribir la contraseña.

## Diseño

### Servidor (backend)

- **Proyecto con ejecutor:** nueva columna `projects.runner` con
  `'server' | 'device'` (por defecto `'server'`; migración en `backend/db/`).
  En un proyecto `device` el servidor **no guarda la contraseña** (la columna
  de credenciales cifradas queda vacía para la contraseña) y **nunca** intenta
  conectarse: `run_requested_jobs`, `run_scheduled_backup`, `connection_status`
  y `test_connection` lo rechazan o lo saltan.
- **Alta de proyecto de dispositivo:** `POST /api/projects` acepta
  `runner: "device"`. Para esos proyectos **no** se llama a
  `resolve_destination` (el servidor no se conecta), pero se guardan host,
  puerto, base, usuario y SSL para mostrarlos. El servidor no puede verificar
  que el host sea privado (puede ser un nombre que solo resuelve en el móvil);
  no hace falta, porque nunca se conecta a él.
- **Subida de copias:** `POST /api/projects/{id}/device-backups`
  (multipart o cuerpo binario en streaming; decisión del constructor), solo el
  propietario del proyecto y solo si `runner = 'device'`. Recibe el `.dump`
  (formato custom, `-Fc`) y metadatos (`started_at`, `finished_at`,
  `pg_dump_version`, `server_version`, `trigger: manual|scheduled`,
  `Idempotency-Key`). El servidor:
  1. Limita tamaño (`DEVICE_BACKUP_MAX_MB`, por defecto 2048) y comprueba
     espacio en disco antes de aceptar (reutiliza la comprobación del runner).
  2. Escribe en un temporal, verifica con `pg_restore --list` (sin conexión a
     ninguna base), genera el `.sql` con `pg_restore --file` igual que hoy,
     cifra ambos con Fernet (`BACKUP_ENCRYPTION_KEY`) y borra el claro.
  3. Registra en `backup_history` con un nuevo campo `origen`
     (`'server' | 'device'`) y entra en la misma retención y copia externa.
  4. Un fallo reportado por el móvil se registra con
     `POST /api/projects/{id}/device-backups/failures` (mensaje ya redactado
     por el móvil; el servidor vuelve a pasarlo por `sanitize`).
  - Límite de peticiones por cuenta en ambas rutas.
- **Estado de programadas:** el horario sigue guardado en el proyecto. El
  scheduler del servidor ignora los proyectos `device`; el móvil consulta
  `GET /api/projects/active` (ya existe) y decide.
- **Snapshot de rutas y `test_architecture.py`** se actualizan; el caso de uso
  nuevo va en `modules/backups/application/use_cases/` y el adaptador de
  archivos reutiliza `infrastructure/backup_files.py` y el cifrado actual.

### App Android

- **Salir de Expo Go:** la app pasa a compilarse como *development build* /
  APK propia con EAS (`eas.json`, perfiles `development` y `production`).
  Expo Go deja de servir para Android; la web sigue igual.
- **Módulo nativo `aegis-pgdump`** (Expo Modules API, Kotlin, en
  `mobile/modules/aegis-pgdump/`):
  - Empaqueta `pg_dump` y sus bibliotecas (libpq, OpenSSL, zlib/zstd/lz4)
    para `arm64-v8a` (y `x86_64` para el emulador) como `jniLibs`
    (`libpg_dump.so`), porque Android solo permite ejecutar binarios desde el
    directorio de bibliotecas nativas.
  - API JS: `testConnection(params) -> {ok, serverVersion, latencyMs, error}` y
    `dump(params, outPath, onProgress) -> {ok, bytes, pgDumpVersion, error}`.
    La contraseña se pasa por variable de entorno `PGPASSWORD` al proceso,
    nunca por línea de comandos ni a logs.
  - Versión de `pg_dump`: la última estable de PostgreSQL disponible al
    construir; `pg_dump` funciona contra servidores de igual o menor versión.
    Si la base es más nueva, error claro: «Tu base usa PostgreSQL N; actualiza
    Aegis».
- **Credenciales en el móvil:** `expo-secure-store` (Keystore de Android),
  clave por proyecto. Nunca se envían al servidor.
- **Clasificación del host** (`mobile/services/networkTarget.ts`): misma lista
  de rangos privados que el servidor, más «no resuelve desde el servidor»
  (`*.local`, `*.ts.net`, nombres sin punto).
- **Programadas en segundo plano:** `expo-background-task` (WorkManager).
  Cada ejecución (mínimo cada 15 min, cuando Android decide) recorre los
  proyectos `device` de este móvil cuyo horario indique que toca o que llevan
  atrasados, comprueba condiciones (red; por defecto solo wifi, opción «permitir
  datos móviles» por proyecto) y ejecuta una copia por vez. Android puede
  retrasarlas; eso es aceptado.
- **Copia manual:** se ejecuta en primer plano con progreso; si la copia es
  larga, usa un servicio en primer plano con notificación para que Android no
  la corte.
- **Subida:** al terminar, sube el `.dump` a la ruta nueva y borra el archivo
  local. Si no hay conexión con Aegis, reintenta en la siguiente ejecución en
  segundo plano (máximo 1 copia pendiente por proyecto; la más reciente
  sustituye a la anterior).
- **iPhone y web:** las conexiones `device` se muestran sin botón de copiar
  y con el texto «Las copias de esta base las hace la app Android».

### Seguridad

- El servidor no gana ningún camino nuevo hacia redes privadas.
- La contraseña de bases de dispositivo vive solo en el Keystore del móvil.
- La subida exige el token de la cuenta propietaria; el archivo no se confía:
  se valida con `pg_restore --list`, se limita el tamaño y se cifra en disco
  como el resto.
- En tránsito, la copia viaja sin cifrar por la app: **la API publicada debe
  ir por HTTPS** (requisito para lanzar). En desarrollo, Tailscale ya cifra el
  tráfico.
- Los mensajes de error del móvil se redactan (sin contraseñas ni cadenas de
  conexión) antes de enviarse y el servidor los vuelve a sanear.

## Fase 0: prueba de concepto (antes de construir lo demás)

El mayor riesgo es empaquetar y ejecutar `pg_dump` en Android. Antes de tocar
el resto, una prueba desechable: una APK mínima con el módulo nativo que haga
`pg_dump` contra la base del VPS por Tailscale desde un móvil real. Si no
funciona de forma razonable, se vuelve a esta conversación antes de seguir
(alternativa: exportador propio en Kotlin con `COPY`, mucho más trabajo).

## Restricciones

- Backend con la arquitectura modular por dominio actual (`AGENTS.md`).
- Textos de la app en español.
- La API HTTP existente no cambia de forma incompatible: solo se añaden campos
  opcionales (`runner`, `origen`) y rutas nuevas.
- Nunca guardar `.env`, tokens ni copias en Git.

## Decisiones tomadas por mí (revisables)

- La contraseña de bases de dispositivo solo en el móvil (si lo pierdes, la
  vuelves a escribir en otro móvil).
- Por defecto, programadas solo con wifi.
- El móvil sube el `.dump`; el `.sql` lo genera el servidor (menos trabajo en
  el móvil, mismo resultado que hoy).
- Un proyecto de dispositivo se puede ejecutar desde varios Android de la misma
  cuenta si en cada uno se escribe la contraseña.

## Precisiones tras la revisión (decisiones mías)

- **Alcance del plan:** primero se planifica y ejecuta solo la **Fase 0**. Con
  su resultado se escribe el plan del resto (backend y app). El backend no
  empieza antes, porque si `pg_dump` en Android no es viable el diseño cambia.
- **Listón de la Fase 0 (pasa si se cumplen todos):** móvil real Android 10+
  `arm64-v8a`; `pg_dump -Fc` de la base del VPS por Tailscale con
  `sslmode=require` y también sin SSL en la red local; base de al menos 100 MB
  completa sin errores; la copia sobrevive a apagar la pantalla gracias al
  servicio en primer plano; el `.dump` resultante pasa `pg_restore --list` en
  el PC. APK de prueba de menos de 60 MB añadidos.
- **Quién decide que toca una programada y cómo se evitan duplicados:** el
  horario es el mismo cron de hoy (`projects.schedule`, validado con
  APScheduler) en la misma zona horaria que el scheduler del servidor (UTC).
  El servidor calcula «toca» con el cron y la última copia correcta del
  historial. Antes de ejecutar, el móvil pide turno con
  `POST /api/projects/{id}/device-backups/claim`: el servidor concede un
  turno de 2 horas a un solo dispositivo y responde 409 a los demás. La subida
  cierra el turno. `GET /api/projects/active` añade, para proyectos `device`,
  `ultima_copia` y `toca_copia` (opcionales).
- **«Pendiente»** lo calcula el servidor: proyecto `device` con horario cuya
  última copia correcta es anterior a la penúltima ejecución que marca el cron.
- **Proyectos existentes:** `runner` se puede cambiar al editar la conexión.
  De `server` a `device`, el servidor borra la contraseña guardada (el móvil la
  pide y la guarda). De `device` a `server`, se exige la contraseña y pasa por
  `resolve_destination` como cualquier alta. Los proyectos importados de
  Supabase son siempre `server` (son bases en la nube).
- **Identidad del dispositivo:** sin tabla de dispositivos. El móvil genera un
  id aleatorio la primera vez (guardado en secure-store) y envía id y nombre
  («Android · <modelo>») en el turno y en la subida. `backup_history` guarda
  `dispositivo` (nombre). La etiqueta «Copias desde» muestra el dispositivo de
  la última copia correcta. Cualquier Android de la cuenta con la contraseña
  guardada puede ejecutar; el turno evita duplicados.
- **HTTPS:** montar HTTPS en producción queda fuera de este trabajo, pero es
  requisito para lanzar y se anota en «Estado y pendientes». En desarrollo se
  usa Tailscale.
- **EAS y distribución:** se configura EAS con el paquete actual
  (`com.aegis.mobile`), claves de firma gestionadas por EAS, perfiles
  `development` (APK de desarrollo) y `preview` (APK instalable directa). La
  publicación en Google Play queda fuera de este trabajo.

## Lo que se deja al constructor

- Cómo obtener los binarios de `pg_dump` para Android (compilar con el NDK o
  partir de paquetes existentes), respetando licencias (PostgreSQL, OpenSSL).
- Multipart frente a cuerpo binario en la subida; tamaño de bloque.
- Nombre exacto de columnas y migraciones.
- Detalles visuales de las pantallas, siguiendo los componentes existentes.
