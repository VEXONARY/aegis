# Spike: pg_dump dentro de una APK Android

Prueba de concepto desechable (Fase 0 del diseño «copias desde Android»).
Todo lo de esta carpeta es código de prueba; no forma parte de `mobile/` ni `backend/`.

## 1. Compilar pg_dump 18 para Android

Requiere Docker. Compila de forma cruzada con el NDK r27d (se descarga dentro de la imagen):

```sh
cd spikes/android-pgdump
docker build -t aegis-pgdump-build build-pgdump
mkdir -p out
for abi in arm64-v8a x86_64; do
  docker run --rm -v "$PWD/out:/out" aegis-pgdump-build build.sh $abi
done
```

En Git Bash de Windows antepón `MSYS_NO_PATHCONV=1` a `docker run`.

Resultado: `out/<abi>/libpg_dump.so` (ejecutable ELF PIE, no una librería; se llama
`.so` para que Android lo extraiga a `nativeLibraryDir`, el único sitio ejecutable).
Versiones fijadas en `build-pgdump/build.sh` con su SHA-256: PostgreSQL 18.7,
OpenSSL 3.5.10, zlib 1.4, NDK r27d, API 29. OpenSSL, zlib y libpq van enlazados
estáticamente; solo depende de `libc`, `libm` y `libdl` del sistema.

Si cambias `build.sh`, vuelve a ejecutar `docker build` (el script se copia a la imagen).

## 2. Verificar

```sh
docker run --rm -v "$PWD/out:/out" aegis-pgdump-build \
  sh -c 'file /out/*/libpg_dump.so; llvm-readelf -d /out/arm64-v8a/libpg_dump.so | grep NEEDED'
```

Prueba en el emulador (x86_64):

```sh
adb push out/x86_64/libpg_dump.so /data/local/tmp/pg_dump
adb shell chmod 755 /data/local/tmp/pg_dump
adb shell /data/local/tmp/pg_dump --version   # pg_dump (PostgreSQL) 18.7
```

Los binarios y las APK no se versionan (ver `.gitignore`).

## 3. App de prueba (`app/`)

App Expo SDK 58 mínima (paquete `com.aegis.spike.pgdump`) con el módulo local
`modules/aegis-pgdump` (Kotlin), que lanza `libpg_dump.so` desde `nativeLibraryDir` con
`ProcessBuilder` dentro de un servicio en primer plano. La contraseña solo viaja en
`PGPASSWORD` del proceso hijo. `useLegacyPackaging: true` (vía `expo-build-properties`)
es imprescindible: sin él Android no extrae el binario y no se puede ejecutar.

```sh
cd spikes/android-pgdump/app
npm install
./scripts/copy-binaries.sh        # out/<abi>/libpg_dump.so -> jniLibs del módulo (ignorado por Git)
npx expo prebuild -p android      # genera app/android (ignorado por Git)
npx expo run:android
```

Pruebas unitarias del módulo (JVM; en Windows el ejecutable falso es un `.bat` con `cmd /c`):

```sh
cd app/android && ./gradlew :aegis-pgdump:testDebugUnitTest
```

Las copias se guardan en `/sdcard/Android/data/com.aegis.spike.pgdump/files/`:
`adb pull /sdcard/Android/data/com.aegis.spike.pgdump/files/<archivo>.dump`.
