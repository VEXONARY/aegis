# Fase 0 — pg_dump dentro de una APK Android (prueba de concepto) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Demostrar con una APK desechable que un móvil Android ejecuta el `pg_dump` oficial contra una base de su red (Tailscale) y contra una base en internet con SSL, y produce un `.dump` válido.

**Architecture:** `pg_dump` 18 se compila con el NDK dentro de Docker como un único ejecutable estático por ABI, empaquetado como `libpg_dump.so` en `jniLibs` para que Android lo extraiga a `nativeLibraryDir` (único sitio ejecutable). Una app Expo mínima con un módulo local en Kotlin lo lanza con `ProcessBuilder`, pasando la contraseña por entorno, dentro de un servicio en primer plano para que sobreviva a la pantalla apagada.

**Tech Stack:** Docker + Android NDK r27 (cross-compile), PostgreSQL 18 (última 18.x), OpenSSL 3, zlib; Expo SDK 58 / React Native 0.88 (igual que `mobile/`), Expo Modules API (Kotlin), `expo-build-properties`; build local con el SDK de `%LOCALAPPDATA%\Android\Sdk` y el JDK de Android Studio (`C:\Program Files\Android\Android Studio\jbr`).

**Spec:** `docs/superpowers/specs/2026-12-20-copias-desde-android-design.md` (sección «Fase 0» y «Precisiones tras la revisión»).

## Global Constraints

- Código desechable: todo vive en `spikes/android-pgdump/`; no se toca `mobile/` ni `backend/`.
- Rama: `spike/android-pgdump` creada desde `refactor/clean-architecture`.
- `pg_dump` versión mayor **18** (el VPS usa PostgreSQL 17.12; el contenedor `aegis` ya usa `pg_dump` 18.7). Usar la última 18.x publicada en postgresql.org.
- ABIs: `arm64-v8a` (móvil real) y `x86_64` (emulador `Medium_Phone_API_37.0`). `minSdkVersion` 29 (Android 10).
- Paquete Android del spike: `com.aegis.spike.pgdump` (distinto de `com.aegis.mobile`).
- La contraseña **nunca** en argumentos de línea de comandos, logs ni en la interfaz tras escribirla: solo en `PGPASSWORD` del proceso hijo.
- Binarios compilados y APKs no se suben a Git (`.gitignore` del spike).
- Textos de la interfaz en español. Commits en español `tipo(ámbito): …` con el trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Disco: C: tiene ~28 GB libres. Antes de cada tarea pesada comprobar `df -h /c`; si baja de 8 GB, parar y avisar.

### Listón de la Fase 0 (del spec; pasa solo si se cumplen todos)

1. Móvil real Android 10+ `arm64-v8a`.
2. `pg_dump -Fc` por Tailscale **sin SSL** y contra una base en internet con `sslmode=require` *(ajuste: el VPS no acepta PostgreSQL por Tailscale hoy; la parte SSL se prueba con una base pública del usuario, p. ej. un proyecto Supabase; la parte Tailscale con una base desechable en este PC expuesta solo a la IP de Tailscale)*.
3. Base de al menos 100 MB copiada completa sin errores.
4. La copia sobrevive a apagar la pantalla (servicio en primer plano).
5. El `.dump` pasa `pg_restore --list` en el PC.
6. La APK de prueba crece menos de 60 MB por llevar `pg_dump`.

## Review Focus

1. Contraseña filtrada en `ps`/argv, logcat o el texto de error mostrado → el test de `PgDumpArgs` y la redacción de stderr lo cubren (Tarea 2).
2. Binario no extraído o sin permiso de ejecución (empaquetado moderno sin `useLegacyPackaging`) → la Tarea 3 lo verifica en el emulador con «Versión».
3. Servidor más nuevo que `pg_dump` (p. ej. PostgreSQL 19) → stderr «server version mismatch» se traduce a «Tu base usa una versión de PostgreSQL más nueva que este pg_dump» (test en Tarea 2).
4. Host inalcanzable que deja la app colgada → `PGCONNECT_TIMEOUT=10` y error en < 15 s (comprobado en Tarea 3).
5. Copia que falla a medias (sin espacio, conexión cortada) → el archivo parcial se borra (test en Tarea 2).

---

### Task 1: Compilar `pg_dump` 18 para Android

**Files:**
- Create: `spikes/android-pgdump/build-pgdump/Dockerfile`
- Create: `spikes/android-pgdump/build-pgdump/build.sh`
- Create: `spikes/android-pgdump/.gitignore` (ignora `out/`, `app/android/`, `app/node_modules/`, `*.apk`, `**/jniLibs/**/*.so`)
- Create: `spikes/android-pgdump/README.md` (cómo compilar y probar, en español)

