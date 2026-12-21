#!/bin/sh
# Copia los pg_dump compilados (Tarea 1) a jniLibs del módulo local.
set -eu
cd "$(dirname "$0")/.."
for abi in arm64-v8a x86_64; do
  src="../out/$abi/libpg_dump.so"
  dst="modules/aegis-pgdump/android/src/main/jniLibs/$abi"
  [ -f "$src" ] || { echo "Falta $src: compila primero pg_dump (README, sección 1)" >&2; exit 1; }
  mkdir -p "$dst"
  cp "$src" "$dst/libpg_dump.so"
  echo "$abi -> $dst/libpg_dump.so"
done
