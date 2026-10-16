# Backend refactor audit and proposed structure

Reviewed October 10, 2026 on `refactor/backend-services` at `f2c35d3`, before implementation changes. This is a proposal based on the current checkout, not a description of a completed refactor.

Follow-up: stage 8 identity/restaurant configuration is also implemented; see [IDENTITY_RESTAURANT_REFACTOR.md](IDENTITY_RESTAURANT_REFACTOR.md). Reporting/costing is also implemented; see [REPORTING_COSTING_REFACTOR.md](REPORTING_COSTING_REFACTOR.md). Alert state/recovery is also implemented; see [ALERT_STATE_RECOVERY_REFACTOR.md](ALERT_STATE_RECOVERY_REFACTOR.md). Stage 9 retirement/organization is also implemented; see [BACKEND_RETIREMENT_ORGANIZATION.md](BACKEND_RETIREMENT_ORGANIZATION.md). Stages 2–7 (purchasing, inventory/receiving, catalog/prep, sales/integrations, forecasting, replenishment and EOD) are implemented; see [REPLENISHMENT_REFACTOR.md](REPLENISHMENT_REFACTOR.md) and [EOD_REFACTOR.md](EOD_REFACTOR.md); see [PURCHASING_REFACTOR.md](PURCHASING_REFACTOR.md) and [INVENTORY_RECEIVING_REFACTOR.md](INVENTORY_RECEIVING_REFACTOR.md). See [CATALOG_PREP_REFACTOR.md](CATALOG_PREP_REFACTOR.md) for the catalog/prep split. The refined ownership and migration sequence are in [BACKEND_DOMAIN_PLAN.md](BACKEND_DOMAIN_PLAN.md), with all current Python modules mapped in [BACKEND_DOMAIN_OWNERSHIP.csv](BACKEND_DOMAIN_OWNERSHIP.csv). The findings, counts, and catalog below remain the original pre-extraction snapshot; links for moved modules point to their current locations.

## Scope and evidence

The structural inventory covers all 211 Python files in `app/` (34,402 lines), including declarations, imports, large functions, persistence calls, and repository conventions. Detailed tracing focused on registered routes, service construction, inventory/purchasing, forecasting/replenishment, prep, EOD, POS ingestion, and shared helpers. All 17 files in `notes/` were inventoried. Markdown claims and cross-references were compared with current code; SQL snapshots were inspected for structure, not their exported data; benchmark JSON was inspected for its format and role.

This is an architecture review, not an exhaustive proof of every method's behavior. Static import searches do not prove a module is unused: model registration is dynamic, SQLAlchemy relationships use strings, and external scripts may rely on imports.

Local baseline: `.venv/bin/python -m pytest tests/ -q -ra -m 'not mysql'` produced **345 passed, 11 skipped, 5 deselected, 200 warnings** in 8.33 seconds. The five deselected cases require a disposable MySQL schema. Skips include old Basic forecasting tests and an order context-manager mock test. Warnings include Pydantic deprecations and unawaited AsyncMock calls. Passing tests establish a useful baseline, but these gaps need attention before claiming complete behavioral coverage.

## What to keep

Keep the FastAPI application, async SQLAlchemy, tenant-scoped repositories, REST contracts, Basic/Full normalization, and shared web/mobile API. The existing layered request flow makes sense:

```text
route -> dependency -> workflow service -> repository -> database
```

Several important responsibilities already have useful owners: `RecipeUsageExpander` for recipe quantities, `InventoryConsumption` for actual FEFO allocation, `PrepPlanningService` for net material planning, `pack_order` for deliverable pack quantities, and forecast snapshots for reproducible recovery. Improve their boundaries rather than replacing their rules during a structural refactor.

Keep the backend as one application with explicit domain boundaries.

## Main findings and decisions

### 1. Split services by business ownership

`InventoryService` has 72 methods and 3,132 lines. Its constructor creates 18 repository/service instances, including a duplicate `inventory_repo` assignment and two usage-log repository instances. Its responsibilities span purchasing, receiving, suppliers, stock, discrepancies, forecasting recovery, and replenishment.

The problem also appears in `DashboardService` (1,192 lines), `SalesForecastService` (1,077), `PrepService` (899), `EODService` (1,320), and `ForecastingEngine` (1,998). Line counts are indicators; the reason to split is that unrelated business changes require editing the same class.

**Decision:** organize service modules by domain and cohesive workflow. A frontend page may use several services, and several pages may use the same service. A dashboard should aggregate results; menu mutations and sales importing should have their own owners.

### 2. Consolidate real duplication while preserving differences

Confirmed repetition includes:

- Purchase-order list/detail serialization and stale-delivery messaging in `inventory_service.py:229` and `:272`.
- Purchase-order item construction at `:207` and `:529`, and repeated order-total rebuilding around `:542`, `:561`, and `:617`.
- Nearly identical activity-log serialization/error handling in admin, alerts, dashboard, sales, and settings services. Auth has a related version that supplies tenant/employee context explicitly.
- Forecast metadata fallback logic in inventory and sales. Inventory additionally understands frozen snapshots, so merging these methods blindly would discard behavior.
- Duplicate integer/float coercion in inventory discrepancy reads and deduction writes. Their date coercers have different contracts: one serializes a date; the other parses one.
- Menu-item mutations in dashboard and menu services; employee mutations in admin and team services. The workflows and contracts differ, so first establish one owner and preserve adapters.

**Decision:** give each shared rule a named owner. Use `purchasing/serialization.py`, `forecasting/snapshot_reader.py`, or an activity recorder where appropriate. Keep cross-domain physical unit conversion shared. Avoid a root `helpers.py` and avoid merging similar-looking calculations with different meanings.

Recipe costing particularly needs a separate behavior review: sales currently uses supplier costs and skips prepared components; profitability builds latest-PO-cost queries. This is inconsistent ownership, but not evidence that the two cost definitions are interchangeable. Choose the costing policy before consolidating their results.

### 3. Preserve transaction boundaries explicitly

`get_db` commits/rolls back at request completion. Several repositories also commit: sales, role permissions, permissions, restaurants, and menu-item batch usage. Services mix `begin()`, `begin_nested()`, and explicit commits. A repository commit can persist changes from the entire session, including unrelated writes a caller expected to roll back.

EOD commits deliberately between stages to retain retry progress. Treating all these commits as redundant would change the recovery contract.

**Decision:** normal repositories retrieve, add, update, delete, and flush; the workflow boundary controls persistence. Request workflows use the existing session lifecycle and savepoints where needed. EOD/background jobs retain explicit stage commit ownership. Audit each caller before removing a repository commit; do not mechanically remove every commit or wrap every service in a new `begin()` after authentication queries have already started a transaction.

