# AGENTS.md

<!--
Copilot/AI Agent Manifest
This file provides system context for code generation, architectural reasoning,
and AI-assisted development across the PrepIQ repository.
Copilot should read this file before generating or modifying code.
-->

---

## Active AI Agent Roles

These roles are conceptual guidance profiles for reasoning and implementation decisions in this repository. They are not automatically registered as callable runtime subagents unless the surrounding agent tooling explicitly supports and configures them.

- **BackendAgent:** Expert in FastAPI, SQLAlchemy async, repository/service patterns, and backend orchestration.
- **FrontendAgent:** Specialist in React 18, TanStack Query, TypeScript hygiene, and frontend architecture cleanup.
- **MobileAgent:** Focused on React Native parity, navigation, and API-aligned mobile UX.
- **ForecastAgent:** Handles forecasting logic, forecast accuracy, and EOD analysis.
- **DocsAgent:** Keeps AGENTS.md, README, and implementation-facing docs synchronized with schema and architecture changes.
- **DatabaseAgent:** Expert in database design, tenant scoping, ORM patterns, and query structure.
- **OperationsAgent:** Expert in SMB restaurant operations, workflows, ordering and purchasing practices, inventory replenishment, and practical day-to-day operator constraints.

## 1. Repository Overview

```text
prepiq/
├── AGENTS.md                 # This orientation file for agents
├── README.md                 # Product-level overview & quickstart
├── main.py                   # FastAPI entrypoint
├── app/                      # Backend application modules
├── frontend/                 # React web client
├── mobile/                   # React Native mobile client
├── tests/                    # Automated backend test suites
├── scripts/                  # Tooling & seed scripts
├── requirements.txt          # Pinned backend runtime dependencies
├── requirements-test.txt     # Runtime plus backend test dependencies
├── requirements-dev.txt      # Tests plus local formatting/lint tools
├── requirements-lock.txt     # Resolved Python dependency constraints
├── package.json              # Repo-level tooling (if any)
└── .github/copilot-instructions.md  # Additional guidance for AI agents
```

### Core Technologies

- **Backend**: FastAPI (async), SQLAlchemy 2.0 async ORM, aiomysql, APScheduler, JWT auth.
- **Web Frontend**: React 18, React Router, TanStack Query, Zustand, PrepIQ operations console (React Aria/CSS Modules), controlled forms with selected Yup validation, charting libraries.
- **Mobile**: React Native with React Native Paper, React Navigation, shared REST API clients.
- **Testing**: Pytest for backend, React Testing Library/Jest for web, Playwright for E2E, mobile tests still limited.

---

## 2. Backend Architecture (`app/`)

### 2.1 Application Bootstrap

- **Entry**: `main.py` initializes the FastAPI app, loads environment variables (`dotenv.load_dotenv()`), configures logging, CORS, and installs the `AuthExtractionMiddleware`.
- **Routers**: All REST endpoints live under `app/api/v1/*_routes.py` and are included with prefix `/api/v1`.
- **WebSockets**: Native order/team HTTP source and the unused socket manager are retired; the v1 app has no registered websocket surface.
- **Scheduler**: During the FastAPI lifespan, an `AsyncIOScheduler` schedules `app.services.eod.runner.run_eod_jobs` every 60 minutes to evaluate End-of-Day tasks.

### 2.2 Request Flow & Auth

- Incoming requests pass through `app/core/middleware.AuthExtractionMiddleware`, which decodes the Bearer JWT, extracts tenant (`restaurant_id`), role, user details, and populates `request.state`.
- Route dependencies defined in `app/api/dependencies.py`:
  - `get_current_user()` returns a `CurrentUser` context object from the JWT.
  - `check_permissions([...])` ensures the current role has necessary permissions by joining `RolePermission`/`Permission` tables.
  - `build_service(ServiceClass)` resolves services with dependencies: async DB session, `restaurant_id`, `subscription_tier`, `employee_id`.

### 2.3 Data Layer & Repositories

