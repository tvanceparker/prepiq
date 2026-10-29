# Backend domain plan

## Status and scope

This is the target ownership and migration plan for the backend, reviewed October 11, 2026 after purchasing, inventory/receiving, catalog/prep, sales/integrations, forecasting, replenishment, EOD, and identity/restaurant configuration and reporting/costing extractions. It defines the owners for the remaining service migrations. Paths and class names below are destinations unless marked implemented.

The backend remains one FastAPI application and one database. Keep the existing async SQLAlchemy, tenant-scoped repositories, request dependencies, Basic/Full behavior, and shared web/mobile contracts. Organize services by business responsibility, and give the other layers matching domain ownership.

Stages 1 and 2 are implemented for the purchasing and stock workflows formerly in `InventoryService`, including supplier management, physical receiving, stock queries/counts/adjustments, discrepancies and manual waste. EOD draft creation now calls purchasing. Canonical consumption, deduction, statistics and PO notes moved to their owners, with all supported imports migrated. See [PURCHASING_REFACTOR.md](PURCHASING_REFACTOR.md) and [INVENTORY_RECEIVING_REFACTOR.md](INVENTORY_RECEIVING_REFACTOR.md) for behavior, validation and remaining coupling. Stage 3 is also implemented: catalog owns definitions, shared graph/expansion rules and menu imports; prep owns scheduling/planning/completion; inventory receives produced stock. The mixed ingredient/supplier adapter now delegates offer writes to purchasing. See [CATALOG_PREP_REFACTOR.md](CATALOG_PREP_REFACTOR.md). Stage 5 is implemented: forecast queries, scoring, persistence, strategies, calendar features and model support have focused owners; inventory statistics reads sales-derived material usage without constructing the pipeline. See [FORECASTING_REFACTOR.md](FORECASTING_REFACTOR.md).

The original [BACKEND_REFACTOR_PLAN.md](BACKEND_REFACTOR_PLAN.md) remains the pre-extraction audit and removal evidence. This document refines its broad proposal into named owners, boundaries, and an execution order. [BACKEND_DOMAIN_OWNERSHIP.csv](BACKEND_DOMAIN_OWNERSHIP.csv) maps all **315 current Python modules** in `app/`, including persistence models, route/schema adapters, infrastructure, and retirement candidates. Mixed files have multiple destinations; that is a signal to split their responsibilities, not permission for multiple services to write the same business state.

Stage 7 is implemented: EOD composes focused stages, owns durable checkpoints and background sessions, and reads summaries separately from job execution. Root EOD source and the utility runner are retired. See [EOD_REFACTOR.md](EOD_REFACTOR.md). Stage 8 is implemented: identity/account/role administration, restaurant configuration, activity reads and EOD diagnostics now have focused owners. Root Admin, Settings and Auth services are retired. See [IDENTITY_RESTAURANT_REFACTOR.md](IDENTITY_RESTAURANT_REFACTOR.md). Reporting/costing is also implemented: focused read owners and pure calculators preserve distinct valuations; root Dashboard/Profit/Waste files are retired. See [REPORTING_COSTING_REFACTOR.md](REPORTING_COSTING_REFACTOR.md). Alert state and recovery dispatch are also implemented, with terminal lifecycle transitions and canonical sales/count repairs. Root Alerts source is retired. See [ALERT_STATE_RECOVERY_REFACTOR.md](ALERT_STATE_RECOVERY_REFACTOR.md). Stage 9 is implemented: repositories and DTOs have domain packages, supported imports are direct, proven-unused native services/wrappers/stubs are retired, and historical notes/exports are archived. See [BACKEND_RETIREMENT_ORGANIZATION.md](BACKEND_RETIREMENT_ORGANIZATION.md).

## The domain map

A domain is a set of business rules and state with an identifiable owner. A page, an HTTP prefix, and a database table are useful navigation clues, but none independently defines a domain.

