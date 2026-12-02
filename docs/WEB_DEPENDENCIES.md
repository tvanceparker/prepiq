# Locked web dependencies

The web application consists of the repository-root Python backend and `frontend/`. React Native stays in `mobile/` and is not included in the web images or web-release verification job.

## Shared baseline

- Python 3.13.12: `.python-version`, the Docker base image and GitHub CI.
- Node 24.21.0: `frontend/.nvmrc`, the Docker build and GitHub CI.
- npm 11.11.1: `frontend/package.json`, Docker build and GitHub CI.
- Direct and transitive Python dependencies: pinned requirements and `requirements-lock.txt` constraints.
- Direct and transitive browser/build/test dependencies: `frontend/package.json` and `frontend/package-lock.json`.
- Official Python, Node, Caddy and MariaDB base images: immutable digest references in Dockerfiles, verification Compose and `deploy/base-images.json`.

`requirements.txt` installs runtime packages. `requirements-test.txt` adds the test suite; `requirements-dev.txt` adds local development tools. Constraints select versions without installing unrelated development packages into the runtime image.

## Browser tooling update

Vite replaces deprecated Create React App/react-scripts. Production output stays in `frontend/build`, preserving the existing smoke-test interface. The frontend keeps its React 18 UI and uses patched Router 7. Existing navigation, API, form and stock-mutation tests remain in place. Jest runs independently of the build tool; Babel stays on its compatible 7.x line.

Use `nvm use`, then `npm ci` inside `frontend/`. The checked-in `.npmrc` supplies the existing legacy peer resolution and requires a supported Node major. Do not regenerate the lockfile during CI or server startup.

The development server listens locally on port 3000 and proxies `/api` to the backend on port 8000. Production uses same-origin `/api/v1` through Caddy. `REACT_APP_API_BASE_URL` remains an optional build-time override; only that specific value is exposed to browser code. Database passwords and other backend environment variables are never bundled.

## Compatibility boundaries

FastAPI stays on 0.135.4 because newer minor releases change route-registration internals used by the current contract checks. APScheduler stays on 3, matching AsyncIOScheduler. H2O stays on 3.46.0.10 and scikit-learn on 1.8.0 for the existing saved binary/pickle model artifacts. Updating these models needs explicit compatibility checks or retraining. The backend still imports H2O, so it remains installed; installation is not a switch to disable training.

The runtime Dockerfile does not install Java. Actual H2O training/inference against a Java cluster is not certified by this release verification. Resource limits, training policy and model migration remain deployment work.

## Security audit

After removing react-scripts and updating Router, the local npm audit reports **zero production dependency advisories**. The complete dependency tree reports **18 moderate, zero high and zero critical** advisories, in the Jest/test tooling chain. Counts are package-level findings and can change as advisories are published. CI rejects high/critical findings across the tree and any moderate-or-higher production findings.

References: [Create React App deprecation](https://react.dev/blog/2025/02/14/sunsetting-create-react-app), [H2O binary model compatibility](https://docs.h2o.ai/h2o/latest-stable/h2o-docs/save-and-load-model.html), [FastAPI pinning](https://fastapi.tiangolo.com/deployment/versions/).
