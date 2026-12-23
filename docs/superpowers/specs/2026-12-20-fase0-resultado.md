# Fase 0 — Resultado: pg_dump dentro de una APK Android

Fecha: 2026-12-20 · Rama: `spike/android-pgdump` · Diseño:
`2026-12-20-copias-desde-android-design.md` · Plan:
`docs/superpowers/plans/2026-12-20-fase0-pgdump-android.md`

**Plataforma probada:** emulador x86_64, Android API 37; hosts dados como
direcciones IP. Ningún resultado se ha comprobado en un dispositivo real.

## Qué se construyó

- `spikes/android-pgdump/build-pgdump/`: compila en Docker con el NDK r27d
  `pg_dump` **18.7** con OpenSSL 3.5.10 y zlib enlazados estáticamente, para
  `arm64-v8a` y `x86_64` (API 29). Cada binario solo depende de `libc`, `libm`
  y `libdl` del sistema.
- `spikes/android-pgdump/app/`: app Expo SDK 58 mínima con un módulo local en
  Kotlin (`aegis-pgdump`) que ejecuta `libpg_dump.so` desde `nativeLibraryDir`
  dentro de un servicio en primer plano (`dataSync`). La contraseña va solo en
  `PGPASSWORD`; 8 pruebas JVM (argumentos, entorno, redacción, versión más
  nueva, parcial borrado en fallo, binario inexistente, cancelación).

## Listón

| # | Criterio | Resultado | Evidencia |
|---|---|---|---|
| 1 | Móvil real Android 10+ `arm64-v8a` | **Sin comprobar** | El usuario decidió saltar la prueba en el móvil. El binario arm64 está compilado y es un ELF PIE válido, pero no se ha ejecutado. |
| 2a | Por red privada sin SSL | Pasa (emulador) | Base en el PC vía `10.0.2.2:55432` (IP literal). La ruta por **Tailscale** no se probó (necesitaba el móvil). |
| 2b | `sslmode=require` | Pasa (emulador), con desviación | El plan pedía una base en internet (p. ej. Supabase). Se probó el handshake TLS contra un PostgreSQL 17 local con certificado autofirmado, alcanzado por IP; el servidor registra `SSL enabled (protocol=TLSv1.3, cipher=TLS_AES_256_GCM_SHA384)`. Una base en internet por nombre de host **no está verificada**. |
| 3 | Base ≥ 100 MB completa | Pasa (emulador) | 164 MB → `.dump` de 27,43 MB en 72,9 s; `pg_restore --list` correcto y 600 000 filas restaurables. |
| 4 | Sobrevive a la pantalla apagada | Pasa en emulador (73 s); sin comprobar en dispositivo real | Pantalla apagada (`mWakefulness=Asleep`) durante toda la copia; el servicio terminó solo. Un servicio en primer plano no mantiene la CPU despierta: en un móvil real hay que tomar `PARTIAL_WAKE_LOCK` y un `WifiLock` durante toda la copia. |
| 5 | `.dump` válido en el PC | Pasa (emulador) | Formato CUSTOM, `Dumped by pg_dump version: 18.7`. |
| 6 | APK crece < 60 MB | Pasa | `libpg_dump.so` ocupa 3,06 MB (arm64) y 2,81 MB (x86_64) comprimidos en la APK. |

Además (emulador): contraseña errónea → error claro sin la contraseña; host
inalcanzable → error en < 15 s (`PGCONNECT_TIMEOUT=10`); los fallos no dejan
archivos a medias; la contraseña no aparece en el registro de Android por la
app.

## Problemas encontrados

- **Build `release` en Windows** falla por el límite de longitud de rutas
  (ninja en `android/app/.cxx/...`). Para la app real: compilar con EAS (en la
  nube) o desde una ruta corta.
- **Redacción ingenua:** con una contraseña muy corta (1 carácter) el mensaje
  queda estropeado (`timeout e***pired`). Para la app real: redactar solo
  contraseñas de cierta longitud o sustituir por palabra completa.
- **Sin límite de tiempo durante la copia** (solo al conectar) y sin
  `onTimeout` de Android 15 para `dataSync` (≈ 6 h).
- La app debug necesita Metro; en el emulador hubo que redirigir el puerto
  porque el 8081 lo usa el Expo del proyecto principal.

## Riesgo no cubierto por la Fase 0: copias programadas en segundo plano

La Fase 0 solo probó copias lanzadas con la app abierta. Las copias
automáticas chocan con límites de Android: desde Android 12 no se puede
arrancar un servicio en primer plano desde segundo plano
(`ForegroundServiceStartNotAllowedException`); desde Android 14 las
transferencias largas deben ir como trabajos de transferencia de datos
iniciados por el usuario (*user-initiated data transfer jobs*); y `dataSync`
tiene un límite de ≈ 6 h en Android 15. La Fase 1 debe diseñar las copias
programadas alrededor de esto.