| Package | Owns | Boundary and reason |
| --- | --- | --- |
| `catalog` | Ingredient definitions, menu items, recipes, modifiers, prepared/batch recipe definitions, recipe graph validation and usage expansion | Defines what products contain. A recipe definition is different from producing a batch or changing stock. |
| `inventory` | Physical stock, lots, movements, counts, adjustments, consumption, manual waste/spoilage events, discrepancies, stock statistics | Owns what physically exists and every stock change. Preserves quantity precision, FEFO allocation, and durable movement identities. |
| `purchasing` | Suppliers, ingredient-supplier offers, prices/packs/lead times, purchase orders/items, order receiving coordination | Owns commercial commitments. Receiving validates the order and coordinates an inventory receipt; purchasing does not invent its own stock-update algorithm. |
| `replenishment` | Ordering policies, cadence/protection windows, stock projections, supplier choice, pack rounding, recommendations and explanation context | Decides what to order and when. Produces recommendations; purchasing turns reviewed recommendations into drafts. |
| `prep` | Prep schedules, date-aware material planning, production completion | Coordinates making prepared stock from raw/prepared inputs. Reads recipe definitions and calls inventory operations. |
| `sales` | Actual sales, imports, conflicts/completeness, sales history, canonical external order ingestion | Owns observed demand. External-provider formats are normalized by integrations before entering this owner. |
| `forecasting` | Training/inference, features, strategy selection, forecast outputs, run snapshots, freshness, accuracy and forecast material breakdowns | Predicts demand with one canonical pipeline for Basic and Full. Uses sales observations and catalog expansion. |
| `reporting` | Dashboard summaries, sales analysis, profit/waste reporting, explicitly defined costing calculations | Aggregates and explains domain data. Report endpoints do not acquire alternate menu, stock, or sales write paths. |
| `integrations` | POS connections, OAuth, mappings, sync/webhook orchestration; provider and weather transport adapters | Owns external-system boundaries and credentials. Sales and catalog own the normalized operational records. |
| `identity` | Login/session/account operations, employees as user accounts, active role/permission administration, device registration compatibility | Owns who the user is and supported access behavior. Workforce shifts/clocking are a separate dormant capability. |
| `restaurant` | Tenant identity/configuration, operating hours/timezone, subscription/tier normalization, restaurant-wide preferences | Owns restaurant configuration. Account settings belong to identity; provider credentials belong to integrations. |
| `alerts` | Alert recording, listing, acknowledgment/resolution and recovery dispatch | Owns notification state. Repairs call the affected domain's supported operation rather than duplicating its writes. |
| `eod` | Business-date orchestration, stage outcomes, EOD ledger, summaries, retries and automation decisions | A workflow package spanning domains. Retains explicit stage commits and planning locks; calls domain owners for the work. |

The first seven are the main restaurant-operation domains. Reporting, integrations, identity, restaurant, and alerts support them. EOD coordinates them. These are organizational boundaries inside the application; they do not each require separate deployments, base classes, or interfaces.

Logging, database/session setup, middleware, scheduler wiring, job locks, activity/error recording, and pure unit/date primitives are platform support, not extra business domains. Dormant workforce/native-POS code is tracked separately for review rather than becoming new permanent v1 domains.

## Physical structure

Keep the repository's layer roots and add domain packages where there are multiple related implementations. Use the same domain names across layers:

```text
app/
├── api/
│   ├── dependencies.py                 # Request context and composition
│   └── v1/
│       ├── purchasing_routes.py        # Thin, domain-owned handlers
│       ├── inventory_routes.py
│       └── ...                         # Existing client URLs preserved
├── services/
│   ├── catalog/
│   ├── inventory/
│   ├── purchasing/
│   ├── replenishment/
│   ├── prep/
│   ├── sales/
│   ├── forecasting/
│   ├── reporting/
│   ├── integrations/
│   ├── identity/
│   ├── restaurant/
│   ├── alerts/
│   └── eod/
├── repositories/
│   ├── base_repository.py
│   ├── purchasing/                     # purchase_orders_repo.py, etc.
│   ├── inventory/
│   └── ...                             # Matching domain groups
├── schemas/
│   ├── purchasing/purchasing_dto.py
│   ├── inventory/inventory_dto.py
│   └── ...                             # Matching domain groups and focused contracts
├── integrations/                       # Transport/provider adapters
├── db/
│   ├── session.py
│   └── models/                         # Stable ORM mappings/registration
├── core/                               # Logging, middleware, platform support
└── utils/                              # Small, truly cross-domain primitives
```

Services coordinate business work. Repositories own persistence and named tenant-scoped queries. DTOs describe public inputs/outputs. Provider adapters translate external protocols. Domain-specific calculations sit next to their owner, not in a root helper bucket.

ORM modules initially keep their flat `*_orm.py` paths. The current model loader imports immediate modules, and string relationships require a populated registry. Grouping models later requires a separately tested registration/import migration. Domain ownership of a model does not require renaming its SQL table or changing its schema.

