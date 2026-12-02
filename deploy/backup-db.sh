#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
env_file=${PREPIQ_ENV_FILE:-private/server.env}
mkdir -p private/backups
backup="private/backups/prepiq-$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
docker compose --env-file "$env_file" -f compose.staging.yaml exec -T db sh -c \
  'export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"; exec mariadb-dump --single-transaction --quick --skip-lock-tables --hex-blob --routines --events prepiq' | gzip > "$backup"
sha256sum "$backup" > "$backup.sha256"
printf 'Saved private database backup: %s\n' "$backup"
