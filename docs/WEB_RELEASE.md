# Verify before deploying PrepIQ

This branch prepares and verifies a web release. It does not connect to the Droplet, configure DNS, import personal data, publish an image registry package, or deploy the application.

## Local checks

Select Python using `.python-version`, activate `.venv`, then install with `python -m pip install -r requirements-dev.txt` and run `python -m pip check`.

Inside `frontend/`:

```sh
nvm use
npm ci
npm run typecheck
npm run check:structure
npm run lint
npm test -- --runInBand
npm run build
```

For the same Linux dependencies and database settings used by the new GitHub workflow, from the repository root:

```sh
docker compose -p prepiq-verify -f compose.verify.yaml build tests
docker compose -p prepiq-verify -f compose.verify.yaml run --rm tests
docker compose -p prepiq-verify -f compose.verify.yaml down
docker build -f frontend/Dockerfile -t prepiq-web:verify .
docker build --target production -t prepiq-api:verify .
```

The verification database is disposable, isolated inside Docker and stored in tmpfs. Its known password is exclusively for synthetic tests. It has no host database port. Tests recreate tables only in `prepiq_validation`. MariaDB uses `innodb_snapshot_isolation=OFF`, matching the existing local configuration and MySQL-style current locking reads; this is a required compatibility setting, not an arbitrary test workaround.

The web image serves built browser files through Caddy on port 8080 and forwards `/api/*` to the `api` service on port 8000. The API image starts one worker, because the scheduler currently starts inside each API process. The images intentionally contain no local `.env`, database dump, demo credential registry, saved model files or React Native client. They are packaging inputs, not an initialized deployment.

## GitHub verification

`Web release verification` runs on pushes to `chore/web-dependencies`, `deploy/web` and `main` (mobile-only changes excluded), or by manual dispatch. It uses the same lockfiles, exact runtime versions and Dockerfiles. It runs the backend suite against disposable MariaDB, the web tests/build, and the existing synthetic desktop/phone screen matrix. No live backend is used by the browser checks.

The workflow stores the browser build, test summaries and SHA-256 fingerprints of release inputs as a 14-day artifact. Those artifacts are verification evidence, not a backup. The new workflow does not need deployment secrets. Existing broader CI remains available and retains mobile validation separately from this web-only path.

## Eventual server release

Once hosting and data migration are reviewed, build a release image once from a green commit, label it with that Git SHA, publish it to the registry, and record its immutable digest. The server should pull that exact digest; it must not run `pip install`, `npm install` or rebuild from a floating branch. This is how the tested package versions stay consistent through deployment. Macs and the Droplet have different CPU architectures, so Linux amd64 verification must also pass on GitHub.

A named database volume, private environment configuration, protected demo registry and model storage, initial database restore, backups, health checks and rollback are still required before public hosting. Replacing an app image must never reimport the local database or reset operational data. Database schema changes require reviewed migrations separate from code rollback.

## Local validation recorded

- macOS Node 24.21.0: TypeScript, lint, structure checks, 37 suites / 135 tests and production build passed after the Vite/Router updates.
- Linux arm64 Docker: all 855 backend tests passed against disposable MariaDB, with zero skips.
- Both runtime images built; loopback HTTP checks passed for the homepage, an SPA deep link and a proxied unauthenticated API request (expected 401).
- The local `.venv` was updated from the same Python constraints; `pip check` passed.
- Production npm audit: zero advisories; full tree: 18 moderate, zero high and zero critical.
- These checks use synthetic fixtures. Real migrated-user login, saved-model inference/training and restore/backup verification still belong to the deployment/data-migration stage.
