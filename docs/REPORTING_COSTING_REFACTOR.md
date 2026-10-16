# Reporting and costing extraction

Implemented October 11, 2026 on `refactor/reporting-costing`, based on configuration extraction `5a37897`. This completes reporting in stage 8 of [BACKEND_DOMAIN_PLAN.md](BACKEND_DOMAIN_PLAN.md). Alert state/recovery extraction remains before stage 9 retirement and organization.

## Owners

| Owner | Responsibility |
| --- | --- |
| [DashboardQueryService](../app/services/reporting/dashboard_query_service.py) | Basic/Full overview assembly from tenant-owned stock, schedules, forecasts, sales and delivery reads. |
| [QuickAnalyticsService](../app/services/reporting/quick_analytics_service.py) | Current/previous business-date windows and a batch menu lookup. |
| [LiveOperationsQueryService](../app/services/reporting/live_operations_query_service.py) | Existing legacy live snapshot; optional database reads use independent savepoints. |
| [SalesAnalyticsService](../app/services/reporting/sales_analytics_service.py) | One shared source loader for supported sales summaries, patterns and margin reports. |
| [ProfitAnalyticsService](../app/services/reporting/profit_analytics_service.py) | Purchase-spend trends, current dish estimates and the registered legacy raw-sales read. |
| [WasteAnalyticsService](../app/services/reporting/waste_analytics_service.py) | Bounded waste/spoilage reads, explicit valuation and summary assembly. |
| [Costing policies](../app/services/reporting/costing.py) | Separate current recipe, latest purchase and current lot-offer price-selection rules. |

Pure summary, pattern, margin, dashboard-section, profitability and waste calculations live beside these owners. They receive report values rather than a service/engine/session. The margin reports share cost aggregation and financial formatting. Query composition lives in [ReportingCostRepository](../app/repositories/reporting/reporting_cost_repo.py), [DashboardReportingRepository](../app/repositories/reporting/dashboard_reporting_repo.py) and [WasteReportingRepository](../app/repositories/reporting/waste_reporting_repo.py). These repositories extend the existing tenant repository pattern; reporting queries never repair catalog, forecast, purchasing or inventory state.

## Cost definitions retained separately

| Report | Price and quantity definition |
| --- | --- |
| Sales margins | Active current offers: first preferred, otherwise first offer; legacy zero-preferred fallback remains. Direct raw recipe quantities only; prepared components are excluded. Current menu price estimates revenue. |
| Dish profitability | Latest PO row per raw ingredient by actual-delivery date, otherwise order date. Explicit unit price, including zero, precedes total-price/ordered-quantity fallback. Supplier fallback includes inactive offers and retains the existing preferred/negative-priority replacement rule. Direct raw batch inputs produce whole-batch costs; recipe/direct menu batch usage multiplies those costs. |
| Waste | Current active price on the movement's owned lot offer, otherwise preferred/lowest-priority active offer. A zero lot price remains zero. Prepared waste remains unpriced, rather than using a colliding raw ingredient ID. |
| Full dashboard stock estimate | Current preferred/lowest-priority active offer multiplied by stock converted into that offer's unit. Missing offers and unsupported conversions contribute zero; unsupported conversions emit a warning. Prepared stock is excluded. This replaces a broken calculation referencing nonexistent stock and ingredient-price columns. |

The first three retain their legacy arithmetic, units and rounding; this extraction does not introduce unit conversion, recipe portion scaling, nested batch costing or batch-yield division into those reports. Their differing results are intentional compatibility definitions, not one interchangeable accounting calculation. For the test dish, current supplier recipe cost is **4.00**, latest-PO raw cost is **3.50**, and whole-batch usage adds **4.20**. Waste on its original offer costs **4.00 per recorded unit**, while the current preferred offer costs **8.00**.

Dish date parameters remain response metadata; they do not select historical price snapshots or restrict menu items. PO prices/spend retain existing status eligibility, including pending/cancelled rows. Dish profitability includes inactive local menu items; sales analytics excludes them. Dish averages remain unweighted means of rounded item results. Purchase-spend series still group by ingredient, so supplier/unit metadata comes from the first eligible ordered row; quantities from different units are not normalized. Waste quantities across different units remain a raw sum, and waste windows use movement timestamps, not business-date attribution. These limitations require a separate policy/API decision before changing financial results.

