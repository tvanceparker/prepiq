# Private PrepIQ staging

`compose.staging.yaml` runs a persistent MariaDB database, the API and the built web client. Only `127.0.0.1:18081` is published. No database port is published. Use an SSH tunnel to view it before adding public DNS/Caddy routing.

## Private files and initial restore

Credentials live in an ignored, mode-0600 environment file, never in GitHub or a Docker image. The app uses `prepiq_app` with read/write/execute privileges; `prepiq_admin` has full privileges on the PrepIQ database. MariaDB root is separate. Passwords are freshly generated and are not copied from the Mac.

The initial compressed export includes all seven restaurants and all 17 app accounts. App account password hashes are preserved. The local restore rehearsal matched row counts for all 56 tables. The restore helper refuses to run if any target tables already exist or a completed-restore marker exists. Do not bypass that guard to deploy code changes.

On the server, from `/home/taylor/sites/prepiq`:

```sh
docker compose --env-file private/server.env -f compose.staging.yaml up -d --wait db
bash deploy/restore-db.sh private/initial.sql.gz
```

After verifying the restore, start API/web with the same Compose command. Set the exact commit-labelled image names in the private environment file; do not use floating `latest` images.

## Staging runtime

`ENABLE_BACKGROUND_JOBS=false` pauses startup refresh, EOD and scheduled demo work. `ENABLE_ML_MODELS=false` prevents model loads and training while retaining the historical baseline forecast strategies. Defaults remain enabled for existing local development. Registry enrollment and ML policy must be reviewed before enabling them on the copied data.

`APP_ENV=production` requires a strong JWT signing secret and a persistent encryption key, and sends HTTPS-only refresh cookies. Staging initially runs through a private HTTP tunnel and uses `APP_ENV=staging`. Before public hosting switch to production and verify refresh cookies over HTTPS. Existing encrypted external-provider tokens cannot be recovered with a newly generated key; review any existing integrations before enabling them on the copy.

## Code deployment

Push web/backend changes to `deploy/web`. The `Web release verification` workflow must pass backend/database and web checks before its private deployment job can run. The repository variable `PREPIQ_DEPLOY_ENABLED` controls that job. It stays disabled during initial setup.

GitHub builds Linux amd64 images from the checked commit, tags/labels them with its SHA, and streams them over a separate restricted SSH key. No database dump, app password, registry or environment file goes to GitHub. The forced command accepts only a full commit ID, loads those images, checks their labels, takes a database backup, starts API/web and checks `/api/v1/health`. A failed readiness check restores the previous app images; it does not undo database migrations. App deployments do not recreate or reimport MariaDB.

`deploy/publish.sh` and the Compose configuration on the server are operator-controlled deployment infrastructure. Updating those files requires a deliberate SSH/configuration update; ordinary app images cannot modify them. Source scripts in a commit do not automatically replace the server-side deployment helper.

Backups are private consistent exports under `private/backups`. They currently remain on the Droplet; an off-server backup/retention plan is still needed. Never run `docker compose down -v` on this stack: named volumes contain the live data.
