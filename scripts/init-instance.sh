#!/usr/bin/env bash

set -euo pipefail
umask 077

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$script_dir/.."

if [[ "${1:-}" != "--new" ]]; then
  printf 'Uso: %s --new\n' "$0" >&2
  printf 'Este comando solo prepara una instalación nueva y no cambia una instancia existente.\n' >&2
  exit 2
fi

if [[ -e backend/.env ]]; then
  printf 'No se generaron claves porque ya existe backend/.env.\n' >&2
  printf 'Para una instancia existente, sigue el procedimiento de actualización y conserva sus claves.\n' >&2
  exit 1
fi

if [[ ! -f backend/.env.example ]]; then
  printf 'No se encontró backend/.env.example. No se generaron archivos.\n' >&2
  exit 1
fi

if ! git check-ignore -q data/secrets/; then
  printf 'data/secrets/ no está excluido por Git. No se generaron claves.\n' >&2
  exit 1
fi

if find data -type f -print -quit 2>/dev/null | grep -q .; then
  printf 'No se generaron claves porque data/ ya contiene archivos.\n' >&2
  printf 'Revisa si esta instancia ya tiene datos antes de inicializarla.\n' >&2
  exit 1
fi

if ! command -v openssl >/dev/null 2>&1; then
  printf 'Hace falta openssl para generar las claves locales.\n' >&2
  exit 1
fi

secret_dir=data/secrets
mkdir -p "$secret_dir"
chmod 700 data
chmod 700 "$secret_dir"

for secret_name in postgres_password encryption_key backup_encryption_key session_secret instance_id; do
  if [[ -e "$secret_dir/$secret_name" ]]; then
    printf 'Ya existe una clave local. No se sobrescribió ningún archivo.\n' >&2
    exit 1
  fi
done

openssl rand -hex 48 > "$secret_dir/postgres_password"
openssl rand -base64 32 | tr '/+' '_-' | tr -d '\n' > "$secret_dir/encryption_key"
openssl rand -base64 32 | tr '/+' '_-' | tr -d '\n' > "$secret_dir/backup_encryption_key"
openssl rand -hex 48 > "$secret_dir/session_secret"
openssl rand -hex 16 > "$secret_dir/instance_id"
chmod 600 "$secret_dir"/*
install -m 600 backend/.env.example backend/.env

printf 'Se creó la configuración local de una instancia nueva.\n'
printf 'Las claves están en data/secrets/ con permisos restringidos y excluidas de Git.\n'
printf 'Revisa las variables no secretas de backend/.env antes de iniciar Compose.\n'