Receiving must keep PO quantities, lots, aggregate stock, and delivered status consistent. Production must keep input consumption, output creation, and completion consistent. Preserve locks, durable movement identities, and repeat-run behavior when extracting these workflows.

### 4. Make dependency direction visible

The reorder helpers receive the entire `ReorderForecastEngine` and call many private methods or reach through it to repositories. Their engine imports are guarded by `TYPE_CHECKING`; those imports themselves are not runtime cycles. The design coupling is the large host object they require.

`InventoryStatsService` constructs the forecasting engine to derive historical ingredient usage. That calculation should use recipe expansion and sales observations directly, without depending on the whole model-training pipeline.

Deduction code imports `AlertsService`, while alerts build `InventoryService`. Alert recovery therefore reaches back into the same domain that produces alerts.

**Decision:** calculators accept explicit inputs; data-loading collaborators accept the few repositories they need. Separate alert recording/listing from recovery workflows. Use the existing dependency factory as a composition point. Add a small protocol only where there is a useful boundary, such as model prediction or POS ingestion; do not create an abstract interface for every class.

### 5. Move persistence queries to the persistence layer

Inventory movement reporting, profitability, forecast persistence/scoring, prep waste reads, and material planning contain direct SQL/session execution. The registered POS mapping routes build repositories and commit themselves.

**Decision:** extract named tenant-scoped read queries and persistence operations into repositories. Business decisions and report calculations remain in services. A complex report query may join multiple tables; it does not need to be forced into generic CRUD calls. This gives tenant filtering and query performance a reviewable home.

### 6. Keep contracts stable while cleaning their organization

`inventory_dto.py` mixes 50 classes covering stock, purchasing, replenishment explanations, and suppliers. `pos_dto.py` mixes external sync/mappings with device, payments, cash drawer, and terminal contracts. Pydantic style also varies; POS still has class-based `Config` declarations and several callers use deprecated `.dict()`/`.from_orm()` methods.

**Decision:** split large DTO modules along the same domain boundaries when their services move. Re-export names temporarily where required. Preserve URLs, JSON field names, validation, and status codes during extraction. Do Pydantic modernization as a focused follow-up with response validation. Shared contract changes still require reviewing web and mobile types.

### 7. Separate correctness fixes from structural work

The audit found concrete issues that deserve focused fixes and meaningful regressions:

- `pos_mappings_routes.py:42` and its peers subscript `CurrentUser` and call `.get()`, but `dependencies.py:19` defines a plain object with attributes. These registered endpoints have a user-context mismatch.
- `BaseRepository.update` retrieves within the tenant but assigns every supplied field, including a possible `restaurant_id`. Tenant identity must be immutable through normal updates. Review repository overrides and inbound DTOs; this observation is not a claim that every endpoint exposes that field.
- `RestaurantRepository.get_all_restaurants` performs a cross-tenant query, and its permission updater accepts an arbitrary tenant ID. Cross-tenant maintenance and webhook merchant resolution need explicit infrastructure boundaries separate from normal tenant repositories.
- `AlertsService.fix_alert` handles legacy inventory deduction alerts by updating aggregate stock directly before resolving review flags. That path can bypass the lot reconciliation workflow. Route inventory recovery through the stock-count/adjustment owner after reproducing and defining expected behavior.
- `check_roles` accesses `current_user.role`, which `CurrentUser` does not define. No caller was found; remove the unused helper rather than expanding role infrastructure to support it.

Do not obscure these behavioral decisions in a commit described only as moving files.

## Proposed service structure

Keep the current layer roots. Add domain packages within `services/`; group repositories/routes/schemas only as a domain is extracted and the grouping improves navigation. Small cohesive services can remain single modules until there is a reason to split them.

```text
app/
├── api/
│   ├── dependencies.py             # Builds request-scoped collaborators
│   └── v1/                         # Existing URLs; thin route handlers
├── services/
│   ├── inventory/
│   │   ├── query_service.py        # Stock, lots, movement/adjustment history
│   │   ├── adjustment_service.py   # Manual adjustments and physical counts
│   │   ├── receipt_service.py      # Physical lot and stock additions
│   │   ├── consumption_service.py  # Existing canonical FEFO consumption
│   │   ├── discrepancy_service.py  # Review and resolution workflows
│   │   └── statistics_service.py   # Daily usage and usable-stock inputs
│   ├── purchasing/
│   │   ├── order_service.py        # Drafts, items, totals, status transitions
│   │   ├── receiving_service.py    # PO receipt coordination using inventory
│   │   ├── supplier_service.py     # Supplier records and ingredient mappings
│   │   └── serialization.py        # Consistent purchase-order responses
│   ├── replenishment/
│   │   ├── suggestion_service.py   # Shared EOD/on-demand suggestion assembly
│   │   ├── engine.py               # Decision orchestration
│   │   ├── context.py              # Demand, lots, inbound, supplier cadence
│   │   ├── policies.py             # Existing quantity policy calculations
│   │   ├── packs.py                # Existing pack contract
│   │   └── explanations.py         # Decision-to-response explanations
│   ├── forecasting/
│   │   ├── pipeline.py             # Canonical run coordination
│   │   ├── strategies.py           # Zero, baseline, intermittent, GBM choice
│   │   ├── features.py             # One training/inference feature contract
│   │   ├── accuracy_service.py     # Observable-outcome scoring
│   │   ├── snapshot_reader.py      # Cached runs, freshness, metadata
│   │   └── model_store.py          # Existing model-path/load/save behavior
│   ├── catalog/
│   │   ├── menu_service.py         # Menu items and recipe links
│   │   ├── ingredient_service.py   # Ingredient definitions
│   │   ├── recipe_service.py       # Recipe definitions and graph validation
│   │   ├── batch_recipe_service.py # Prepared-output definitions
│   │   └── recipe_usage.py         # Shared expansion of those definitions
│   ├── prep/
│   │   ├── schedule_service.py
│   │   ├── production_service.py   # Atomic input consumption/output creation
│   │   ├── planning_service.py     # Existing net material planning
│   │   └── waste_service.py
│   ├── sales/
│   │   ├── import_service.py       # CSV/manual imports and conflict policy
│   │   ├── query_service.py        # Explorer, patterns, exports
│   │   └── ingestion_service.py    # Shared external order/sales ingestion
│   ├── analytics/                  # Profit/waste reporting and costing policy
│   ├── eod/                        # Stage orchestration, ledgers, summaries
│   ├── pos/                        # Connection, sync, mapping orchestration
│   └── ...                         # Auth, settings, admin, alerts as needed
├── repositories/                   # Persistence, tenant scope, named queries
├── schemas/                        # Public request/response contracts
├── db/                             # Session and ORM registration/models
├── integrations/                   # Square/weather transport adapters
└── utils/                          # Only truly cross-domain primitives
```

