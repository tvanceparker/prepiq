# Services Index

## Purpose

This document maps the current backend service layer to its primary responsibility.

It is intended to answer:

- where business logic currently lives
- which services matter for major product areas
- which services are likely retrieval sources for future assistant features

## Tenant-Aware Service Pattern

Most application services are created through `build_service(...)` and receive:

- `db`
- `restaurant_id`
- `subscription_tier`
- `employee_id`

This is the standard service shape for tenant-aware application logic.

## Core Application Services

### Identity owners

`app/services/identity/` contains:

- `AuthService`: login, scoped current-account/permission reads, logout activity and device-token compatibility.
- `AccountService`: verified password/email/phone changes, preferences and account information.
- `UserAdministrationService`: supported account creation, updates, disabling and safe account reads.
- `RoleAdministrationService`: role/permission reads, atomic role batches and cleanup that unassigns employees.

### Restaurant and administrative read owners

- `RestaurantSettingsService`: whitelisted operating policy and current JSON merges; observation metadata delegates to sales.
- `RestaurantProfileService`: contact details, operating hours and normalized tier reads.
- `SalesObservationSettingsService`: validated coverage/censoring metadata persisted on the restaurant row.
- `ActivityQueryService` (`platform/`): tenant-scoped activity reads with employee names.
- `EODDiagnosticsService` (`eod/`): existing persisted-write checks at the admin endpoint.

Root `AuthService`, `SettingsService` and `AdminService` modules are removed. See [IDENTITY_RESTAURANT_REFACTOR.md](IDENTITY_RESTAURANT_REFACTOR.md).

### Reporting owners

`app/services/reporting/` contains:

- `DashboardQueryService`: Basic/Full overview assembly from narrow tenant-owned reads.
- `QuickAnalyticsService`: current/previous business-date windows and batch menu pricing.
- `LiveOperationsQueryService`: existing legacy live reads with isolated optional-source failures.
- `SalesAnalyticsService`: shared source loading and pure sales summaries, patterns and margins.
- `ProfitAnalyticsService`: purchase-spend trends and latest-PO dish profitability.
- `WasteAnalyticsService`: bounded movements, current lot-offer estimates and pure waste summaries.
- `costing.py`: distinct current supplier recipe, latest PO and current lot-offer valuation policies.

Root Dashboard/Profit/Waste services are removed. Reporting does not mutate domain state; valuation policies retain their separate unit/date/yield semantics. See [REPORTING_COSTING_REFACTOR.md](REPORTING_COSTING_REFACTOR.md).

### ForecastQueryService

Purpose:

- operator-facing persisted forecast endpoints; actual sales uses `sales/` and analytics uses `reporting/`
- forecast table, totals, top items, and accuracy views
- explicit forecast-state output including status, source, freshness, and confidence

### Catalog owners

`MenuService` owns menu-item definitions; `IngredientService`, `RecipeService` and `BatchRecipeService` own their respective definitions and usage views. `MenuImportService` handles file imports. Shared recipe expansion, material demand and graph validation live beside those owners under `catalog/`. Both menu and dashboard writes use the same canonical services.

### Inventory owners

`app/services/inventory/` separates responsibilities:

- `InventoryQueryService`: stock views, lot/usage details and movement history.
- `InventoryAdjustmentService`: counted stock, signed adjustments and reconciliation.
- `InventoryReceiptService`: normalized physical intake, unit conversion, lots and summary rollup.
- `InventoryDiscrepancyService`: persisted and legacy discrepancy reads/resolution.
- `InventoryWasteService`: manual raw/prepared waste, retry identities and attributed history.
- `InventoryConsumption`: canonical FEFO allocation and movement recording.
- `InventoryDeductionHelper`: menu/material demand deduction and discrepancy orchestration.
- `InventoryStatsService` (`statistics_service.py`): usage, variability, usable stock, supplier lead times and shelf life. Gross sales-material usage is read through the sales domain; statistics do not train models.

`InventoryService` is deleted. Replenishment now owns these operations:

- `ReplenishmentPreviewService`: cached/fresh source selection and grouped previews.
- `MaterialForecastReader`: finalized run metadata and frozen dated materials.
- `StockWatchService`: forecast-backed stock health without alert mutations.
- `RecommendationService`: shared EOD/preview supplier, stock, pack and explanation assembly.
- `ReorderForecastEngine`: composed decision evaluation using explicit context and policy calculators.
- `PolicyBootstrapService`: missing policy configuration, guarded per ingredient.
- `ReplenishmentSettingsService`: ingredient policy and supplier cadence fields; catalog and purchasing coordinate these edits.

