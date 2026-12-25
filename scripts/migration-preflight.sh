#!/usr/bin/env bash

set -uo pipefail

passed=0
failed=0

report_pass() {
  printf 'PASS %s\n' "$1"
  passed=$((passed + 1))
}

report_fail() {
  printf 'FAIL %s\n' "$1"
  failed=$((failed + 1))
}

if [[ -z "$(git status --porcelain --untracked-files=normal)" ]]; then
  report_pass 'the working tree has no pending source changes'
else
  report_fail 'pending source changes must be committed or reviewed before the migration rehearsal'
fi

if git check-ignore -q --no-index data/.aegis-preflight-placeholder; then
  report_pass 'runtime data is excluded from Git'
else
  report_fail 'runtime data is not safely excluded from Git'
fi

tracked_sensitive_count="$(git ls-files -z | python3 -c '
import sys

paths = sys.stdin.buffer.read().split(b"\0")
excluded_examples = {b".env.example"}
count = 0
for raw_path in paths:
    if not raw_path:
        continue
    path = raw_path.lower()
    name = path.rsplit(b"/", 1)[-1]
    sensitive_env = (name == b".env" or name.startswith(b".env.")) and name not in excluded_examples
    sensitive_key = name.endswith((b".pem", b".key", b".p12", b".pfx"))
    runtime_data = path.startswith(b"data/")
    backup_artifact = name.endswith((b".dump", b".backup", b".bak"))
    if sensitive_env or sensitive_key or runtime_data or backup_artifact:
        count += 1
print(count)
')"
if [[ "$tracked_sensitive_count" == "0" ]]; then
  report_pass 'no tracked environment files, private keys, or backup artifacts were found'
else
  report_fail 'potentially sensitive tracked files require manual review'
fi

if command -v docker >/dev/null 2>&1 && docker compose config --quiet >/dev/null 2>&1; then
  report_pass 'Compose configuration validates without printing configuration values'
else
  report_fail 'Compose configuration could not be validated'
fi

if command -v docker >/dev/null 2>&1; then
  container_id="$(docker compose ps -q backend 2>/dev/null)"
  if [[ -n "$container_id" ]]; then
    health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}unknown{{end}}' "$container_id" 2>/dev/null)"
    if [[ "$health" == 'healthy' ]]; then
      report_pass 'the Compose backend reports healthy'
    else
      report_fail 'the Compose backend is not healthy'
    fi
  else
    report_fail 'the Compose backend is not running'
  fi
else
  report_fail 'Docker is unavailable, so the Compose backend could not be checked'
fi

if [[ -d data ]]; then
  report_pass 'the runtime data directory exists locally'
else
  printf 'CHECK runtime data directory is absent; confirm the correct deployment layout\n'
fi

printf 'CHECK a coherent catalog and file snapshot plus an isolated restore rehearsal remain manual gates\n'
printf 'RESULT %s passed, %s failed\n' "$passed" "$failed"

if (( failed > 0 )); then
  exit 1
fi