This tree describes ownership, not a requirement to create every file at once. For example, receipt validation may stay in the receiving module until it is shared. Supplier management lives with purchasing because its mappings define prices, packs, and delivery terms; the ingredient definition remains in catalog.

The purchasing receiving service validates the PO and coordinates a physical inventory receipt. Inventory receipt code does not need to know about order drafts or forecast generation. EOD coordinates domain services and records stage outcomes; it does not grow its own separate purchase-order implementation.

Temporary compatibility modules such as `app/services/inventory_service.py` can keep explicit forwarding methods for existing callers. Use composition; avoid mixins, a base class containing all repositories, wildcard re-exports, and `__getattr__` delegation. Migrate callers and remove each adapter once it has no supported consumers. Tests that currently monkeypatch facade internals should move to the extracted owner, while API/workflow tests preserve external behavior.

## Domain-by-domain disposition

| Current area | Proposed work | Why / behavior to preserve |
| --- | --- | --- |
| Inventory service and stats | Extract the stock/purchasing/replenishment owners above; decouple historical usage from training | Stock changes become understandable without reading forecast and supplier code; preserve six-decimal quantities, FEFO, receipt identity, counts, and discrepancy handling |
| Dashboard | Keep read aggregation; move menu mutations to catalog and sales importing to sales | A screen-specific overview should consume domain operations rather than own duplicate versions |
| Sales forecast service | Separate sales reads/mutations/exports from cached forecast views; isolate costing | Actual sales and forecast recovery change for different reasons |
| Forecasting engine | Extract strategies/features/scoring/persistence/snapshot access around the canonical pipeline | One feature/date/observation contract must continue to serve Basic and Full |
| Basic forecasting engine | Reduce to the supported adapter after tracing method callers and updating legacy tests | `run()` already delegates to the canonical pipeline, but old methods remain directly tested; they are not all proven dead |
| Reorder engine and helpers | Keep policy formulas, projection, and pack contract; remove whole-engine helper dependencies; share suggestion assembly with EOD | Changing supplier context should not require the entire engine in a calculator |
| Prep service/planner | Separate definitions, scheduling, production, waste, and planning; extract nested planner steps into explicit operations as needed | Batch graph rules and stock allocation have different owners; preserve dated scheduled output and production atomicity |
| EOD service and runner | Keep staged orchestration; extract stage execution, summary formatting, suggestion persistence and cart writing | Retry recovery is a real responsibility, not accidental boilerplate |
| Menu service | Extract menu, ingredient, recipe and batch-definition responsibilities | The same definitions feed UI editing, actual consumption and forecast expansion |
| POS integration/matcher | Move from `helpers/` into a POS service package; separate connection/mapping/sync responsibilities | These are application workflows, not generic helpers; retain Square ingestion and merchant routing |
| Order service | Retain ingestion responsibilities; separate dormant UI/status/socket behavior | External POS calls it even though native routes are not mounted |
| Alerts | Keep record/query/acknowledgment; dispatch repair to domain owners | Alerts should not invent alternate stock or sales mutation rules |
| Admin/settings/auth | Keep focused operations; share activity recording; separate tenant diagnostics/user management where useful | Active admin user/role APIs remain supported even though workforce routes are dormant |
| Team/permissions maintenance | Retire dormant HTTP surfaces; assess employee/shared repository callers before pruning | Workforce scheduling is outside the current product boundary; admin employee management is active |
| Profit/waste analytics | Extract SQL reads; choose and document costing definitions before consolidation | Similar metrics can have distinct valuation semantics; mixed-unit/legacy assumptions deserve separate regressions |
| Schemas | Split oversized domain DTO files and modernize supported Pydantic usage in focused changes | Preserve JSON contracts for both clients |
| ORM models/session | Keep registration; isolate cross-tenant infrastructure access; establish one documented schema/migration authority | Relationships, historic rows and migration constraints survive Python file removal |
| Core/shared utilities | Keep logging, security, dates, units and locks; move EOD runner to the EOD background area, policy rules to replenishment, domain helpers to owners | A filename ending in `helper` does not make business behavior globally reusable |
| Integrations | Keep Square/weather; remove unused provider stubs/empty placeholders when callers are verified; move offline benchmark to tooling | Production source should describe supported capabilities, with experiments maintained outside request paths |

## Removal candidates and evidence

These are proposals, not deletions already made. Recheck references and run the relevant tests at removal time.

| Candidate | Evidence | Recommended disposition |
| --- | --- | --- |
| `app/db/init_db.py` | Imports nonexistent `engine`/`SessionLocal` from the async session module and model names not exported by the model package; no source caller found | Remove obsolete entrypoint; maintain a working disposable-schema/migration setup in scripts/tests |
| Toast/Clover provider modules | All substantial operations are stubs; no external source references found; active provider map supports Square only | Remove unused adapters; separately decide whether to retain the explicitly unsupported webhook endpoints as 501 compatibility responses |
| QuickBooks/traffic integration packages | Empty placeholder packages with no implementation | Remove placeholders; add them when there is implemented work |
| Five repository wrappers: spoilage data, traffic data, supplier preferences, recipe modifiers, batch forecast breakdown | No imports found outside their own modules in app/tests/scripts/client source | Remove unused Python wrappers after the dependency check; keep ORM/table decisions separate |
| Native orders routes | Not registered by `main.py` | Remove the dormant HTTP module after verifying consumers; retain shared ingestion/order DTOs and repositories |
| Team routes | Not registered; `TeamService` still eagerly imported in dependencies | Remove dormant route/dependency wiring first; then determine whether team-only service methods and DTOs can be removed |
| Permissions bulk-update route | Not registered; it owns a cross-tenant maintenance operation | Retire the HTTP surface; move any supported maintenance operation to an explicit script before removing its service |
| Socket manager / socket broadcasting | No websocket router is registered, but `OrderService` and tests import the manager | Remove only after decoupling ingestion; currently a dependency, not an unused file |
| Basic engine old methods | Production `run()` delegates, but old methods still have tests | Trace remaining callers, move useful expectations to canonical tests, then delete redundant implementations |
| Cash drawer/payment/device DTOs and ORM modules | Large dormant surface, but some names/models participate in auth, imports, registration or relationships | Prune individual unsupported contracts only after references are migrated; `/auth/register-device` is still registered, so device code is not wholly dormant |