- **Domain migration plan**: `docs/BACKEND_DOMAIN_PLAN.md` defines domain owners and records implemented stages; `docs/BACKEND_DOMAIN_OWNERSHIP.csv` maps current modules. Use the implementation records and ownership CSV to distinguish current paths from the original historical audit. Preserve the request/service/repository layers and current client contracts during extraction.
- **Session**: `app/db/session.py` configures an async SQLAlchemy engine (`mysql+aiomysql://`) and exposes `AsyncSessionLocal`. The `get_db` dependency manages commit/rollback and session closing.
- **Models**: Under `app/db/models`, each ORM class includes a `restaurant_id` column to enforce multi-tenancy.
- **ORM Modules**: Tables are defined in `app/db/models/*_orm.py`. File names follow the domain plus `_orm` suffix (for example, `inventory_orm.py`) to keep persistence classes distinct from DTOs and services.
- **Repositories**: Classes extend `app/repositories/base_repository.BaseRepository`. Each repository is instantiated with `(db, restaurant_id)` to scope queries. Override `pk_field` for non-standard primary keys.
- **Services**: Reside in `app/services/`, encapsulating business logic. Migrated operations live under domain packages (`catalog`, `purchasing`, `inventory`, `prep`, `sales`, `integrations`, `forecasting`, `replenishment`, `eod`). The root inventory, reorder and EOD services are retired; see `docs/BACKEND_DOMAIN_PLAN.md` for implemented stages and remaining work. Services are constructed via dependency injection (`build_service`) and call repositories. Repositories and DTOs now use matching domain packages. Decorators in `app/utils/logger_helpers.py` (`@log_route`, `@log_method`) add structured logging.
- **Purchasing**: `app/services/purchasing/` owns orders, supplier management, receipt coordination, response serialization and notes. `PurchaseOrderReceivingService` calls `InventoryReceiptService` with normalized physical inputs. Mutations use savepoints; the caller owns the final commit. EOD and suggestion adapters share `PurchaseOrderService` draft creation.
- **Inventory**: `app/services/inventory/` contains query, adjustment/count, discrepancy, receipt, waste, consumption, deduction and statistics owners. Stock routes inject focused services. `InventoryProductionService` receives normalized prepared-stock output; `/prep/waste-logs` routes inject inventory waste directly. Inventory expiry is owned by `InventoryExpiryService`; forecast/replenishment views and suggestions live in `app/services/replenishment/`. See `docs/INVENTORY_RECEIVING_REFACTOR.md` for remaining coupling.

Identity owners live under `app/services/identity/`; restaurant policy and contact/hours owners live under `app/services/restaurant/`. Role sync/delete and configuration writes use savepoints with current tenant/row locks; repositories flush and the request commits. Activity reads use `platform/ActivityQueryService`, and EOD diagnostics use `eod/EODDiagnosticsService`. Root Admin, Settings and Auth service modules are retired. See `docs/IDENTITY_RESTAURANT_REFACTOR.md`; reporting/costing is also extracted under `app/services/reporting/`; root Dashboard/Profit/Waste modules are retired. Report queries are read-only and costing policies stay distinct. See `docs/REPORTING_COSTING_REFACTOR.md`; alerts are extracted under `app/services/alerts/`: notification state, pure copy and recovery dispatch. Inventory owns linked discrepancy state; repairs use canonical sales/count operations and caller-owned commits. Root Alerts source is retired. See `docs/ALERT_STATE_RECOVERY_REFACTOR.md`. Stage 9 is implemented: domain repositories/DTOs replace the old flat paths, unused native HTTP/service/socket source and wrappers are retired, and historical notes/exports are archived. All 51 ORM mappings are retained. See `docs/BACKEND_RETIREMENT_ORGANIZATION.md`; `notes/README.md` indexes active references.

### 2.4 APIs & Schemas

- **Routes**: Each module in `app/api/v1/` focuses on a domain (inventory, sales, auth, etc.) and wires to services via FastAPI dependency injection. Route prefixes are stable adapters: a module may inject multiple focused owners from `app/services/<domain>/`. Inventory routes use stock/purchasing owners; settings and admin routes use identity, restaurant, sales, EOD and platform owners.
- **Catalog and prep**: `app/services/catalog/` owns menu/ingredient/recipe/batch definitions, graph validation, recipe expansion and file imports. Both menu and dashboard mutations use its canonical menu writer. `app/services/prep/` owns schedules, material planning and production completion; production calls inventory consumption and output receipt owners. Catalog graph changes and prep writes acquire the tenant row lock before parent/component locks, inside caller-owned transactions. Batch DTOs live in `batch_recipe_dto.py`, under `app/schemas/catalog/`; prep and inventory waste contracts have their own domain modules. See `docs/CATALOG_PREP_REFACTOR.md`.
- **Purchasing URLs**: `purchasing_routes.py` owns order/supplier/status/receiving handlers under existing `/api/v1/inventory` URLs. Stock and replenishment handlers remain in `inventory_routes.py`. Purchasing and replenishment DTOs have their own modules; routes import the inventory, purchasing and replenishment DTOs from their domain packages; old forwarding exports are retired. Web/mobile JSON contracts remain stable.
- **DTO Modules**: Pydantic models live in `app/schemas/<domain>/*_dto.py`. Keep DTO modules aligned to their domain/workflow (for example, `inventory/inventory_dto.py`), and export request/response classes that mirror the service methods (for example, `InventoryRequest`, `InventoryResponse`).
- **Validation & Errors**: Services raise `HTTPException` for user-facing errors; repositories raise domain exceptions where appropriate.