Split DTO files only when their contracts migrate, and use explicit temporary re-exports for supported old imports. Small domain DTOs remain one file inside their domain package. Stage 9 removes the temporary re-exports after migrating every supported caller. Keep legacy `/dashboard`, `/admin`, `/settings`, `/sales`, and `/inventory` URLs as adapters while moving their implementation to the proper owner. Frontend pages do not determine the backend package names.

## Domain owners and extraction origins

Create a class for a cohesive workflow with dependencies or state. Use a plain function/module for pure calculations. The following names define responsibilities; create each file when its behavior is migrated, not as empty scaffolding.

| Domain | Owners and implementations | Original extraction boundary |
| --- | --- | --- |
| Catalog | `MenuService` (`menu_service.py`), `IngredientService`, `RecipeService`, `BatchRecipeService`, `recipe_usage.py`, `graph_validation.py` | `menu_service.py`, definition methods in prep, menu mutations in dashboard, existing recipe helpers |
| Inventory | `InventoryQueryService`, `InventoryAdjustmentService`, `InventoryReceiptService`, canonical `InventoryConsumption`, `InventoryDiscrepancyService`, `InventoryDiscrepancyStateService`, `InventoryStatsService`, `InventoryWasteService` | Remaining stock methods in inventory, stats service, consumption/deduction helpers, manual waste methods in prep |
| Purchasing | Existing `PurchaseOrderService`, `SupplierService`, `PurchaseOrderReceivingService`, `serialization.py`, `notes.py` | Current purchasing package, supplier/order-receipt methods in inventory, shared PO notes helper |
| Replenishment | `ReplenishmentPreviewService`, `RecommendationService`, `MaterialForecastReader`, `StockWatchService`, `ReplenishmentSettingsService`, engine, explicit context builder, `policy.py`, `lot_projection.py`, `packs.py`, explanation functions | Reorder engine/package, suggestion assembly in inventory/EOD, replenishment-policy helper |
| Prep | `PrepScheduleService`, `PrepPlanningService`, `PrepProductionService` | Prep service/planner. Batch definitions go to catalog; waste deduction goes to inventory. |
| Sales | `SalesImportService`, `SalesQueryService`, `SalesMutationService`, `OrderIngestionService`, `observations.py` | Actual-sales methods in sales/forecast service, dashboard uploads, active ingestion part of order service |
| Forecasting | Canonical pipeline, strategy selection, features, `ForecastQueryService`, `ForecastAccuracyService`, snapshot reader, model store | Forecasting engines, forecast methods in sales/forecast service, snapshot/metric/model helpers |
| Reporting | `DashboardQueryService`, `QuickAnalyticsService`, `LiveOperationsQueryService`, `SalesAnalyticsService`, `ProfitAnalyticsService`, `WasteAnalyticsService`, explicit costing policies | Dashboard, report methods in sales/forecast service, existing analytics services |
| Integrations | POS connection service, mapping service, sync service, menu matcher; current provider/weather adapters | `services/helpers/pos_*`, settings POS operations, mapping/webhook routes |
| Identity | `AuthService`, `AccountService`, `UserAdministrationService`, `RoleAdministrationService` | Implemented identity owners extracted from auth/settings/admin; workforce service/HTTP source is retired; historical models remain for reporting and account relationships |
| Restaurant | `RestaurantSettingsService`, `RestaurantProfileService`, tier normalization | Implemented restaurant settings and contact/hours owners; tier primitives now live in app/utils/subscription_tiers.py |
| Alerts | `AlertStateService`, `AlertRecoveryService`, pure operator copy; linked review state in inventory | Implemented canonical recording/lifecycle and sales/count dispatch; shared platform activity recording |
| EOD | `EODService` coordinator, focused stage runners, summary formatter, runner | Implemented `services/eod/` and inventory expiry; PO writing and suggestion math call their owners |

Do not split create/update/delete into separate services merely to reduce line counts. Purchase-order lifecycle methods belong together because they enforce the same order rules. Split query and command services where their dependencies and reasons to change differ substantially, such as dashboard reporting versus inventory mutations.

## Important ownership decisions

### Purchasing, inventory, and replenishment

Receiving is a cross-domain workflow with two owners. `PurchaseOrderReceivingService` locks/validates the order, prevents conflicting replay, records received quantities, and updates order state. `InventoryReceiptService` creates physical lots and stock movements from normalized receipt inputs. Both participate in one caller-owned transaction, preserving current lock order, movement references, and replay behavior.

