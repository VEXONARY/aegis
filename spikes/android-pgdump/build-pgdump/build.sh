#!/bin/sh
# Compila pg_dump 18 para Android (ejecutable PIE, libs de terceros estáticas).
# Uso: build.sh <arm64-v8a|x86_64>   (dentro de la imagen; copia a /out/<abi>/libpg_dump.so)
set -eu

ABI="${1:?uso: build.sh <arm64-v8a|x86_64>}"

# --- Versiones fijadas y sus SHA-256 publicados -------------------------------
PG_VERSION=18.7
PG_SHA256=441dfae4280cae3e0425e5f876f80559fb0731c140f1aae22b3e5a54d0411bfd
OPENSSL_VERSION=3.5.10   # rama LTS 3.5
OPENSSL_SHA256=809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03
ZLIB_VERSION=1.4
ZLIB_SHA256=02dd159783677a749c04adbdd02b55b8a2bcc7e054f51b76b549199a916ad584
API=29                   # minSdkVersion (Android 10)

case "$ABI" in
  arm64-v8a) TRIPLE=aarch64-linux-android; OPENSSL_TARGET=android-arm64 ;;
  x86_64)    TRIPLE=x86_64-linux-android;  OPENSSL_TARGET=android-x86_64 ;;
  *) echo "ABI no soportada: $ABI" >&2; exit 2 ;;
esac

: "${TOOLCHAIN:?falta TOOLCHAIN (lo define el Dockerfile)}"
export PATH="$TOOLCHAIN/bin:$PATH"
export ANDROID_NDK_ROOT="${NDK:-/opt/ndk}"
export CC="$TRIPLE$API-clang"
export AR=llvm-ar RANLIB=llvm-ranlib STRIP=llvm-strip

WORK="/work/$ABI"
PREFIX="$WORK/prefix"
mkdir -p "$WORK/src" "$PREFIX" "/out/$ABI"
cd "$WORK/src"

fetch() { # url sha256 archivo
  [ -f "$3" ] || curl -fsSL -o "$3" "$1"
  echo "$2  $3" | sha256sum -c -
}

fetch "https://zlib.net/zlib-$ZLIB_VERSION.tar.gz" "$ZLIB_SHA256" zlib.tar.gz
fetch "https://github.com/openssl/openssl/releases/download/openssl-$OPENSSL_VERSION/openssl-$OPENSSL_VERSION.tar.gz" "$OPENSSL_SHA256" openssl.tar.gz
fetch "https://ftp.postgresql.org/pub/source/v$PG_VERSION/postgresql-$PG_VERSION.tar.bz2" "$PG_SHA256" postgresql.tar.bz2

# --- zlib estático --------------------------------------------------------------
mkdir zlib && tar -xzf zlib.tar.gz -C zlib --strip-components=1
(cd zlib && ./configure --static --prefix="$PREFIX" && make -j"$(nproc)" && make install)

# --- OpenSSL 3 estático ---------------------------------------------------------
# no-shared: solo .a; no-apps/no-tests/no-docs: no hace falta el CLI ni las pruebas.
# --libdir=lib: evita lib64 en x86_64 para que -L$PREFIX/lib lo encuentre.
mkdir openssl && tar -xzf openssl.tar.gz -C openssl --strip-components=1
(cd openssl \
  && ./Configure "$OPENSSL_TARGET" -D__ANDROID_API__=$API no-shared no-tests no-apps no-docs \
       --prefix="$PREFIX" --libdir=lib \
  && make -j"$(nproc)" build_libs && make install_dev)

# --- PostgreSQL: solo libpq y pg_dump --------------------------------------------
mkdir postgresql && tar -xjf postgresql.tar.bz2 -C postgresql --strip-components=1
cd postgresql

# --host: activa el modo cruzado (configure no ejecuta binarios del destino).
# Sin readline/ICU/lz4/zstd: no hacen falta para "-Fc" con gzip.
# CPPFLAGS/LDFLAGS apuntan a las libs estáticas recién compiladas.
# Nota: configure no puede ejecutar pruebas en cruzado; PostgreSQL usa valores
# por defecto seguros en esos casos (ver los avisos "cross compiling" del log).
./configure --host="$TRIPLE" --prefix="$PREFIX/pg" \
  --without-readline --without-icu --without-lz4 --without-zstd \
  --with-openssl --with-zlib \
  CPPFLAGS="-I$PREFIX/include" LDFLAGS="-L$PREFIX/lib" \
  >"$WORK/configure.log" 2>&1 || { tail -40 "$WORK/configure.log"; exit 1; }

# Cabeceras generadas que necesitan common/fe_utils/pg_dump.
make -C src/backend generated-headers
make -C src/port -j"$(nproc)"
make -C src/common -j"$(nproc)"
# Solo libpq.a (la compartida no se usa).
make -C src/interfaces/libpq -j"$(nproc)" libpq.a
make -C src/fe_utils -j"$(nproc)"

# Compila los objetos de pg_dump con make (el enlace del Makefile reconstruye
# libpq.so y lo enlaza dinámicamente, con RUNPATH del contenedor) y luego
# reenlaza a mano: libpq.a por ruta explícita, OpenSSL/zlib estáticos, sin RUNPATH.
# libpgcommon_shlib va tras libpq.a: define los nombres "nominales" de las
# funciones de codificación (pg_char_to_encoding...) que libpq.a referencia y que
# solo existen en libpq.so; libpgcommon.a solo trae las variantes "_private".
make -C src/bin/pg_dump -j"$(nproc)" pg_dump
(cd src/bin/pg_dump && rm -f pg_dump && "$CC" -O2 -o pg_dump *.o \
  -L../../fe_utils -lpgfeutils ../../interfaces/libpq/libpq.a \
  -L../../common -L../../port -lpgcommon_shlib -lpgcommon -lpgport \
  "$PREFIX/lib/libssl.a" "$PREFIX/lib/libcrypto.a" "$PREFIX/lib/libz.a" -lm)

cp src/bin/pg_dump/pg_dump "/out/$ABI/libpg_dump.so"
"$STRIP" "/out/$ABI/libpg_dump.so"
echo "OK: /out/$ABI/libpg_dump.so"
