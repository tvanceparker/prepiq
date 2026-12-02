#!/bin/bash
# Forced SSH command. Accept only a commit-labelled image bundle on stdin.
set -euo pipefail
umask 077
cd /home/taylor/sites/prepiq
exec 9>private/deploy.lock
flock -n 9 || { echo 'Another deployment is running.' >&2; exit 1; }
if [[ ! "${SSH_ORIGINAL_COMMAND:-}" =~ ^deploy\ ([a-f0-9]{40})$ ]]; then
  echo 'Expected a deployment commit.' >&2; exit 1
fi
revision=${BASH_REMATCH[1]}
test -f private/initial-restore-complete
# Partial transfers cannot alter the running services.
gzip -dc | docker load >private/last-image-load.log
for service in api web; do
  image="prepiq-${service}:${revision}"
  actual=$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")
  [[ "$actual" == "$revision" ]] || { echo 'Image revision mismatch.' >&2; exit 1; }
done
bash deploy/backup-db.sh
candidate=$(mktemp private/candidate-env.XXXXXX)
sed -e "s|^PREPIQ_API_IMAGE=.*|PREPIQ_API_IMAGE=prepiq-api:${revision}|" \
    -e "s|^PREPIQ_WEB_IMAGE=.*|PREPIQ_WEB_IMAGE=prepiq-web:${revision}|" private/server.env > "$candidate"
cleanup() { rm -f "$candidate"; }
trap cleanup EXIT
rollback() {
  echo 'Deployment failed; restoring previous app images.' >&2
  docker compose --env-file private/server.env -f compose.staging.yaml up -d --no-deps api web || true
}
trap rollback ERR
docker compose --env-file "$candidate" -f compose.staging.yaml up -d --no-deps api web
for attempt in $(seq 1 45); do
  if curl -fsS --max-time 3 http://127.0.0.1:18081/api/v1/health >/dev/null 2>&1; then
    cp private/server.env "private/previous-release-$(date -u +%Y%m%dT%H%M%SZ).env"
    mv "$candidate" private/server.env
    trap - ERR
    printf 'Deployed commit %s; database readiness passed.\n' "$revision"
    exit 0
  fi
  sleep 2
done
echo 'Readiness failed; restoring the previous app images.' >&2
docker compose --env-file private/server.env -f compose.staging.yaml up -d --no-deps api web
exit 1