Deleting a Python module does not authorize dropping its database table. Database retirement needs its own migration and historical-data decision.

## Notes and documentation cleanup

| File(s) | Finding | Proposed action |
| --- | --- | --- |
| `reorder-engine-guide.md` | Describes the canonical current planning/quantity path and is referenced by README/AGENTS | Keep; eventually move to current technical docs and update incoming links |
| `launch-signoff.md` | Current product boundary and release gates; not a claim that production validation is complete | Keep as release documentation |
| `reorder-benchmark-summary.md`, `reorder-benchmark-results.json` | Synthetic/offline evidence; guide links to both; candidate algorithm is not production | Keep together in a benchmark/report area; preserve provenance and assumptions |
| `food-waste-pipeline-audit.md` | Explicitly historical baseline that motivated later fixes; links to current guide/sign-off/results | Archive with its baseline and fix links; do not present historical defects as current defects |
| `inventory_deduction_review_restaurant_4_2026-01-22.md` | One restaurant/date investigation with old data assumptions | Archive as an incident/investigation record |
| `restaurant_basic.md`, `restaurant_pro.md`, `restaurant_master.md` | Old seed blueprints; internal POS assumptions, Pro/Master tiers, January snapshots | Archive; current repeatable dataset belongs with `scripts/demo_food_waste_dataset.py` and release gates |
| `auth_notes/AUTH_V1_IMPLEMENTATION_SUMMARY.md`, `AUTH_V1_QUICK_START.md`, `AUTH_V1_TESTING_GUIDE.md`, `auth_migrations.md` | Repeated implementation/quick-start/testing/migration narratives; some real auth behavior remains useful | Consolidate current auth behavior into `docs/AUTH_AND_TENANCY.md`; keep migration instructions beside scripts; archive historical summaries and retain useful manual test cases |
| `pos.md` | Five-line scratch note, including an obsolete service-name reminder | Delete after confirming there is no unique unfinished requirement |
| `prep_iq3_schema_updated.sql`, `schema_only.sql` | Historical schema exports; neither contains current snapshot/business-date/pack-count fields or `waste_reports` | Retire as current schema references; preserve only if there is a named historical purpose |
| `schema_with_data.sql` | About 4.8 MB of schema and exported rows, with the same stale contract | Remove from active source after deciding whether the export must be retained in a private backup; do not publish its rows into documentation |

All 17 original files are represented above. No note was deleted during this audit. Generated benchmark outputs are evidence, not architecture instructions. Migrations in `scripts/migrations/` and current ORM definitions must be reconciled/documented; do not replace a stale dump with another undocumented dump and call it authoritative.

`docs/` also needs correction: `ARCHITECTURE_OVERVIEW.md`, `SERVICES_INDEX.md`, and `INTEGRATIONS.md` still describe active websocket/internal POS services, and the services index names `InternalPOSService`/`KitchenService` absent from this checkout. The index also calls Basic a separate lighter forecasting path even though `run()` delegates. Correct these claims during documentation cleanup using `main.py`, the current service inventory, and launch boundaries as evidence.

Use `docs/` for current behavior, dated reports/archive for evidence, and scripts/migration docs for database operations. Maintain links when moving files. Historical records should be clearly marked and kept out of the default architecture reading path.

## How this applies SOLID

- **Single responsibility:** receiving owns physical receipt coordination; forecasting owns prediction. Each has a clear reason to change.
- **Open/closed:** new forecast/reorder strategies can fit a focused selection boundary without adding branches across purchasing and EOD. Extract around the current strategies; do not change their arithmetic as part of moving them.
- **Liskov substitution:** a replacement collaborator must preserve the promised quantities, dates, errors, and transaction behavior. Inheritance/mixins are not needed to split inventory.
- **Interface segregation:** a reorder calculator needs a demand/stock/policy context, not the entire engine. POS ingestion should depend on supported provider capabilities rather than unrelated terminal/payment operations.
- **Dependency inversion:** workflows receive focused collaborators; external prediction/provider details sit behind useful boundaries. Pure calculations should not reach through their caller to its private fields or session.

The practical measure is whether a contributor can understand and test a workflow locally. A hundred tiny classes with hidden dependencies would not achieve that.

## Implementation sequence and completion criteria

1. **Record baseline and correct the ownership map.** This audit is the starting point. Preserve supported API contracts and current Basic/Full boundaries. Document baseline skips; use the disposable MySQL CI tests for real locks and retry guarantees.
2. **Extract purchase-order reads and draft management first.** Remove duplicate serialization/item construction/total rebuilding. Keep a small explicit inventory compatibility adapter. This is a cohesive slice with existing inventory/receipt tests and fewer forecasting dependencies.
3. **Extract physical receipts, counts, consumption and discrepancies.** Preserve transaction and lock behavior. Add focused regressions for any identified correctness fixes, including legacy alert stock recovery and tenant-identity updates. Verify receipt/production concurrency in disposable MySQL.
4. **Extract suppliers and shared replenishment assembly.** EOD and on-demand calls share one implementation of supplier/pack/explanation assembly while retaining their different run dates, snapshot selection, persistence and automation rules.
5. **Separate dashboard/sales/catalog/prep owners.** Route existing endpoints to their owners; keep frontend pages and public contracts stable. Resolve cost-policy differences separately.
6. **Split forecasting/EOD internals.** Keep canonical date/features/snapshots and staged commits. Decouple stats from training, move Basic tests to supported behavior, remove redundant implementation only after caller migration.
7. **Prune verified dormant code and clean docs/notes.** Remove imports/wiring before their targets; preserve dynamic ORM registration and database history. Retire temporary facades once consumers have moved.
8. **Add focused architecture checks.** Reject new route-to-repository shortcuts, repository commits outside explicit infrastructure, and forbidden domain dependency directions. Use precise allowlists for existing exceptions during migration. Large function/file counts prompt review; arbitrary line-count limits do not establish good design.

Each slice is complete when its owner is explicit, callers use that owner, relevant behavior tests pass, transaction scope and tenant filtering are preserved, and the compatibility code/documentation accurately describe what remains. Separate file moves, behavioral fixes, and schema changes into reviewable changes. Run the full backend suite at integration milestones; run client checks if contracts change.

## Complete app file inventory

The following inventory gives every Python file an initial disposition. “Retain/review” means its presence alone is not grounds for deletion. Model packages dynamically import ORM files; models require a relationship/migration audit before retirement. This catalog supports navigation and does not imply every module needs a new abstraction.

