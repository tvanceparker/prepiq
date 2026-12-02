#!/bin/bash
# Initial restore only. Existing tables are never overwritten by this helper.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
env_file=${PREPIQ_ENV_FILE:-private/server.env}
backup=${1:?Pass the initial .sql.gz backup path}
test -s "$backup"
test ! -e private/initial-restore-complete
count=$(printf 'SELECT COUNT(*) FROM information_schema.tables WHERE table_schema="prepiq";\n' | \
  docker compose --env-file "$env_file" -f compose.staging.yaml exec -T db sh -c \
  'export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"; exec mariadb --batch --skip-column-names prepiq')
if [[ "$count" != "0" ]]; then
  printf 'Refusing restore: the target database already contains tables.\n' >&2
  exit 1
fi
gzip -t "$backup"
gzip -dc "$backup" | docker compose --env-file "$env_file" -f compose.staging.yaml exec -T db sh -c \
  'export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"; exec mariadb prepiq'
mkdir -p private
printf '%s\n' "$(date -u +%FT%TZ) $backup" > private/initial-restore-complete
printf 'Initial restore completed. Verify data before starting the API.\n'