- **Sales and integrations**: `app/services/sales/` owns actual-sales imports, queries, edits, quality diagnostics, observations and canonical order ingestion. `app/services/integrations/` owns POS connection/mapping/sync/webhook workflows; transport remains in `app/integrations/`. Root dashboard/settings/admin/sales-forecast services have no extracted write implementations. Request boundaries commit; individual imports/orders use savepoints. See `docs/SALES_INTEGRATIONS_REFACTOR.md`.

### 2.5 Background Processing & Realtime

- **End-of-Day Runner**: `app/services/eod/runner.py` walks active restaurants, evaluates time zone & operating hours, and retries `EODService.finalize_end_of_day_summary()` by business date. A tenant planning lock serializes runs and committed movement identities prevent duplicate deductions; this is retry-safe orchestration, not an exactly-once delivery promise. Keeps `last_eod_run_date` in sync. `EODQueryService` serves summaries separately; manual background jobs own their sessions. See `docs/EOD_REFACTOR.md` for explicit checkpoints and recovery contracts.
- **Retained history**: Order, shift, clock, device, payment and terminal ORM mappings remain for existing reports, auth compatibility and historical rows. Their tables do not imply an active native POS/workforce API.

### 2.6 Logging & Monitoring

- Central logger defined in `app/core/logging.py` writes to console and rotating file `logs/app.log`.
- Use `@log_route()` on API handlers and `@log_method()` on service methods for consistent telemetry. Favor `logger.info`/`logger.warning` with structured context.

### 2.7 Integrations & Utilities

- External integrations (e.g., weather) live under `app/integrations/`.
- Shared utilities (security helpers, conversions, metrics) live in `app/utils/`.
- Machine learning/forecast logic is inside `app/services/forecasting/pipeline.py` and related repositories/services. `ForecastingEngine` uses the calendar_v1 feature schema, observable-outcome scoring and frozen forecast snapshots. BasicForecastService delegates to that canonical pipeline. Feature/strategy calculations, training, scoring, persistence, snapshots and query operations have focused forecasting owners. Inventory statistics uses SalesMaterialUsageService and shared catalog material expansion without importing predictor setup. Shared recipe expansion and `PrepPlanningService` produce date-aware net material demand; reorder projections use FEFO lots and confirmed inbound. See `notes/reorder-engine-guide.md` for quantity contracts and policy formulas.

### 2.8 Testing & Scripts

- **Tests**: `tests/` folder mirrors service/repository layers (e.g., `tests/forecasting_engine/`). Run via `pytest` (see `pytest.ini`).
- **Scripts**: `scripts/` contains helpers like database seeders (`seed_restaurant_2.py`).
- **Coverage**: HTML reports stored in `/htmlcov/` after running coverage-enabled pytest commands.

---

## 3. Web Frontend (`frontend/`)

### 3.1 Stack & Tooling

- React 18 with functional components and hooks.
- Routing via `react-router-dom` (`frontend/src/routes/AppRoutes.{tsx,jsx}`).
- State/data fetching: TanStack Query for API caching; Zustand for localized global state; React Context for auth and theme state.
- UI: All registered web pages use React Aria, PrepIQ-owned components, CSS Modules, Lucide and TanStack Table. MUI, Emotion, Material React Table, Tailwind and obsolete wrappers/types are retired.
- Theming: UI tokens live in `frontend/src/ui/tokens.css`; there is no legacy MUI adapter. Dark is the fallback; explicit light/dark/system preferences are preserved.
- Build/test scripts: `npm start`, `npm run build`, `npm test`. E2E via Playwright (`npx playwright test`).

### 3.2 Application Shell

- `App.tsx` decides between auth routes and the authenticated shell (`Layout`).
- **Layout**: `frontend/src/components/Layout.tsx` manages the shell. Typed navigation lives beside AppRoutes. Duplicate JS entry/theme/hook files and unreachable native/admin client source are retired; see `docs/CLIENT_CLEANUP.md`.
- **Contexts**:
  - `AuthContext` handles user session and logout flow.
  - Browser session persistence and request identity are owned by `api/session.ts`; account changes cancel/clear queries and reset local page state. Login no longer invokes retired device/POS registration endpoints.
