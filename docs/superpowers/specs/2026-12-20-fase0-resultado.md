# Fase 0 — Resultado: pg_dump dentro de una APK Android

Fecha: 2026-12-20 · Rama: `spike/android-pgdump` · Diseño:
`2026-12-20-copias-desde-android-design.md` · Plan:
`docs/superpowers/plans/2026-12-20-fase0-pgdump-android.md`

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
| 2a | Por red privada sin SSL | Pasa (emulador) | Base en el PC vía `10.0.2.2:55432`. La ruta por **Tailscale** no se probó (necesitaba el móvil). |
| 2b | `sslmode=require` | Pasa (emulador) | PostgreSQL 17 con certificado autofirmado; el servidor registra `SSL enabled (protocol=TLSv1.3, cipher=TLS_AES_256_GCM_SHA384)`. |
| 3 | Base ≥ 100 MB completa | Pasa | 164 MB → `.dump` de 27,43 MB en 72,9 s; `pg_restore --list` correcto y 600 000 filas restaurables. |
| 4 | Sobrevive a la pantalla apagada | Pasa (emulador) | Pantalla apagada (`mWakefulness=Asleep`) durante toda la copia; el servicio terminó solo. |
| 5 | `.dump` válido en el PC | Pasa | Formato CUSTOM, `Dumped by pg_dump version: 18.7`. |
| 6 | APK crece < 60 MB | Pasa | `libpg_dump.so` ocupa 3,06 MB (arm64) y 2,81 MB (x86_64) comprimidos en la APK. |

Además: contraseña errónea → error claro sin la contraseña; host inalcanzable
→ error en < 15 s (`PGCONNECT_TIMEOUT=10`); los fallos no dejan archivos a
medias; la contraseña no aparece en el registro de Android por la app.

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

## Recomendación

Seguir con el diseño tal cual: lo más arriesgado (ejecutar el `pg_dump`
oficial dentro de una APK, con SSL, sobreviviendo a la pantalla apagada y con
un coste de unos 3 MB) funciona. Antes de dar la Fase 0 por cerrada del todo
falta **una sola comprobación**: instalar la APK en un móvil real arm64 y
hacer una copia por Tailscale. Se puede hacer al principio de la siguiente
fase, sin cambiar nada del diseño; si fallara, el problema estaría en el
binario arm64 (se recompila) y no en el enfoque.