Replenishment reads confirmed inbound from purchasing and usable physical stock from inventory. It combines those with forecast/material demand, supplier terms, and replenishment policies. It returns a recommendation with explanation context. It cannot mark an order delivered or mutate stock.

Supplier identity, supplier offers, packs, prices, and stated lead times belong to purchasing. Policy selection, service levels, cadence resolution, and protection-window calculations belong to replenishment. Existing cadence fields may remain on ingredient-supplier rows; the field's persistence location does not transfer all business rules to purchasing.

Ingredient definitions belong to catalog; ingredient-level ordering-policy fields belong to replenishment's supported policy operation. Mixed ingredient-with-supplier endpoints coordinate both owners with one transaction. Define explicit field whitelists; neither a generic catalog update nor a supplier update should silently take ownership of unrelated fields.

### Recipes, prep, and waste

Catalog owns the recipe graph and the canonical expansion of ingredients and prepared components. Prep owns scheduled work, net material planning, and completing production. Inventory owns actual allocation and movement recording. A prep completion coordinates consumption and output creation atomically.

Manual waste/spoilage can concern raw ingredients or prepared stock. Its durable `WasteReport` identity and physical deductions belong to inventory; existing `/prep` endpoints can delegate to that owner. Waste analytics only reports on the recorded events. This refines the earlier audit's placement of `waste_service.py` under prep.

### Sales, forecasts, and reporting

Sales owns actual demand and explicit import-completeness/stockout observations, even though observation settings currently live on the restaurant row. Forecasting uses those observations to avoid treating missing or censored history as measured zero demand. Basic and Full use the canonical pipeline; retire old Basic implementations only after useful expectations have moved to supported tests.

Reporting reads tenant-owned persisted forecasts, sales, movements and purchasing data. The dashboard retains its legacy latest-per-item forecast definition; the forecast query owner exposes finalized-run state separately. Current supplier-cost recipe valuation and latest-PO-cost profitability are different policies. Those definitions remain separate in the implemented reporting owners; see [REPORTING_COSTING_REFACTOR.md](REPORTING_COSTING_REFACTOR.md) for valuation and date/unit limitations. A policy decision is required before merging their calculations. Moving code is not permission to change reported financial results.

Dashboard menu edits/uploads go to catalog; dashboard sales uploads/conflict checks go to sales. Dashboard remains a read aggregate. Existing route prefixes can call several owners.

### Identity, restaurant, integrations, and admin

Settings splits by operation: password/email/account preferences belong to identity, operating hours and restaurant-wide configuration to restaurant, POS OAuth/tokens/mappings/sync to integrations. Admin splits similarly: employees/roles to identity, tenant configuration to restaurant, sales-quality checks to sales, EOD checks to EOD, and activity reads to platform support.

`RestaurantSettingsService` whitelists operating fields and merges JSON under a current tenant lock; it delegates coverage/censoring writes to `SalesObservationSettingsService`. `RestaurantProfileService` owns contact details and hours. `AccountService`, `UserAdministrationService` and `RoleAdministrationService` own account and role workflows. Activity reads use platform support; EOD diagnostics use EOD. See [IDENTITY_RESTAURANT_REFACTOR.md](IDENTITY_RESTAURANT_REFACTOR.md) for preserved contracts, fixes and the remaining token/legacy boundaries.

`Restaurant` currently stores fields owned by several capabilities. Keep the physical table while exposing focused field-specific persistence operations. Avoid replacing one giant settings service with a giant restaurant service.

Active admin user/role APIs and registered device-auth compatibility remain supported. Dormant workforce scheduling and native POS operations need caller/relationship review; dashboard live-operations code still reads clock events. An unmounted route is not evidence that its shared order-ingestion service or models can be deleted.

### Alerts and EOD

Alert recording/querying has no dependency on the inventory repair implementation. Recovery dispatch receives explicit domain operations through composition. Inventory can record an alert without constructing an alert service that constructs inventory again.

EOD owns scheduling decisions, business-date stage orchestration, retry ledgers, and stage commits. Forecasting, replenishment, purchasing, inventory, and prep own the actual work. EOD automation may supply a different run date, frozen snapshot, or system note; those are explicit workflow inputs, not a separate copy of order creation or recommendation arithmetic.

## Shared code and dependency rules