## Recomendación

**Fase 0 superada en emulador; condicionada a la prueba en móvil real.** Lo
más arriesgado (ejecutar el `pg_dump` oficial dentro de una APK, con SSL,
con pantalla apagada y con un coste de unos 3 MB) funciona en el emulador.
Se puede seguir con el diseño, pero de forma condicional: si alguna de las
comprobaciones siguientes falla, habrá que revisarlo.

Comprobaciones pendientes al empezar la Fase 1:

- [ ] Móvil real `arm64-v8a`: instalar la APK y hacer una copia.
- [ ] Ruta por Tailscale.
- [ ] Pantalla apagada en móvil real (Doze y ahorro de batería del fabricante)
  con una copia larga.
- [ ] Nombres de host y DNS (nombre público y MagicDNS `*.ts.net`) en vez de IP
  literales.
- [ ] Base en internet (p. ej. Supabase) con `sslmode=require`.
- [ ] Versiones de Android 10 a 14.

## Notas para la fase 1

- Tamaño: ≈ 3 MB por ABI (≈ 5,9 MB la APK universal); `useLegacyPackaging`
  extrae todas las librerías nativas al instalar (más espacio instalado).
- Se descartó `armeabi-v7a`: decidir si importan los Android Go de 32 bits.
- `OPENSSLDIR` apunta al contenedor de build, así que `verify-full` y
  `sslrootcert=system` no tienen almacén de CA en el dispositivo: incluir un
  archivo de CA o usar `/system/etc/security/cacerts`, y ofrecer `verify-full`.
- El SSL por defecto debe ser `prefer` o más estricto, no `disable`.
- La redacción debe cubrir contraseñas cortas y con codificación URL antes de
  subir errores.
- Añadir un watchdog global de la copia y `onTimeout` de Android 15.
- Conservar el contexto de error de varias líneas.
- `stopForeground` dentro de `try/finally`.
- Registrar el runner antes de arrancar el hilo.
- Escalar `destroy()` a `destroyForcibly()` tras un tiempo de gracia.
- Build: checksum fijo del NDK, una sola lista de ABIs, caché de descargas real
  (o quitarla) y revisar una vez las suposiciones de cross-compile de
  `configure`.

## Retest en dispositivo real — 2026-12-21

Se completaron las verificaciones pendientes principales con un TECNO SPARK 20
(Android 13, `arm64-v8a`) conectado por ADB y Tailscale. Este resultado actualiza
la recomendación anterior, que solo tenía evidencia de emulador.

| Prueba | Estado | Evidencia |
|---|---|---|
| Binario arm64 en Android real | Pasa | `pg_dump (PostgreSQL) 18.7`. |
| Build arm64 y x86_64 | Pasa | ELF PIE para Android API 29. Dependencias dinámicas limitadas a `libc`, `libm` y `libdl`. |
| Base privada por Tailscale, sin SSL | Pasa | Base de 102 MB. Dump custom de 30.58 MB en 27.4 s. |
| Servicio durante pantalla apagada | Pasa en una copia de 27.4 s | Se apagó la pantalla al iniciar una segunda copia. El archivo se generó completo y pasó la inspección. Esto no comprueba Doze prolongado ni ahorro agresivo del fabricante. |
| TLS requerido | Pasa en entorno privado | Con `PGSSLMODE=require` se obtuvo un segundo dump válido contra el contenedor de prueba con TLS. Falta un proveedor PostgreSQL público real. |
| Validación del archivo | Pasa | Los dumps pasan `pg_restore --list` de PostgreSQL 18.7. PostgreSQL 16 rechazó el formato 1.16 por antigüedad de su cliente, no por corrupción del dump. |
| APK universal | Pasa | Release universal de 23 MB. Los dos `libpg_dump.so` ocupan 5.5 MB comprimidos. |
| Errores y secreto | Pasa parcialmente | La contraseña errónea mostró un mensaje redactado. Aún falta medir el host inalcanzable y probar redacción de contraseñas cortas/codificadas. |

Los archivos de prueba, la contraseña aleatoria, los certificados y el contenedor
temporal se eliminaron al terminar. La APK de prueba permanece en
`/tmp/aegis-pgdump-spike.apk` y el prototipo Android sigue separado de la app
principal.

### Recomendación actualizada

Continuar con la integración híbrida. La ejecución de `pg_dump` desde Android,
la ruta privada por Tailscale, el formato del archivo y TLS están demostrados.
Antes de dar por cerrado el soporte a bases públicas con TLS, probar el endpoint
propio del usuario desde la APK de prueba, introduciendo la contraseña solo en
el teléfono. Las limitaciones de Doze, trabajos programados y servicio en
primer plano deben resolverse en el diseño de la fase siguiente.