Ambiguous PO-date ties now resolve by order ID and then item ID descending. Offer encounter order is explicit by offer ID. Malformed references to foreign parents, ingredients, suppliers, recipes, batches and menu items cannot borrow their labels or prices.

## Repairs and preserved contracts

Removed root `dashboard_service.py`, `profit_analytics_service.py` and `waste_analytics_service.py` after migrating their supported callers. Caller searches also allowed removing the unused supplier-price alias, clocked-staff helper and timestamp-only sales-range helper after their report consumers moved. EOD price reads and catalog/replenishment recipe/supplier helpers retain supported callers. No forwarding facades, ORM removals or schema migrations were added. The registered raw-sales endpoint remains supported. Existing URLs, DTOs, tier behavior and web/mobile response types are retained; Full/legacy `pro` URL names remain compatible.

Dish batch costing now reads `reference_id` with the raw component discriminator; the obsolete `ingredient_id` column had caused failure before any report could complete. Full overview now uses actual `quantity_on_hand`, `min_stock_level`, batch names, prep schedules, forecast quantities, sale quantities and PO IDs, and populates every required `ProDailyOverviewOut` field. Delivery queries select supplier names explicitly, avoiding async lazy-loading failures. Stock thresholds retain the old intended quarter-minimum/minimum classification; they are a dashboard summary, not replenishment policy evaluation. Prep completion rate is the fraction of today's valid tasks marked completed; counts exclude malformed foreign batch references. Existing integer dashboard quantities retain integer DTOs.

Quick analytics uses canonical sales business dates, including overnight sales. Order/customer counts remain quantity approximations, and live-operation pace/kitchen/hourly values retain existing placeholders. Basic overview retains latest-per-item forecasts, current menu-price revenue and unweighted item MAPE; this is not conversion to the separate finalized-run forecast-state contract. The top-five result now stops at five. Prepared waste is labeled by its scoped batch and uses a `batch:<id>` breakdown key; raw ingredient keys keep their existing string IDs. Invalid date windows/granularity now consistently return HTTP 400, including empty result sets.

## Validation and continuation

[tests/reporting](../tests/reporting) covers populated/empty responses, exact valuation differences, zero/missing prices, deterministic PO ties, inactive fallback eligibility, direct/prepared/malformed references, weighted spend buckets, unit-aware dashboard estimates, overnight dates, multi-day normalization, aggregation rounding/order, current/previous windows and optional-source failure recovery. HTTP tests exercise all existing report URLs and reject invalid inputs. SQL observation verifies report reads emit no application writes or service commits.

The production-dialect check exercises window ranking, ownership joins, purchase-spend aggregation and populated profitability alongside dashboard/waste reads. Local validation uses disposable MariaDB 12.2.2/InnoDB; CI uses MySQL 8. Test DDL omits foreign-key constraints, deliberately allowing malformed-reference tests; this verifies query ownership, not production schema enforcement. No live application database is used.

**Final backend validation: 746 passed, no skips**, including **28 database-enabled checks**. Reporting services, calculations and their query repositories reached **98% coverage with branch measurement**; all **20 public reporting/valuation operations** were entered. An additional 26 comparisons against the original sales implementation preserved result values, rounding, ordering and shapes. Changed-owner lint/formatting, compilation, supported-caller retirement searches, documentation links and the exact ownership inventory passed. Existing sales/dashboard route snapshots remain unchanged; web/mobile interfaces were reviewed and no response-schema change required client code edits. The ownership inventory covers **303 current application Python modules**. Next: split alert recovery dispatch from alert recording/listing/acknowledgment/resolution, then perform stage 9 repository/DTO grouping and evidence-based source/notes retirement. Historical extraction documents retain their original counts and link forward to this continuation.


Continuation: alert state and recovery dispatch are now extracted; see [ALERT_STATE_RECOVERY_REFACTOR.md](ALERT_STATE_RECOVERY_REFACTOR.md). Its validation totals and ownership count supersede this slice’s snapshot. Stage 9 retirement/organization is next.

Stage 9 continuation: [backend retirement and organization](BACKEND_RETIREMENT_ORGANIZATION.md) completes domain repository/DTO grouping and the verified source/notes cleanup. Earlier counts and remaining-work descriptions above record that slice’s original snapshot.