**Interfaces:**
- Produces: `spikes/android-pgdump/out/<abi>/libpg_dump.so` para `arm64-v8a` y `x86_64`: ejecutable ELF PIE, enlazado estáticamente contra OpenSSL 3, zlib y libpq (sin dependencias `.so` salvo las del sistema Android: `libc`, `libm`, `libdl`, `liblog`). Sin readline, ICU ni lz4/zstd (no hacen falta para `-Fc` con gzip).

- [x] **Step 1:** `Dockerfile` basado en `ubuntu:24.04` que instala el NDK r27 (Linux) y herramientas de compilación; `build.sh <abi>` compila zlib y OpenSSL 3 estáticos y PostgreSQL 18 con `--host` del triple del NDK (`aarch64-linux-android29` / `x86_64-linux-android29`), `--without-readline --without-icu --with-openssl --with-zlib`, forzando enlace estático de libpq (solo `libpq.a` disponible al enlazar `src/bin/pg_dump`). Copia `pg_dump` como `out/<abi>/libpg_dump.so` y lo pasa por `llvm-strip`.
- [x] **Step 2: Verificar el binario**
  Run: `docker run --rm -v "$PWD/out:/out" <imagen> sh -c 'file /out/*/libpg_dump.so; llvm-readelf -d /out/arm64-v8a/libpg_dump.so | grep NEEDED'`
  Expected: `ELF 64-bit LSB pie executable, ARM aarch64` y `x86-64`; `NEEDED` solo `libc.so`, `libm.so`, `libdl.so` (y opcionalmente `liblog.so`). Tamaño de cada uno < 15 MB.
- [x] **Step 3: Probar en Android por adb**
  Se ejecutó el binario `arm64-v8a` en el TECNO SPARK 20 conectado por ADB (Android 13) y devolvió `pg_dump (PostgreSQL) 18.7`. El emulador `x86_64` aún no se probó en ejecución.
- [ ] **Step 4: Commit** (solo scripts, README y `.gitignore`)
  `git commit -m "spike(android): compilar pg_dump 18 para Android con el NDK"`

### Task 2: Módulo nativo `aegis-pgdump` y app mínima

**Files:**
- Create: `spikes/android-pgdump/app/` (Expo SDK 58 en blanco con TypeScript; `app.json` con `android.package: "com.aegis.spike.pgdump"`, `expo-build-properties` con `android.minSdkVersion: 29` y `android.useLegacyPackaging: true`)
- Create: `spikes/android-pgdump/app/modules/aegis-pgdump/` (módulo local de Expo, Kotlin)
  - `android/src/main/java/.../PgDumpArgs.kt`
  - `android/src/main/java/.../PgDumpRunner.kt`
  - `android/src/main/java/.../DumpService.kt` (servicio en primer plano, tipo `dataSync`, con notificación «Aegis está copiando tu base»)
  - `android/src/main/java/.../AegisPgDumpModule.kt`
  - `android/src/main/jniLibs/<abi>/libpg_dump.so` (copiado desde `out/` por `scripts/copy-binaries.sh`, ignorado por Git)
  - `index.ts`
  - Test: `android/src/test/java/.../PgDumpArgsTest.kt`, `PgDumpRunnerTest.kt`
- Create: `spikes/android-pgdump/app/App.tsx` (una pantalla)

**Interfaces:**
- Consumes: `out/<abi>/libpg_dump.so` (Tarea 1).
- Produces (JS, `modules/aegis-pgdump/index.ts`):
  - `type DumpParams = { host: string; port: number; database: string; user: string; password: string; sslmode: 'disable' | 'require' }`
  - `version(): Promise<string>`
  - `dump(params: DumpParams, fileName: string): Promise<{ ok: boolean; bytes: number; seconds: number; path: string; error: string | null }>` — escribe en `getExternalFilesDir(null)/<fileName>` (para poder sacarlo con `adb pull`), ejecutado dentro de `DumpService`.
- Kotlin:
  - `object PgDumpArgs { fun build(p: DumpParams, outPath: String): List<String>; fun env(p: DumpParams): Map<String, String> }`
  - `object PgDumpErrors { fun friendly(stderr: String, password: String): String }`