| File | Lines | Initial disposition |
| --- | ---: | --- |
| [app/__init__.py](../app/__init__.py) | 1 | Retain minimal package boundary; review exports when modules move. |
| [app/api/__init__.py](../app/api/__init__.py) | 1 | Retain minimal package boundary; review exports when modules move. |
| [app/api/dependencies.py](../app/api/dependencies.py) | 188 | Retain composition point; split auth/context/factories as useful; remove dormant wiring/check_roles. |
| [app/api/v1/__init__.py](../app/api/v1/__init__.py) | 1 | Retain minimal package boundary; review exports when modules move. |
| [app/api/v1/admin_routes.py](../app/api/v1/admin_routes.py) | 144 | Retain thin supported handlers and current public contracts. |
| [app/api/v1/alert_routes.py](../app/api/v1/alert_routes.py) | 97 | Retain thin supported handlers and current public contracts. |
| [app/api/v1/auth_routes.py](../app/api/v1/auth_routes.py) | 158 | Retain thin supported handlers and current public contracts. |
| [app/api/v1/dashboard_routes.py](../app/api/v1/dashboard_routes.py) | 218 | Preserve URLs; inject catalog/sales owners for mutations/imports. |
| [app/api/v1/eod_routes.py](../app/api/v1/eod_routes.py) | 56 | Retain thin supported handlers and current public contracts. |
| [app/api/v1/inventory_routes.py](../app/api/v1/inventory_routes.py) | 582 | Split injection by workflow owner; preserve all supported URLs/responses. |
| [app/api/v1/menu_routes.py](../app/api/v1/menu_routes.py) | 170 | Preserve URLs; inject focused catalog owners. |
| [app/api/v1/orders_routes.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 92 | Dormant, unregistered HTTP surface; candidate for removal after caller review. |
| [app/api/v1/permission_routes.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 15 | Dormant cross-tenant maintenance endpoint; retire and assess script replacement. |
| [app/api/v1/pos_mappings_routes.py](../app/api/v1/pos_mappings_routes.py) | 225 | Fix CurrentUser mismatch separately; move repository/commit logic into mapping service. |
| [app/api/v1/pos_webhooks.py](../app/api/v1/pos_webhooks.py) | 107 | Retain Square routing; isolate merchant resolution; review 501 provider compatibility. |
| [app/api/v1/prep_routes.py](../app/api/v1/prep_routes.py) | 248 | Preserve URLs; inject schedule/production/definition/waste owners. |
| [app/api/v1/profit_analytic_routes.py](../app/api/v1/profit_analytic_routes.py) | 68 | Retain thin supported handlers and current public contracts. |
| [app/api/v1/sales_forecast_routes.py](../app/api/v1/sales_forecast_routes.py) | 322 | Preserve URLs; inject sales/forecast read owners separately. |
| [app/api/v1/settings_routes.py](../app/api/v1/settings_routes.py) | 196 | Retain thin supported handlers and current public contracts. |
| [app/api/v1/team_routes.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 261 | Dormant, unregistered HTTP surface; candidate for retirement. |
| [app/api/v1/waste_analytics_routes.py](../app/api/v1/waste_analytics_routes.py) | 22 | Retain thin supported handlers and current public contracts. |
| [app/core/__init__.py](../app/core/__init__.py) | 1 | Retain minimal package boundary; review exports when modules move. |
| [app/core/logging.py](../app/core/logging.py) | 23 | Retain shared application infrastructure; keep domain rules outside core. |
| [app/core/middleware.py](../app/core/middleware.py) | 48 | Retain best-effort auth context; share decoding/claim rules while preserving dependency enforcement. |
| [app/db/__init__.py](../app/db/__init__.py) | 1 | Retain minimal package boundary; review exports when modules move. |
| [app/db/init_db.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 56 | Remove broken obsolete sync entrypoint after verifying no supported caller. |
| [app/db/models/__init__.py](../app/db/models/__init__.py) | 26 | Retain dynamic ORM registration; no unused-model conclusions from import counts. |
| [app/db/models/activity_logs_orm.py](../app/db/models/activity_logs_orm.py) | 23 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/alerts_orm.py](../app/db/models/alerts_orm.py) | 46 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/batch_recipe_forecast_breakdown_orm.py](../app/db/models/batch_recipe_forecast_breakdown_orm.py) | 36 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/batch_recipe_ingredients_orm.py](../app/db/models/batch_recipe_ingredients_orm.py) | 54 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/batch_recipes_orm.py](../app/db/models/batch_recipes_orm.py) | 42 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/clock_events_orm.py](../app/db/models/clock_events_orm.py) | 21 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/daily_forecast_accuracy_orm.py](../app/db/models/daily_forecast_accuracy_orm.py) | 33 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/devices_orm.py](../app/db/models/devices_orm.py) | 25 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/employees_orm.py](../app/db/models/employees_orm.py) | 40 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/eod_purchase_order_suggestion_orm.py](../app/db/models/eod_purchase_order_suggestion_orm.py) | 64 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/eod_run_ledger_orm.py](../app/db/models/eod_run_ledger_orm.py) | 34 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/error_logs_orm.py](../app/db/models/error_logs_orm.py) | 30 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/forecast_accuracy_orm.py](../app/db/models/forecast_accuracy_orm.py) | 33 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/forecast_breakdown_orm.py](../app/db/models/forecast_breakdown_orm.py) | 27 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/forecast_run_ledger_orm.py](../app/db/models/forecast_run_ledger_orm.py) | 44 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/forecasts_orm.py](../app/db/models/forecasts_orm.py) | 41 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/ingredient_forecast_breakdown_orm.py](../app/db/models/ingredient_forecast_breakdown_orm.py) | 35 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/ingredient_supplier_orm.py](../app/db/models/ingredient_supplier_orm.py) | 49 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/ingredients_orm.py](../app/db/models/ingredients_orm.py) | 53 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/inventory_deduction_discrepancies_orm.py](../app/db/models/inventory_deduction_discrepancies_orm.py) | 35 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/inventory_lot_orm.py](../app/db/models/inventory_lot_orm.py) | 65 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/inventory_orm.py](../app/db/models/inventory_orm.py) | 40 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/inventory_usage_log_orm.py](../app/db/models/inventory_usage_log_orm.py) | 57 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/lead_time_data_orm.py](../app/db/models/lead_time_data_orm.py) | 23 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/menu_item_batch_usage_orm.py](../app/db/models/menu_item_batch_usage_orm.py) | 25 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/menu_item_recipes_orm.py](../app/db/models/menu_item_recipes_orm.py) | 21 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/menu_items_orm.py](../app/db/models/menu_items_orm.py) | 35 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/order_item_modifiers_orm.py](../app/db/models/order_item_modifiers_orm.py) | 23 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/order_items_orm.py](../app/db/models/order_items_orm.py) | 25 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/orders_orm.py](../app/db/models/orders_orm.py) | 30 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/payments_orm.py](../app/db/models/payments_orm.py) | 29 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/permissions_orm.py](../app/db/models/permissions_orm.py) | 19 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/pos_item_mappings_orm.py](../app/db/models/pos_item_mappings_orm.py) | 26 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/pos_merchant_mappings_orm.py](../app/db/models/pos_merchant_mappings_orm.py) | 21 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/prep_schedule_orm.py](../app/db/models/prep_schedule_orm.py) | 33 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/purchase_order_items_orm.py](../app/db/models/purchase_order_items_orm.py) | 28 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/purchase_orders_orm.py](../app/db/models/purchase_orders_orm.py) | 25 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/recipe_ingredients_orm.py](../app/db/models/recipe_ingredients_orm.py) | 70 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/recipe_modifiers_orm.py](../app/db/models/recipe_modifiers_orm.py) | 27 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/recipes_orm.py](../app/db/models/recipes_orm.py) | 35 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/restaurants_orm.py](../app/db/models/restaurants_orm.py) | 112 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/role_permissions_orm.py](../app/db/models/role_permissions_orm.py) | 17 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/roles_orm.py](../app/db/models/roles_orm.py) | 23 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/sales_orm.py](../app/db/models/sales_orm.py) | 24 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/scheduled_shifts_orm.py](../app/db/models/scheduled_shifts_orm.py) | 21 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/spoilage_data_orm.py](../app/db/models/spoilage_data_orm.py) | 28 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/supplier_orm.py](../app/db/models/supplier_orm.py) | 31 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/supplier_preferences_orm.py](../app/db/models/supplier_preferences_orm.py) | 19 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/traffic_data_orm.py](../app/db/models/traffic_data_orm.py) | 20 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/waste_report_orm.py](../app/db/models/waste_report_orm.py) | 12 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/models/weather_data_orm.py](../app/db/models/weather_data_orm.py) | 31 | Retain ORM mapping; retirement needs relationship/migration/historical-data audit. |
| [app/db/session.py](../app/db/session.py) | 50 | Retain async session lifecycle; document transaction ownership and test setup. |
| [app/integrations/__init__.py](../app/integrations/__init__.py) | 1 | Retain minimal package boundary; review exports when modules move. |
| [app/integrations/clover_provider.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 206 | Remove unreferenced implementation stubs; assess exposed 501 routes separately. |
| [app/integrations/pos/__init__.py](../app/integrations/pos/__init__.py) | 9 | Retain minimal package boundary; review exports when modules move. |
| [app/integrations/pos/base_provider.py](../app/integrations/pos/base_provider.py) | 196 | Retain abstraction; narrow interfaces to capabilities actually consumed. |
| [app/integrations/pos/encryption_utils.py](../app/integrations/pos/encryption_utils.py) | 67 | Retain credential encryption primitive; keep out of business calculators. |
| [app/integrations/pos/square_provider.py](../app/integrations/pos/square_provider.py) | 447 | Retain implemented external adapter; preserve transport/provider boundaries. |
| [app/integrations/quickbooks/__init__.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 1 | Remove empty integration placeholder package after reference check. |
| [app/integrations/toast_provider.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 162 | Remove unreferenced implementation stubs; assess exposed 501 routes separately. |
| [app/integrations/traffic/__init__.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 1 | Remove empty integration placeholder package after reference check. |
| [app/integrations/weather/__init__.py](../app/integrations/weather/__init__.py) | 1 | Retain minimal package boundary; review exports when modules move. |
| [app/integrations/weather/open_meteo_adapter.py](../app/integrations/weather/open_meteo_adapter.py) | 197 | Retain implemented external adapter; preserve transport/provider boundaries. |
| [app/repositories/__init__.py](../app/repositories/__init__.py) | 1 | Retain minimal package boundary; review exports when modules move. |
| [app/repositories/activity_logs_repo.py](../app/repositories/platform/activity_logs_repo.py) | 27 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/alerts_repo.py](../app/repositories/alerts/alerts_repo.py) | 113 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/base_repository.py](../app/repositories/base_repository.py) | 134 | Retain CRUD core; make tenant identity immutable on updates; modernize DTO conversion. |
| [app/repositories/batch_recipe_forecast_breakdown_repo.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 17 | Removal candidate: no external source imports found; keep model/table decisions separate. |
| [app/repositories/batch_recipe_ingredients_repo.py](../app/repositories/catalog/batch_recipe_ingredients_repo.py) | 102 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/batch_recipes_repo.py](../app/repositories/catalog/batch_recipes_repo.py) | 30 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/clock_events_repo.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 57 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/daily_forecast_accuracy_repo.py](../app/repositories/forecasting/daily_forecast_accuracy_repo.py) | 80 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/devices_repo.py](../app/repositories/identity/devices_repo.py) | 12 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/employees_repo.py](../app/repositories/identity/employees_repo.py) | 50 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/eod_purchase_order_suggestion_repo.py](../app/repositories/eod/eod_purchase_order_suggestion_repo.py) | 103 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/eod_run_ledger_repo.py](../app/repositories/eod/eod_run_ledger_repo.py) | 83 | Retain tenant-scoped stage persistence; normalize constructor/base pattern where useful. |
| [app/repositories/error_logs_repo.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 13 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/forecast_accuracy_repo.py](../app/repositories/forecasting/forecast_accuracy_repo.py) | 41 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/forecast_breakdown_repo.py](../app/repositories/forecasting/forecast_breakdown_repo.py) | 158 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/forecast_run_ledger_repo.py](../app/repositories/forecasting/forecast_run_ledger_repo.py) | 123 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/forecasts_repo.py](../app/repositories/forecasting/forecasts_repo.py) | 119 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/ingredient_forecast_breakdown_repo.py](../app/repositories/forecasting/ingredient_forecast_breakdown_repo.py) | 78 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/ingredient_supplier_repo.py](../app/repositories/purchasing/ingredient_supplier_repo.py) | 135 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/ingredients_repo.py](../app/repositories/catalog/ingredients_repo.py) | 38 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/inventory_deduction_discrepancies_repo.py](../app/repositories/inventory/inventory_deduction_discrepancies_repo.py) | 186 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/inventory_lot_repo.py](../app/repositories/inventory/inventory_lot_repo.py) | 133 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/inventory_repo.py](../app/repositories/inventory/inventory_repo.py) | 104 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/inventory_usage_log_repo.py](../app/repositories/inventory/inventory_usage_log_repo.py) | 114 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/lead_time_data_repo.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 14 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/menu_item_batch_usage_repo.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 97 | Retain queries; remove repository-owned commits only after caller transaction audit. |
| [app/repositories/menu_item_recipes_repo.py](../app/repositories/catalog/menu_item_recipes_repo.py) | 76 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/menu_items_repo.py](../app/repositories/catalog/menu_items_repo.py) | 58 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/order_item_modifiers_repo.py](../app/repositories/sales/order_item_modifiers_repo.py) | 91 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/order_items_repo.py](../app/repositories/sales/order_items_repo.py) | 97 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/orders_repo.py](../app/repositories/sales/orders_repo.py) | 56 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/payments_repo.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 12 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/permissions_repo.py](../app/repositories/identity/permissions_repo.py) | 72 | Retain queries; remove repository-owned commits only after caller transaction audit. |
| [app/repositories/pos_item_mappings_repo.py](../app/repositories/integrations/pos_item_mappings_repo.py) | 161 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/pos_merchant_mappings_repo.py](../app/repositories/integrations/pos_merchant_mappings_repo.py) | 111 | Separate global webhook tenant resolution from tenant-bound mapping operations. |
| [app/repositories/prep_schedule_repo.py](../app/repositories/prep/prep_schedule_repo.py) | 46 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/purchase_order_items_repo.py](../app/repositories/purchasing/purchase_order_items_repo.py) | 25 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/purchase_orders_repo.py](../app/repositories/purchasing/purchase_orders_repo.py) | 68 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/recipe_ingredients_repo.py](../app/repositories/catalog/recipe_ingredients_repo.py) | 56 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/recipe_modifiers_repo.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 25 | Removal candidate: no external source imports found; keep model/table decisions separate. |
| [app/repositories/recipes_repo.py](../app/repositories/catalog/recipes_repo.py) | 23 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/restaurants_repo.py](../app/repositories/restaurant/restaurants_repo.py) | 67 | Retain tenant reads; isolate cross-tenant maintenance and audit commits. |
| [app/repositories/role_permissions_repo.py](../app/repositories/identity/role_permissions_repo.py) | 63 | Retain queries; remove repository-owned commits only after caller transaction audit. |
| [app/repositories/roles_repo.py](../app/repositories/identity/roles_repo.py) | 26 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/sales_repo.py](../app/repositories/sales/sales_repo.py) | 211 | Retain queries; remove repository-owned commits only after caller transaction audit. |
| [app/repositories/scheduled_shifts_repo.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 44 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/spoilage_data_repo.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 15 | Removal candidate: no external source imports found; keep model/table decisions separate. |
| [app/repositories/supplier_preferences_repo.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 15 | Removal candidate: no external source imports found; keep model/table decisions separate. |
| [app/repositories/supplier_repo.py](../app/repositories/purchasing/supplier_repo.py) | 22 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/repositories/traffic_data_repo.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 14 | Removal candidate: no external source imports found; keep model/table decisions separate. |
| [app/repositories/weather_data_repo.py](../app/repositories/forecasting/weather_data_repo.py) | 44 | Retain tenant-scoped persistence; audit overrides/joins as the domain moves. |
| [app/schemas/__init__.py](../app/schemas/__init__.py) | 1 | Retain minimal package boundary; review exports when modules move. |
| [app/schemas/admin_dto.py](../app/schemas/identity/administration_dto.py) | 334 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/schemas/alert_dto.py](../app/schemas/alerts/alert_dto.py) | 47 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/schemas/auth_dto.py](../app/schemas/identity/auth_dto.py) | 61 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/schemas/dashboard_dto.py](../app/schemas/reporting/dashboard_dto.py) | 304 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/schemas/eod_dto.py](../app/schemas/eod/eod_dto.py) | 87 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/schemas/inventory_dto.py](../app/schemas/inventory/inventory_dto.py) | 584 | Split stock, purchase/receipt, supplier and replenishment DTO ownership; preserve exports/contracts. |
| [app/schemas/menu_dto.py](../app/schemas/catalog/menu_dto.py) | 311 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/schemas/order_dto.py](../app/schemas/sales/order_dto.py) | 86 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/schemas/pos_dto.py](../app/schemas/integrations/pos_dto.py) | 472 | Separate sync/mapping DTOs from device/payment/terminal contracts; audit references before pruning. |
| [app/schemas/prep_dto.py](../app/schemas/prep/prep_dto.py) | 220 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/schemas/profit_analytics_dto.py](../app/schemas/reporting/profit_analytics_dto.py) | 57 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/schemas/sales_forecast_dto.py](../app/schemas/forecasting/forecast_dto.py) | 231 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/schemas/settings_dto.py](../app/schemas/restaurant/settings_dto.py) | 86 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/schemas/team_dto.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 183 | Assess dormant workforce DTOs individually; retain any supported/shared employee contracts. |
| [app/schemas/waste_analytics_dto.py](../app/schemas/reporting/waste_analytics_dto.py) | 38 | Retain supported contract; use consistent Pydantic style when touched. |
| [app/services/__init__.py](../app/services/__init__.py) | 1 | Retain minimal package boundary; review exports when modules move. |
| [app/services/admin_service.py](IDENTITY_RESTAURANT_REFACTOR.md) | 538 | Separate supported user/tenant diagnostics as useful; retain active role APIs. |
| [app/services/alerts_service.py](../app/services/alerts/state_service.py) | 420 | Retain records/queries; delegate repair to domain workflows; share activity recording. |
| [app/services/auth_service.py](IDENTITY_RESTAURANT_REFACTOR.md) | 156 | Retain supported authentication/device operations; narrow shared context/logging. |
| [app/services/dashboard_service.py](../app/services/reporting/dashboard_query_service.py) | 1192 | Retain overview aggregation; move imports to sales and menu writes to catalog. |
| [app/services/eod_service.py](EOD_REFACTOR.md) | 1320 | Extract summaries/stages; retain orchestration, durable progress and retry boundaries. |
| [app/services/forecasting_engine.py](../app/services/forecasting/pipeline.py) | 1998 | Retain canonical pipeline; extract features, strategies, accuracy and snapshot operations. |
| [app/services/forecasting_engine_basic.py](../app/services/forecasting/basic_service.py) | 839 | Reduce to supported adapter after migrating direct method callers/tests. |
| [app/services/helpers/__init__.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 1 | Retain minimal package boundary; review exports when modules move. |
| [app/services/helpers/pos_integration_service.py](../app/services/integrations/sync_service.py) | 714 | Move to POS services; separate connection, mapping and sync orchestration. |
| [app/services/helpers/pos_menu_matcher.py](../app/services/integrations/menu_matcher.py) | 232 | Move to POS services; retain matching behavior. |
| [app/services/inventory_service.py](REPLENISHMENT_REFACTOR.md) | 3132 | Extract stock, purchasing, suppliers and replenishment; temporary explicit facade. |
| [app/services/inventory_stats_service.py](../app/services/inventory/statistics_service.py) | 647 | Retain calculations; move to inventory and decouple from the forecasting engine. |
| [app/services/menu_service.py](../app/services/catalog/menu_service.py) | 764 | Split catalog menu, ingredient and recipe owners; compose supplier operations. |
| [app/services/order_service.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 410 | Retain POS ingestion; separate dormant UI/status/socket responsibilities. |
| [app/services/permission_service.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 125 | Bulk maintenance linked to dormant route; retire HTTP surface, assess script ownership. |
| [app/services/prep_planning_service.py](../app/services/prep/planning_service.py) | 184 | Retain net material planner; name nested planning steps and extract persistence reads. |
| [app/services/prep_service.py](../app/services/prep/schedule_service.py) | 899 | Split schedule, production and waste; move definition editing to catalog. |
| [app/services/profit_analytics_service.py](../app/services/reporting/profit_analytics_service.py) | 404 | Retain reporting; extract persistence queries; review valuation before sharing costs. |
| [app/services/reorder/__init__.py](../app/services/replenishment/__init__.py) | 11 | Retain minimal package boundary; review exports when modules move. |
| [app/services/reorder/benchmark.py](../scripts/benchmarks/reorder.py) | 273 | Move offline experiment implementation to tooling; migrate script/test imports. |
| [app/services/reorder/context_builder.py](../app/services/replenishment/context_builder.py) | 451 | Move to replenishment; inject focused data loaders instead of entire engine. |
| [app/services/reorder/lot_projection.py](../app/services/replenishment/lot_projection.py) | 215 | Retain reusable FEFO projection; separate projected stock from actual consumption. |
| [app/services/reorder/pack_contract.py](../app/services/replenishment/packs.py) | 27 | Retain canonical pack feasibility gate; move to replenishment. |
| [app/services/reorder/policy_bootstrap.py](../app/services/replenishment/policy_bootstrap.py) | 323 | Move to replenishment; retain inference/manual override semantics. |
| [app/services/reorder/policy_math.py](../app/services/replenishment/policy_math.py) | 512 | Move to replenishment; retain formulas, use explicit typed context. |
| [app/services/reorder_forecast_engine.py](../app/services/replenishment/engine.py) | 1443 | Retain rules; move to replenishment and narrow collaborator dependencies. |
| [app/services/sales_forecast_service.py](../app/services/forecasting/query_service.py) | 1077 | Split sales queries/mutations, forecast views and costing responsibility. |
| [app/services/settings_service.py](IDENTITY_RESTAURANT_REFACTOR.md) | 239 | Retain focused settings/account operations; share activity recording. |
| [app/services/team_service.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 413 | Dormant HTTP consumer; remove dependency wiring, then assess shared employee operations. |
| [app/services/utils/convert.py](../app/utils/serialization.py) | 5 | Retain/review ORM serialization usages; prefer explicit response contracts as touched. |
| [app/services/utils/demand_observations.py](../app/services/sales/observations.py) | 48 | Move to sales observation owner used by forecasts and statistics. |
| [app/services/utils/forecast_contract.py](../app/services/forecasting/contract.py) | 89 | Move to forecasting contract owner; retain public state fields. |
| [app/services/utils/forecast_snapshot.py](../app/services/forecasting/snapshot.py) | 37 | Move to forecasting snapshots; preserve versioned quantities/dates. |
| [app/services/utils/graph_validation.py](../app/services/catalog/graph_validation.py) | 46 | Move to catalog definition validation; preserve supported graph rules. |
| [app/services/utils/inventory_consumption.py](../app/services/inventory/consumption_service.py) | 123 | Move canonical allocation to inventory; preserve caller-owned commits and locking. |
| [app/services/utils/inventory_deduction_helper.py](../app/services/inventory/deduction_service.py) | 378 | Move to inventory consumption workflow; decouple alert recording and share coercion selectively. |
| [app/services/utils/metrics.py](../app/services/forecasting/metrics.py) | 15 | Move to forecasting metrics; verify usages before removing legacy metrics. |
| [app/services/utils/model_path.py](../app/services/forecasting/model_store.py) | 171 | Move to forecasting model storage; retain path/load behavior. |
| [app/services/utils/permissions.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 82 | Retain supported admin defaults; prune legacy tier names only with callers migrated. |
| [app/services/utils/purchase_order_note_helper.py](../app/services/purchasing/notes.py) | 88 | Move to purchasing; preserve note envelope/review context. |
| [app/services/utils/recipe_usage.py](../app/services/catalog/recipe_usage.py) | 66 | Move shared quantity expansion to catalog; preserve units and typed references. |
| [app/services/utils/subscription_tiers.py](../app/utils/subscription_tiers.py) | 17 | Retain one shared Basic/Full normalization rule. |
| [app/services/utils/unit_conversion.py](../app/utils/unit_conversion.py) | 114 | Retain shared physical unit primitive; modernize imports only as touched. |
| [app/services/waste_analytics_service.py](../app/services/reporting/waste_analytics_service.py) | 216 | Retain reporting; narrow date queries; review units and valuation separately. |
| [app/sockets/connection_manager.py](BACKEND_RETIREMENT_ORGANIZATION.md#retired-code) | 32 | Retirement candidate after removing OrderService/test dependency; no mounted websocket API. |
| [app/utils/__init__.py](../app/utils/__init__.py) | 0 | Retain minimal package boundary; review exports when modules move. |
| [app/utils/business_date.py](../app/utils/business_date.py) | 30 | Retain cross-domain primitive and supported callers. |
| [app/utils/eod_runner.py](../app/services/eod/runner.py) | 64 | Move to EOD background area; preserve business-date scheduling and retry orchestration. |
| [app/utils/job_lock.py](../app/utils/job_lock.py) | 44 | Retain cross-domain primitive and supported callers. |
| [app/utils/logger_helpers.py](../app/utils/logger_helpers.py) | 81 | Retain cross-domain primitive and supported callers. |
| [app/utils/replenishment_policy.py](../app/services/replenishment/policy.py) | 417 | Move supplier/policy rule ownership into replenishment; preserve defaults and cadence. |
| [app/utils/security.py](../app/utils/security.py) | 92 | Retain cross-domain primitive and supported callers. |
