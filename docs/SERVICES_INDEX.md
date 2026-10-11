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

### AuthService

Purpose:

- login and authentication flows
- credential handling and token creation
- user session entry into the platform

### DashboardService

Purpose:

- daily overview and high-level operational views
- quick analytics and live operations summaries
- top-level dashboard aggregation across domains

### ForecastQueryService

Purpose:

- operator-facing persisted forecast endpoints; actual sales uses `sales/` and analytics uses `reporting/`
- forecast table, totals, top items, and accuracy views
- explicit forecast-state output including status, source, freshness, and confidence

### MenuService

Purpose:

- menu items, recipes, ingredients, supplier-linked ingredient data
- recipe usage and editor-backed CRUD flows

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

### PrepService

Purpose:

- prep schedules and logs
- waste compatibility adapters delegating to `InventoryWasteService`
- batch recipe creation, update, deletion, and usage views

### ProfitAnalyticsService

Purpose:

- profitability and cost-oriented analytics
- dish profitability and ingredient cost trend views

### WasteAnalyticsService

Purpose:

- waste summary analytics and operational waste insights

### AlertsService

Purpose:

- alert creation, listing, active filtering, acknowledgment, and resolution
- system- and workflow-level operator notifications

### TeamService

Purpose:

- employee management
- shifts, schedule views, schedule updates
- clock events and staffing insights

### SettingsService

Purpose:

- restaurant settings and preference updates
- POS mode configuration and integration settings coordination

### AdminService

Purpose:

- tenant-level administrative views
- activity logs and validation/check endpoints
- role and permission-related admin data surfaces

### OrderService

Purpose:

- order orchestration beyond raw POS routing
- shared order logic used by POS-oriented workflows

### InternalPOSService

Purpose:

- internal POS operations
- device registration and settings
- order creation and completion
- cash drawer and terminal-related flows

### KitchenService

Purpose:

- kitchen-oriented operational flows and realtime support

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
- `PrepService`
- `TeamService`
- `AlertsService`
- `SettingsService`

For deeper analytics or pipeline introspection, it may also need:

- `EODService`
- `ForecastingEngine`
- `ReorderForecastEngine`
- `InventoryStatsService`

The assistant should prefer normalized service outputs over direct interpretation of arbitrary backend code.