- **Global UI Utilities**: shared components such as snackbars, cards, and layout wrappers live under `frontend/src/components/`.

### 3.3 Feature Modules & Tiering

- Pages under `frontend/src/pages/` generally mirror backend domains.
- Navigation uses basic/full; `utils/subscriptionTier.ts` translates supported pro/master legacy values and rejects unknown tiers. Retired native POS/team surfaces are removed.
- Runtime tier handling should normalize legacy `pro` and `master` values to `full`. For new work, reason in terms of `basic` and `full` unless the task explicitly concerns legacy compatibility or data migration.

### 3.4 Data Access Layer

- REST clients live in `frontend/src/api/`, with an Axios instance adding JWT authorization headers.
- Feature-specific API wrappers encapsulate endpoint calls.
- Hooks compose TanStack Query calls and handle caching/invalidation.
- Shared interfaces live in `frontend/src/interfaces/` and should stay aligned with backend DTOs.

### 3.5 Hooks Organization (IMPORTANT)

- **Every page with complex data fetching or state management should have a dedicated hooks file** in a `hooks/` folder colocated with the page.
- Hooks file naming: `use<PageName>.ts` (e.g., `useIntegrationSettings.ts`, `useAccountSettings.ts`, `useDashboard.ts`).
- The hook should encapsulate:
  - All `useQuery` and `useMutation` calls (TanStack Query)
  - Snackbar/notification state
  - Handler functions for user actions
  - Computed/derived state
- The page component should only handle:
  - Local UI state (dialogs open/closed, form inputs)
  - JSX rendering
  - Importing and using the hook
- This keeps page components clean and focused on presentation while hooks handle data logic.
- Example structure:

  ```text
  pages/settings/
  ├── IntegrationSettings.tsx    # UI component (~400 lines)
  ├── hooks/
  │   └── useIntegrationSettings.ts  # Data/logic hook (~250 lines)
  ```

### 3.6 Forms & Components

- Web forms use controlled React state and workflow hooks; tenant forms also use Yup validation. Formik is not a web dependency.
- New and migrated components use `frontend/src/ui/`, semantic CSS variables and CSS Modules. Keep MUI types, `sx` and direct color literals out of that graph.
- Every Basic/Full page uses the same foundation. See `docs/WEB_UI_REDESIGN.md` and `docs/WEB_UI_INVENTORY.csv` for the migration and validation record.
- Charts live in feature-specific pages and chart folders.

### 3.7 Testing & Quality

- Unit tests use React Testing Library.
- E2E/regression tests use Playwright.
- Frontend modernization and design-system cleanup are active architecture concerns, so major UI work should keep reuse, page-shell consistency, and component extraction in mind.

---

## 4. Mobile App (`mobile/`)

### 4.1 Stack

- Expo SDK 58 with React Native 0.88, React 19.3 and TypeScript 6. Use Node 24 LTS (24.3+) as selected by `mobile/.nvmrc` and CI.
- Native controls use PrepIQ adapters over React Native Paper, with coordinated graphite/amber semantic tokens and dark/light/system appearance.
- Navigation defined in `mobile/src/navigation/` (React Navigation stack/tab config).
- API clients in `mobile/src/api/` mirror the web Axios wrappers.

### 4.2 Structure

```text
mobile/src/
├── App.tsx                    # Entry point registering providers & navigation
├── theme.ts                   # Light/dark Paper and navigation themes
├── api/                       # Authenticated transport and domain API adapters
├── components/                # AppLayout, Sidebar and DateSelector
├── contexts/                  # AuthContext and ThemeContext
├── hooks/                     # Shared domain queries and mutations
├── interfaces/                # API and screen contracts
├── navigation/                # Root navigator, route policy and sidebar definitions
├── pages/                     # Domain screens and colocated workflow hooks
└── utils/                     # Shared primitives such as tier normalization
```

- Screens are organized by domain (`dashboard`, `sales`, `admin`, etc.), with basic-tier subcomponents under `pages/*/components/`.
- `sidebarData.ts` defines navigation and tier structure analogous to the web sidebar.
- Mobile should stay aligned to the same API contracts and overall product direction as the web app, but should not mechanically copy web UI patterns that do not fit mobile interaction.

### 4.3 Testing & Build

- Mobile uses Node built-in regression tests (`npm test`) against production TypeScript with native/HTTP boundaries replaced; TypeScript and production iOS/Android exports validate the full source graph.
- The project targets parity with the web in functionality, with adaptations for mobile UX.

---

## 5. Shared Services & Workflows

### 5.1 API Contract

