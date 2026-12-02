# Web dependency baseline

This baseline covers the repository-root Python backend and `frontend/` browser client. It does not change React Native dependencies or deploy the application.

## Installation

Use Python 3.13 and Node 24 LTS. The existing `.venv` is not upgraded automatically by these source changes. To adopt the baseline, create a fresh virtual environment, then choose one installation:

- `pip install -r requirements.txt`: backend runtime, including forecasting libraries currently imported by the app.
- `pip install -r requirements-test.txt`: runtime plus pytest, pytest-asyncio and SQLite test support.
- `pip install -r requirements-dev.txt`: tests plus local formatting/lint tools.

For the browser client:

```sh
cd frontend
nvm use
npm ci --legacy-peer-deps
```

Use `npm ci` when reproducing the lockfile. The legacy peer option remains necessary because Create React App's older peer declarations do not cover this project's TypeScript/tooling versions. It does not mean that those peer declarations are satisfied; type checks, tests and builds are required.

Direct dependency versions are pinned. `requirements-lock.txt` records the resolved dependencies from the clean Python 3.13 validation environment; the npm lockfile records the browser dependency tree. Revalidate on the deployment platform before releasing; these files do not certify a Linux image or train/validate forecasting models.

## Compatibility boundaries

- Keep React/React DOM/React IS together on 18.3.1, Router on 6, TanStack Table on 8, TypeScript on 5 and ESLint on 8 for this update. Major framework/tool migrations are separate work.
- Keep FastAPI on 0.135.4: newer minor releases change route registration internals used by the current route-contract checks. Broader adoption needs a separate compatibility review.
- Keep APScheduler on 3: `AsyncIOScheduler` is used by the current startup and scheduling code.
- Keep H2O on 3.46.0.10 and scikit-learn on 1.8.0, matching the previous environment. Existing binary/pickle model artifacts require deliberate version compatibility checks or retraining. The unit suite is not evidence that every historical model can load and predict.
- H2O remains a runtime dependency because forecasting modules import it unconditionally. Installing it does not itself disable or enable training. Resource limits and a training policy belong to the deployment work.
- Updated FastAPI query metadata uses `json_schema_extra` in place of the removed arbitrary `enum` keyword. This preserves the existing documented enum hints without adding new request validation.
- Updated Recharts uses the pie label's `name`, derived from `nameKey="sales_channel"`.
- TanStack Query supplies a second mutation-context argument; the prep regression test still verifies the exact business payload and rejected-stock behavior.

## Follow-up before public hosting

Create React App/react-scripts is deprecated. Compatible updates do not remove every transitive development/build-tool advisory. Keep the remaining npm audit findings visible and plan a separate build-tool migration; do not use `npm audit fix --force` as a migration strategy. The production host should serve the built static files rather than expose the development server.

Database migrations, production secrets, auth hardening, Docker configuration, demo enrollment and automatic deployment are separate tasks. No schema change or demo reset is part of this dependency baseline.

## Security audit status

Compatible npm updates reduced the local audit from 70 to 35 reported package advisories: 9 low, 7 moderate, 18 high and 1 critical. This is a package-level report, not a count of exploitable application vulnerabilities. The critical finding is in websocket-driver through the react-scripts development-server/SockJS chain. React Router 6 also has a remaining moderate finding; npm proposes Router 7, which is a separate application migration. Do not describe this baseline as free of vulnerabilities or as a public-release security sign-off.

References: [Create React App deprecation](https://react.dev/blog/2025/02/14/sunsetting-create-react-app), [H2O binary model compatibility](https://docs.h2o.ai/h2o/latest-stable/h2o-docs/save-and-load-model.html), [FastAPI version pinning](https://fastapi.tiangolo.com/deployment/versions/).

## Validation for this update

- Clean temporary Python 3.13 environment: installation, constraints consistency and `pip check` passed. The existing local `.venv` was preserved.
- Full backend suite: 818 passed, 37 skipped. Skips include disposable-MySQL integration tests; no customer/demo database was used as a test target.
- Application import and OpenAPI generation passed without entering the app lifespan or running schedulers.
- Node 24 clean `npm ci --legacy-peer-deps`, TypeScript, source/API/UI boundary checks and lint passed.
- All 37 web suites / 135 tests passed. The production browser build compiled successfully.
- Linux/Docker execution, real saved-model predictions, browser/device layout checks and server deployment were not performed by this update.