| Current helper/responsibility | Target owner |
| --- | --- |
| Purchase-order response formatting, notes envelope, receipt variance | Purchasing |
| Recipe graph validation and ingredient/component expansion | Catalog |
| FEFO allocation, movement identities, deduction/discrepancy work | Inventory |
| Forecast feature/status contract, snapshots, scoring metrics, model paths | Forecasting |
| Demand-observation completeness/censoring | Sales |
| Pack quantities, stock projection, ordering policies, cadence resolution | Replenishment |
| Token encryption and provider normalization | Integrations |
| Tier compatibility normalization | Restaurant, exported to callers needing it |
| Authentication/password/token primitives and supported permissions | Identity |
| Unit conversion and physical-quantity rounding | Shared primitive; retain one canonical implementation |
| Business dates/timezone handling | Shared primitive with explicit restaurant context |
| Activity recording/formatting, logs, locks, ORM conversion if still needed | Platform support; no forecast/stock/order rules |
| Reorder benchmarks | Offline tooling under scripts/benchmarks; retain provenance |

Give shared rules one owner and let other domains use a focused operation or pure function. Do not duplicate stock mutations, recipe expansion, PO creation, or forecast freshness rules in their consumers.

Requests follow `route -> dependency -> service -> repository`. Repositories flush; workflow/request boundaries commit. Background stage commits are explicit exceptions with documented recovery contracts.

Cross-domain writes call the owning service. Cross-domain reads use narrow, named read operations with explicit tenant scope. A reporting repository may perform a multi-table query; that does not make reporting the writer of those tables. Calculators receive typed contexts/values rather than an entire engine or session. Introduce an interface when there is a real replaceable boundary, such as an external provider or predictor, not for every class.

Services compose focused collaborators. Avoid inheritance-based service splitting, a repository-filled base service, a universal context object, wildcard exports, and dynamic `__getattr__` forwarding. Temporary compatibility adapters are explicit and have a named caller-removal task.

SOLID becomes practical here: one owner per business rule, replaceable provider/strategy boundaries where useful, narrow collaborator inputs, preserved contracts for replacements, and calculations independent of transport/persistence details. Class count and file length alone do not establish good design.

## Migration order and deliverables

Complete the ownership map before the next extraction. Then migrate one coherent operation at a time; finishing a domain does not require moving all its dependencies in the same change.

| Stage | Work | Completion evidence |
| --- | --- | --- |
| 0 — Domain inventory | This plan and complete module ownership map. Record ambiguous fields/policies and supported callers. | Every current module has a destination or explicit platform/legacy disposition. No application behavior changes in this stage. |
| 1 — Purchasing foundation (implemented) | Reads/drafts/statuses, supplier ownership and route/DTO boundaries extracted from inventory; old supported imports migrated. | Order lifecycle/API/tenant/rollback coverage, pack/note preservation; purchase-order ownership remains explicit. |
| 2 — Stock and receiving (implemented) | Inventory queries, adjustments/counts, discrepancies/manual waste and receipt coordination extracted; canonical consumption/deduction/statistics moved. | Physical stock/movement invariants, full/partial/replayed receipts, invalid replay, FEFO, six-decimal quantities, transaction failures and database concurrency. |
| 3 — Catalog and production (implemented) | Move menu/ingredient/recipe/batch definitions, then prep schedules/planning/production. Migrate duplicate dashboard/menu and prep definition methods. | Graph validation, recipe expansion, dated material demand, production atomicity/replay, waste identity, tenant checks. |
| 4 — Sales and integrations (implemented) | Establish canonical import/mutation/ingestion owners, then POS connection/mapping/sync services. Retain existing endpoints through adapters. | Conflict/import completeness, provider normalization, merchant-to-tenant routing, replay, auth context and rollback. |
| 5 — Forecasting (implemented) | Separate features/strategies/snapshots/query/scoring/persistence around the canonical pipeline. Decouple inventory statistics from model training. | Frozen snapshot replay, training/inference schema parity, observable-outcome scoring, Basic/Full equivalence, business dates. |
| 6 — Replenishment (implemented) | Move pure policies/context/projections/pack rules; share EOD/on-demand recommendation assembly and explanation context. | Quantity contracts, confirmed inbound, FEFO expiry projection, cadence/lead times, pack rounding and forecast recovery. |
| 7 — EOD (implemented) | Reduce EOD to stage orchestration using the migrated owners; keep explicit checkpoints/commits. | Retry after failures at each stage, movement/order identities, planning-lock behavior, date/timezone edges, summaries. |
| 8 — Reporting and configuration (implemented) | Remove remaining writes from reporting; choose costing definitions before consolidation. Identity/restaurant/admin/settings, reporting/costing and alert state/recovery extractions are implemented. | Stable response contracts, valuation fixtures, supported auth/role/account operations, field whitelists, no repair bypasses. |
| 9 — Retirement and organization (implemented) | Remove proven-unused facades/wrappers/stubs; group repositories/DTOs consistently; consolidate current docs and archive historical notes. | Supported-caller search, dynamic model/relationship review, full backend checks, valid documentation links, no accidental database drops. |

