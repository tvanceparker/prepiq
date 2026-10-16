# Sales and integrations extraction

Stage 4 of [the domain plan](BACKEND_DOMAIN_PLAN.md). Existing dashboard, sales/forecast, settings, admin and POS URL prefixes remain adapters to the appropriate owners.

## Implemented ownership

| Owner | Responsibility | Removed implementation |
| --- | --- | --- |
| `sales/import_service.py` — `SalesImportService` | CSV/XLSX and manual imports, templates, per-row errors and atomic date/channel replacement | Dashboard sales upload, template and parsing methods |
| `sales/query_service.py` — `SalesQueryService` | Actual-sales exploration/export, business-date bounds and import conflict reads | Raw sales queries in the mixed sales/forecast service; dashboard conflict checks |
| `sales/mutation_service.py` — `SalesMutationService` | Tenant-validated edits and canonical order-derived sales recording | Sales/forecast CRUD and direct sales inserts in native/POS ingestion |
| `sales/order_ingestion_service.py` — `OrderIngestionService` | Order/item/modifier persistence, replay identity and sales/inventory coordination | Native creation implementation and sales writes in the combined POS helper |
| `sales/quality_service.py` — `SalesQualityService` | Existing quality thresholds and deduplicated diagnostic alerts | Admin sales-quality method |
| `sales/observations.py` | Explicit completeness and censored-demand rules | `services/utils/demand_observations.py` |
| `integrations/connection_service.py` — `POSConnectionService` | Credentials, merchant routing, connection status and POS mode | Combined POS helper connection methods and settings POS methods |
| `integrations/mapping_service.py` — `POSMappingService` | Manual mapping and automatic proposals with tenant validation | Repository orchestration in mapping routes and duplicate matcher writers |
| `integrations/menu_matcher.py` | Read-only fuzzy matching proposals | `services/helpers/pos_menu_matcher.py` |
| `integrations/sync_service.py` — `POSSyncService` | Pagination, normalization, retry summaries and checkpoint decisions | Combined POS helper sync and mapping orchestration |
| `integrations/webhook_service.py` — `POSWebhookService` | Explicit merchant routing and tenant-scoped webhook dispatch | Repository/business orchestration in the webhook route |

`services/helpers/pos_integration_service.py` is deleted, without a forwarding facade. All application and test consumers use the new owners. Unused dashboard/sales-forecast audit helpers, constructor-only repository dependencies and obsolete repository writers are removed.

Actual-sales DTOs live in `sales_dto.py`. The old dashboard and sales/forecast DTO modules explicitly export supported aliases; there is one implementation of each model. JSON field names and response models remain stable. Sales PATCH fields now permit omissions, preserving stored values.

At stage 4, root `DashboardService` retained reports. Stage 8 now removes that file; [REPORTING_COSTING_REFACTOR.md](REPORTING_COSTING_REFACTOR.md) describes focused report reads. At stage 4, the root `SalesForecastService` retained forecasts/accuracy and analytics. Stage 5 subsequently removed that root file; forecasting and reporting owners now provide those reads. Stage 8 also retires root Settings/Admin services into identity, restaurant and diagnostic owners. `OrderService` retains dormant native order operations and realtime adapters; its shared order creation and sales recording call the sales owners. OrderService’s remaining consumers are explicit reasons to keep its native-operation implementation until the relevant retirement review. The extracted report/configuration root files are removed.

## Transactions and invariants

Requests own the final commit. Imports and individual ingested orders use savepoints. A failed replacement restores the deleted sales; a failed order rolls back its order/items/modifiers/sales and new mappings before sync continues. Services and sales repositories never commit a request.

Tenant restaurant rows serialize sales/mapping mutations until the caller commits. Current locking reads inspect conflicts, replay identities and mapping rows after this lock, including transactions with an earlier repeatable-read snapshot. This uses the same tenant-row lock as catalog graph mutations, with tenant-before-child lock order. A sync retains this lock after its first order through request completion; long sync windows can block other mutations and should be kept bounded. Moving to background checkpoints is a separate orchestration decision.

External order replay remains `(restaurant_id, external_id)`. A durable `sales_recorded` order-metadata marker prevents a second sales insertion when native completion follows external ingestion. Historical orders are not automatically rewritten or assigned invented provenance. Actual quantities remain whole counts; timestamps are persisted as naive UTC for aware inputs, with explicit restaurant business dates. Manual imports preserve the supplied calendar date. Quantity/channel edits preserve an existing asserted business date.

An imported row does not prove a complete or uncensored business day. Explicit sales observation settings remain the input to forecasting. Current revenue valuation and reporting policy are preserved.

Manual mappings require a current-tenant active menu item. Automatic matching preserves confirmed manual mappings and stores medium-confidence proposals for review. Partially mapped external orders wait for review before creating actual sales; their accepted items cannot permanently hide missing items behind a processed-order marker.

Merchant mappings cannot be reassigned to another tenant. The ORM now declares the merchant/provider uniqueness constraint already present in the existing SQL migration; this does not require a new table migration. Webhooks use the restaurant's stored tier and a nullable system employee instead of hardcoded Full/employee 1.

Sync checkpoints advance only after a fully visited, successful window. Failed/unmapped orders, provider failures and pagination truncation retain the checkpoint for retry. Explicit historical windows never move it backward or skip a gap after an existing checkpoint.

## Provider correction retained with this extraction

The existing Square verification used a simplified, incompatible signature. It now uses Square's documented signature header and base64 HMAC over the configured notification URL and raw body; configure `SQUARE_WEBHOOK_SIGNATURE_KEY` and `SQUARE_WEBHOOK_NOTIFICATION_URL`. Missing configuration fails validation. Identity-only order events retrieve the full order through the adapter before normalization. No live OAuth or provider API calls were made during validation. No additional provider rollout is part of this stage.

Primary references: [Square webhook validation](https://developer.squareup.com/docs/webhooks/step3validate), [order retrieval](https://developer.squareup.com/reference/square/orders-api/retrieve-order).

## Verification

Behavior tests use real SQLite repositories for import conflicts/rollback, tenant edits, mapping lifecycle/review, order persistence/replay, sync recovery and HTTP contracts. Disposable database tests cover concurrent import conflicts, external-order replay and mapping upserts with earlier snapshots. Existing purchasing/catalog/prep/stock concurrency and migration checks are also rerun at integration.

The full database-enabled backend suite passed: **567 passed, 10 skipped**. The sales and integrations packages reached **94% branch-inclusive coverage**. All 18 disposable-database concurrency/migration checks passed, including three new concurrent-sales/mapping cases. Local database validation uses MariaDB 12.2.2 with snapshot isolation disabled; CI's MySQL 8 job remains the production-dialect check. Historical skipped suites are not evidence of correctness and remain tracked work.

Stage 5 subsequently implemented forecasting (see [FORECASTING_REFACTOR.md](FORECASTING_REFACTOR.md)): query/scoring, feature/model/snapshot responsibilities are extracted around the canonical pipeline; redundant Basic implementations are removed and inventory statistics is decoupled from training.

Stage 9 continuation: [backend retirement and organization](BACKEND_RETIREMENT_ORGANIZATION.md) completes domain repository/DTO grouping and the verified source/notes cleanup. Earlier counts and remaining-work descriptions above record that slice’s original snapshot.
