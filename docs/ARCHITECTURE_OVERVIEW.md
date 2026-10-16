# Architecture Overview

## Purpose

PrepIQ is a multi-tenant restaurant operations platform built as a monorepo with three primary application surfaces:

- FastAPI backend in `app/`
- React web client in `frontend/`
- React Native mobile client in `mobile/`

The backend is the system of record for tenant-scoped restaurant data, operational workflows, and integrations. The web and mobile clients consume the same backend contracts and should remain aligned to the same DTOs and business rules.

## Monorepo Structure

```text
prepiq/
├── app/                  # FastAPI backend
├── frontend/             # React web client
├── mobile/               # React Native mobile client
├── tests/                # Backend and e2e tests
├── scripts/              # Migrations, backfills, seed helpers
├── docs/                 # Technical documentation
├── AGENTS.md             # High-level repo orientation
└── .github/copilot-instructions.md
```

## Backend Request Flow

The default backend flow is:

```text
route -> dependency -> service -> repository -> ORM model -> database
```

The main implementation points are:

- `main.py` registers middleware, supported HTTP routers, and the hourly EOD scheduler.
- `app/api/v1/*_routes.py` exposes domain endpoints.
- `app/api/dependencies.py` builds tenant-aware services.
- `app/services/<domain>/*_service.py` contains business logic and orchestration.
- `app/repositories/<domain>/*_repo.py` contains tenant-scoped persistence logic.
- `app/db/models/*_orm.py` defines ORM models.

## Tenant Model

PrepIQ is tenant-scoped by restaurant.

- `restaurant_id` is a required part of normal application data access.
- `CurrentUser` is built from the JWT in `app/api/dependencies.py` and carries `restaurant_id`, `subscription_tier`, and `employee_id`.
- Repositories should inherit from `BaseRepository` and receive `db` plus `restaurant_id` in the constructor.
- Normal application queries should not bypass tenant filtering.

This is the most important architecture constraint in the backend.

## Authentication And Context

Authentication is JWT-based.

- The auth middleware and dependencies decode the token and populate user context.
- Backend services are usually built through `build_service(...)`, which injects:
  - `db`
  - `restaurant_id`
  - `subscription_tier`
  - `employee_id`
- Frontend stores auth context and token in local storage.
- Mobile mirrors the same backend auth and tier-aware access patterns.

## Core Backend Domains

The current backend is organized around these major operational domains:

- Authentication and user context
- Dashboard and restaurant overview
- Sales and forecasting
- Menu, recipes, and ingredients
- Inventory, suppliers, and purchase orders
- Prep schedules and waste logging
- Alerts and diagnostics
- Admin and tenant configuration
- External POS integration and canonical sales ingestion
- End-of-day orchestration and forecasting pipelines

## Current Service Layer

The current service layer includes:

- `AuthService`
- `DashboardQueryService`, `QuickAnalyticsService`, `LiveOperationsQueryService` (`reporting/`)
- `ForecastQueryService`
- `MenuService`
- Focused inventory, purchasing and replenishment owners
- `PurchaseOrderService` (`app/services/purchasing/order_service.py`)
- `InventoryStatsService`
- `PrepScheduleService`, `PrepPlanningService`, `PrepProductionService`
- `SalesAnalyticsService`, `ProfitAnalyticsService` (`reporting/`)
- `WasteAnalyticsService` and explicit costing policies (`reporting/`)
- `AlertStateService`, `AlertRecoveryService` (`alerts/`); inventory owns linked discrepancy state
- `AccountService`, `UserAdministrationService`, `RoleAdministrationService` (`identity/`)
- `RestaurantSettingsService`, `RestaurantProfileService` (`restaurant/`)
- `ActivityQueryService` (`platform/`) and `EODDiagnosticsService` (`eod/`)
- `EODService`
- `ForecastingEngine`
- `BasicForecastService`
- `ReorderForecastEngine`
- `OrderIngestionService`, `SalesMutationService` (`sales/`)
- POS connection/mapping/sync/webhook owners (`integrations/`)

## Runtime Composition

`main.py` composes the application with:

- FastAPI app creation
- CORS configuration
- auth extraction middleware
- router registration under `/api/v1`
- `AsyncIOScheduler` startup for EOD execution

## Scheduler And Background Processing

The backend includes scheduled end-of-day orchestration via APScheduler.

- `run_eod_jobs` is registered during application lifespan.
- Restaurants carry operating context such as timezone and EOD behavior in the `restaurants` table.
- Forecast freshness and purchase-order suggestion behavior now depend on explicit forecast state rather than silent fallback alone.

## Web Architecture

The web app is React-based and uses:

- React Router for page routing
- protected routes and tier-gated routes
- shared interfaces under `frontend/src/interfaces/`
- feature pages under `frontend/src/pages/`
- colocated hooks for non-trivial page logic

The main route groups include:

- Dashboard
- Sales
- Menu
- Inventory
- Prep
- Analytics
- Admin
- Settings

## Mobile Architecture

The mobile app is React Native-based and uses:

- React Native Paper
- navigation defined under `mobile/src/navigation/`
- a tier-aware sidebar model similar to the web app
- shared domain interfaces and API clients under `mobile/src/`

The current mobile navigation normalizes product access into `basic` and `full` experiences.

## Integrations

Current integration surfaces include:

- Square external POS support
- provider abstraction for future POS integrations
- weather and forecast-supporting operational data

## Retired surfaces and retained persistence

Native orders, workforce/team and cross-tenant bulk-permission HTTP source is retired after its active consumers were separated. The old root services, socket manager, unsupported provider adapters and unused repository wrappers are removed. Active sales ingestion, identity administration, device registration compatibility and report reads use their domain owners.

Historical ORM mappings and database rows remain intact. Reports still read order, shift and clock data where their public contract requires it. Device/payment/terminal tables are persistence history, not evidence of mounted native POS endpoints. See [the retirement record](BACKEND_RETIREMENT_ORGANIZATION.md).

Repositories and DTOs now mirror the service domains. Small shared serialization, unit and tier primitives live under `app/utils/`; `BaseRepository` remains at the repository root. No compatibility files forward imports through the retired paths.

## Documentation Boundaries

This document is the top-level architecture map. More detailed behavior belongs in the focused docs:

- `DATA_MODEL.md`
- `SERVICES_INDEX.md`
- `API_SURFACES.md`
- `FEATURE_TIERS.md`
- `FORECASTING_SYSTEM.md`
- `INVENTORY_DEDUCTION_AND_PO.md`