See [REPLENISHMENT_REFACTOR.md](REPLENISHMENT_REFACTOR.md).

### Purchasing owners

`app/services/purchasing/` contains:

- `PurchaseOrderService`: reads, drafts, non-receipt statuses, tenant/reference rules and totals.
- `SuggestionOrderService`: atomic creation of multiple supplier carts from suggestions.
- `SupplierService`: supplier/offer management and purchasing views.
- `PurchaseOrderReceivingService`: order locks, receipt quantities/replay, manual pack normalization and inventory receipt coordination.
- `serialization.py` and `notes.py`: shared response/variance and note/review-envelope rules.

Mutations use savepoints and tenant-scoped locks; the caller owns the final commit. EOD creates drafts through the same purchasing operation. See [PURCHASING_REFACTOR.md](PURCHASING_REFACTOR.md).

### Prep owners

`PrepScheduleService`, `PrepPlanningService` and `PrepProductionService` own scheduling, dated material demand and completion. Catalog owns batch definitions; inventory owns produced-stock receipts and waste. The old root prep service is retired. See [CATALOG_PREP_REFACTOR.md](CATALOG_PREP_REFACTOR.md).

### Alert owners

`app/services/alerts/` contains:

- `AlertStateService`: recording, normalized reads, terminal acknowledgment/resolution and open-notification refresh.
- `AlertRecoveryService`: whitelisted repairs through canonical sales mutations and inventory counts, followed by resolution in the same savepoint.
- `operator_copy.py`: pure severity normalization and operator-facing text.

Inventory owns linked review records through `InventoryDiscrepancyStateService`; callers own commits. Superseded root Alerts source is removed. See [ALERT_STATE_RECOVERY_REFACTOR.md](ALERT_STATE_RECOVERY_REFACTOR.md).

### Sales ingestion and integration owners

`OrderIngestionService` persists normalized external orders and uses `SalesMutationService` for recorded sales and replay markers. POS connection, mapping, sync and webhook services compose those owners. No root order service or websocket manager is required.

Native-order, team and bulk-permission services are retired; identity owns supported employee/account/role operations. Reporting retains current read-only order and staffing metrics. See [the retirement record](BACKEND_RETIREMENT_ORGANIZATION.md).

## Forecasting And EOD Engines

These are service-layer engines rather than simple CRUD services.

### EODService

Purpose:

- end-of-day orchestration per restaurant
- forecasting, inventory, accuracy, and operational pipeline coordination
- durable stage commits and retry recovery; explicit manual force policy

`app/services/eod/` contains the coordinator, focused stage runners, suggestion checkpoint store and background runner. Inventory owns expiry; purchasing owns draft creation. `EODQueryService` reads summaries using pure status/guidance formatting without constructing job engines. See [EOD_REFACTOR.md](EOD_REFACTOR.md).

### ForecastingEngine

Purpose:

- advanced forecast generation
- confidence scoring and breakdown generation
- forecast run ledger integration

### BasicForecastService

Purpose:

- Basic entry point into the canonical pipeline; no independent training/feature implementation

### ReorderForecastEngine

Purpose:

- cadence-aware reorder policy evaluation
- safety stock, reorder point, and supplier timing logic
- reorder suggestion math that can separate ingredient policy from supplier cadence

## Helpers And Utilities Worth Knowing

Important helper/service-adjacent areas include:

- POS connection/mapping/sync/webhook owners under `app/services/integrations/`
- purchase order note rules in `app/services/purchasing/notes.py`
- canonical consumption/deduction in `app/services/inventory/`
- permission utilities for role-aware checks

## Assistant Integration Guidance

If a future assistant needs live operational answers, the first retrieval targets should be:

- `ForecastQueryService`
- `InventoryQueryService` and focused stock/purchasing owners
- `MenuService`
- `PrepScheduleService` and `PrepPlanningService`
- `AlertStateService`
- `RestaurantSettingsService` and `AccountService`

For deeper analytics or pipeline introspection, it may also need:

- `EODService`
- `ForecastingEngine`
- `ReorderForecastEngine`
- `InventoryStatsService`

The assistant should prefer normalized service outputs over direct interpretation of arbitrary backend code.


## Repository and DTO locations

Repositories live under `app/repositories/<domain>/`; the generic `base_repository.py` stays at the layer root. Public DTOs live under `app/schemas/<domain>/`. Routes with older screen-oriented prefixes compose those explicit owners. Mixed Admin/Settings/Dashboard/Sales-Forecast DTO files and inventory/prep compatibility exports are retired after their callers migrated. Shared cross-domain serialization, units and tiers are in `app/utils/`.