- REST endpoints under `/api/v1/` power both web and mobile clients.
- Changes to backend schemas should be reflected in both `frontend/src/interfaces/` and `mobile/src/interfaces/` unless the task explicitly requires a staged rollout.
- Authentication tokens are stored in browser `localStorage` on web today; mobile storage handling may evolve separately.

### 5.2 Multi-Tenancy

- `restaurant_id` is mandatory for all queries. Repositories/services should never return or mutate data outside the current tenant.
- Background jobs (EOD) iterate per restaurant; watch for time zone and hours-of-operation edge cases.

### 5.3 Logging & Telemetry

- Favor the shared logging decorators on backend routes/services.
- Frontend should funnel critical alerts through `GlobalSnackbar` and the Alerts Feed.
- EOD and forecasting services emit telemetry in stdout/log files—useful when debugging scheduling or forecast accuracy.

### 5.4 Testing Strategy

- Backend: Pytest suite with fixtures for database interactions; run `pytest tests/` before backend PRs.
- Frontend: Run `npm test` for unit tests and start adding Playwright coverage for key flows (login, dashboard, inventory).
- Mobile: Run `npm test` and `npm run typecheck`; validate production iOS/Android exports. Device UI interaction still needs manual QA.

---

## 6. Development Workflow

1. **Environment Setup**
   - Backend: `python -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt`.
   - Web: select Node 24 with `frontend/.nvmrc`, then `cd frontend && npm ci --legacy-peer-deps`.
   - Mobile: Select Node 24 (24.3+), then run `npm ci --legacy-peer-deps --no-audit --no-fund` inside `mobile/`. Keep SDK-aware packages aligned with `expo install`; see `docs/MOBILE_ARCHITECTURE.md`.

2. **Running Services**
   - Backend: `uvicorn main:app --reload --host 0.0.0.0 --port 8000` (task available in VS Code).
   - Web frontend: `cd frontend && npm start` (CRA dev server on port 3000).
   - Mobile: `cd mobile && npm start -- --go --clear` with a matching SDK 58 Expo Go client. Restart old Metro processes after SDK updates.

3. **Database**
   - Configure `.env` with MySQL credentials. For local dev, seed using scripts in `scripts/`.
   - Ensure migrations (if added later) keep tenant isolation intact.

4. **Coding Standards**

- Backend: Use async SQLAlchemy sessions, respect repository/service boundaries, and include `restaurant_id` everywhere.
- Frontend: Keep data logic in hooks, shared contracts in `frontend/src/interfaces/`, and avoid adding new UI inconsistency while design-system cleanup is in progress.
- Mobile: Maintain parity with web features where appropriate, respect mobile interaction patterns, and keep types aligned with backend schemas.

1. **Branching & Testing**
   - Create feature branches, run relevant test suites (pytest / `npm test`), and lint before opening PRs.
   - For major UI refactors, attach screenshots or structured Storybook references.

---

---

## 8. Quick Reference

| Area               | Location                               | Notes                                                                |
| :----------------- | :------------------------------------- | :------------------------------------------------------------------- |
| FastAPI entry      | `main.py`                              | Registers middleware, routers, scheduler                             |
| Auth middleware    | `app/core/middleware.py`               | Extracts JWT, populates `request.state`                              |
| Services & repos   | `app/services/`, `app/repositories/`   | Always inject via `build_service`; enforce `restaurant_id` scope     |
| Forecasting engine | `app/services/forecasting/pipeline.py` | Calendar features, frozen run snapshots, observable-outcome accuracy |
| EOD automation     | `app/services/eod/runner.py`           | Runs hourly via APScheduler                                          |
| Web layout         | `frontend/src/components/Layout.tsx`   | Typed header/sidebar shell                                           |
| Tier navigation    | `frontend/src/routes/sidebarData.ts`   | Typed basic/full navigation                                          |
| Web API client     | `frontend/src/api/index.ts`            | Axios instance with auth interceptor                                 |
| Mobile entry       | `mobile/src/App.tsx`                   | Configures providers, navigation                                     |
| Mobile theme       | `mobile/src/theme.ts`                  | Light/dark palettes aligned with web                                 |

---

_Keep this file updated as architecture evolves. Use `.github/copilot-instructions.md` as the sharper implementation-rules document; use this file for broader repo context that should not conflict with those rules._

Rolling demos: `app/demo/` is opt-in synthetic tenant tooling, outside customer domain processing. `docs/ROLLING_DEMO.md` describes private enrollment, startup/hourly/midnight refresh and canonical forecasting/EOD composition. Never reset an unregistered restaurant or expose the local credential registry.