At each extraction, first list its inputs, outputs, invariants, dependencies, transaction owner, and supported callers. Add meaningful behavior tests where coverage is missing, move implementation, update callers, and remove superseded code. Use a small branch/reviewable change per coherent slice; do not mix broad renames, new business policies, and schema migrations.

Repository/DTO grouping can accompany the corresponding slice once its imports are understood; stage 9 removes leftovers rather than postponing all organization to the end. The order prioritizes physical correctness and stable data producers before changing forecast/replenishment orchestration. EOD can call an extracted purchasing operation earlier without requiring the entire EOD package split.

## Retirement and notes outcome

Stage 9 rechecked application, scripts, tests, provider construction and dynamic ORM registration before removal. Root native order/team/bulk-permission services and their unmounted routes, socket broadcasting, unsupported provider classes, empty integration/helper placeholders, obsolete DB initialization and eleven unused repository wrappers are retired. Six tests covering retired native operations are removed; shared sales recording retains a canonical replay regression.

Repositories and DTOs now use matching domain packages. Mixed Admin/Settings/Dashboard/Sales-Forecast DTO definitions and inventory/prep forwarding exports are removed after callers migrate. Small truly shared serialization, unit and tier primitives live under `app/utils/`. The frozen OpenAPI comparison preserves all 138 paths and schema definitions. All 51 ORM mappings/table contracts and relationships remain intact; Python retirement does not authorize database drops.

The current reorder guide and launch gates stay in `notes/`. Benchmark evidence already lives together in `scripts/benchmarks/`. Twelve historical notes/exports are archived with provenance and repaired links; the three SQL exports retain identical bytes as investigation/seed evidence. The obsolete POS scratch note is removed. Useful auth behavior/manual checks are consolidated in current auth docs; migration context lives beside the SQL scripts. See [notes](../notes/README.md), [the archive](../notes/archive/README.md), and [the implementation/validation record](BACKEND_RETIREMENT_ORGANIZATION.md).

The original audit's 17-note and 211-module counts remain historical snapshots. The ownership CSV tracks the current 320 application modules exactly.

## Definition of done

A slice is complete when one supported operation owns each write/rule, callers use that operation, DTO/API behavior is preserved or an intentional correction is documented, and old code is removed or has a concrete remaining consumer. Tenant filtering and field ownership remain explicit. Transactions, lock order, quantities, dates, idempotent identities, and recovery behavior are tested where relevant.

Test pure rules with concrete cases; test persistence with real repositories; test HTTP behavior at the route boundary; use the disposable MySQL CI suite for row/advisory locks and production-dialect behavior. Every public workflow needs meaningful success/error coverage, but 100% coverage alone does not prove its rules are correct. Run the full backend suite at integration milestones and client checks when shared contracts change.

During migration, add focused architecture checks for route-to-repository shortcuts, repository-owned commits, and specific prohibited imports once those boundaries are implemented. Use explicit temporary exceptions for remaining legacy callers. Documentation states what is implemented versus planned and records remaining skips/validation limits.

Stage 4 is implemented: actual-sales imports, mutations, queries, quality checks and order ingestion have canonical sales owners; POS connections, mappings, sync and webhook dispatch have focused integrations owners. Superseded helper files and root methods are removed. See [SALES_INTEGRATIONS_REFACTOR.md](SALES_INTEGRATIONS_REFACTOR.md). Stage 5 is also implemented; see [FORECASTING_REFACTOR.md](FORECASTING_REFACTOR.md). Stage 6 is implemented; see [REPLENISHMENT_REFACTOR.md](REPLENISHMENT_REFACTOR.md). `InventoryService` and the root reorder engine are deleted. Stages 7 and 8 are also implemented. Alert recording, lifecycle, copy and recovery have focused owners; see [ALERT_STATE_RECOVERY_REFACTOR.md](ALERT_STATE_RECOVERY_REFACTOR.md). Stage 9 is also implemented; all stages of this structural domain plan are complete. See [BACKEND_RETIREMENT_ORGANIZATION.md](BACKEND_RETIREMENT_ORGANIZATION.md) for validation, removal evidence and retained persistence.