- [ ] **Step 1: Tests que fallan** (`PgDumpArgsTest`, `PgDumpRunnerTest`, JUnit en la JVM):
  ```kotlin
  @Test fun argumentosNoIncluyenLaContrasena() {
      val p = DumpParams("100.64.1.2", 5432, "app", "walter", "S3creta!x", "disable")
      val args = PgDumpArgs.build(p, "/x/a.dump")
      assertEquals(listOf("-Fc", "--no-password", "-h", "100.64.1.2", "-p", "5432",
          "-U", "walter", "-d", "app", "-f", "/x/a.dump"), args)
      assertFalse(args.any { it.contains("S3creta!x") })
  }
  @Test fun entornoLlevaContrasenaSslYTimeout() {
      val env = PgDumpArgs.env(DumpParams("h", 5432, "d", "u", "pw", "require"))
      assertEquals("pw", env["PGPASSWORD"]); assertEquals("require", env["PGSSLMODE"])
      assertEquals("10", env["PGCONNECT_TIMEOUT"])
  }
  @Test fun errorRedactaLaContrasena() {
      assertFalse(PgDumpErrors.friendly("FATAL: password pw123 failed", "pw123").contains("pw123"))
  }
  @Test fun versionMasNueva() {
      assertEquals("Tu base usa una versión de PostgreSQL más nueva que este pg_dump.",
          PgDumpErrors.friendly("pg_dump: error: aborting because of server version mismatch", "x"))
  }
  @Test fun fallidoBorraElParcial() { /* PgDumpRunner con un ejecutable falso que escribe y sale con 1: el archivo no existe después */ }
  ```
- [x] **Step 2:** `cd app/android && ./gradlew :aegis-pgdump:testDebugUnitTest` con JDK 25 y SDK Android local. Las pruebas compilaron y pasaron.
- [x] **Step 3:** Implementar `PgDumpArgs`, `PgDumpErrors` y `PgDumpRunner(binary: File, outFile: File)` (`ProcessBuilder`, entorno de `PgDumpArgs.env`, stderr capturado y pasado por `friendly`, borra `outFile` si el código de salida ≠ 0). El binario es `File(context.applicationInfo.nativeLibraryDir, "libpg_dump.so")`.
- [x] **Step 4:** Las pruebas JVM pasaron.
- [x] **Step 5:** `DumpService` + `AegisPgDumpModule` (`version`, `dump`) y `App.tsx` compilados e instalados en el dispositivo. La APK release inicia sin Metro.
- [ ] **Step 6: Commit** `spike(android): módulo nativo que ejecuta pg_dump y app de prueba`

### Task 3: Prueba en el emulador (red local)

**Files:** ninguno nuevo (resultados en el informe de la Tarea 5).

- [ ] **Step 1: Base de 100 MB.** No se ejecutó en el emulador. La prueba equivalente con una base de 102 MB se hizo en el TECNO SPARK 20 y está documentada en la Tarea 4.
- [ ] **Step 2:** No se ejecutó en el emulador. La APK release con el módulo y ambos ABI se instaló en el TECNO SPARK 20.
- [ ] **Step 3:** No se probó `10.0.2.2` en el emulador. La conexión por Tailscale desde el teléfono pasó.
- [ ] **Step 4:** No se ejecutó en el emulador. El dump obtenido desde el teléfono pasó `pg_restore --list` con PostgreSQL 18.
- [ ] **Step 5:** No se midió el host inalcanzable. La contraseña errónea produjo un error redactado en el teléfono.
- [ ] **Step 6:** No se comparó una APK de referencia sin `jniLibs`. La APK release con ambos ABI pesa 23 MB y los binarios suman 5.5 MB comprimidos, por debajo del límite de 60 MB.

### Task 4: Prueba en el móvil real (necesita al usuario)

**Files:** ninguno nuevo.

- [x] **Step 1: Base por Tailscale.** Contenedor desechable `aegis-spike-pg` (postgres:16-alpine) publicado solo en `100.67.241.101:55433`, con base de 102 MB y contraseña efímera.
- [x] **Step 2:** ADB detectó el TECNO SPARK 20 autorizado, con Tailscale activo. La APK release se instaló directamente.
- [x] **Step 3:** Copia por Tailscale sin SSL correcta. Una segunda copia terminó mientras la pantalla estaba apagada y pasó `pg_restore --list`.
- [ ] **Step 4:** `sslmode=require` produjo un dump válido desde Android contra la base temporal habilitada con TLS. Falta probar una base pública real del usuario.
- [x] **Step 5:** Los dumps de Tailscale y TLS se recuperaron con `adb pull` y pasaron `pg_restore --list` con PostgreSQL 18. Los dumps se borraron del teléfono y del PC al terminar.
- [x] **Step 6:** Se detuvo y eliminó el contenedor temporal y se borraron los archivos de credenciales y certificados de prueba.

### Task 5: Informe y decisión

**Files:**
- Create: `docs/superpowers/specs/2026-12-20-fase0-resultado.md`

- [x] **Step 1:** Tabla con los 6 criterios del listón: pasa/falla, evidencia, tamaños, versión de Android y problemas encontrados.
- [x] **Step 2:** Recomendación: continuar con el diseño híbrido, dejando pendiente la prueba contra una base pública real.
- [ ] **Step 3:** Commit `docs(spike): resultado de la fase 0 de pg_dump en Android` y nota en el vault (Bitácora y Estado y pendientes).
