# Inventory and receiving extraction

## Implemented ownership

Stock operations formerly in `InventoryService` now live in focused inventory owners. Supplier and receiving coordination live in purchasing. This gives a stock count, a physical receipt and a commercial order separate dependencies and business rules, while keeping one transaction when they work together.

```text
app/services/inventory/
├── query_service.py          # Stock, movements, lots and usage views
├── adjustment_service.py     # Counts and signed adjustments
├── discrepancy_service.py    # Discrepancy views/history/resolution
├── receipt_service.py        # Normalized physical intake and stock rollup
├── waste_service.py          # Manual waste identity, consumption and history
├── consumption_service.py    # Canonical FEFO allocation and movement recording
├── deduction_service.py      # Recipe/material deduction orchestration
├── statistics_service.py    # Canonical stock/demand statistics
└── quantities.py             # Pure signed-adjustment rules shared by reads/writes
```

Classes coordinate cohesive workflows; pure quantity and note rules remain functions. There is no inheritance-based service split or universal helper/base service. Named movement queries and waste identity/stock locking live in tenant-scoped repositories. Existing repository/model paths remain flat.

`InventoryService` shrank from the original 3,132 lines/72 methods to 910 lines/14 methods. It retains forecast/replenishment views, stock watch, suggestion generation, suggestion-to-draft handoff and their forecast-state helpers. Its constructor retains seven read repositories for planning and one purchasing collaborator; lot/movement/alert/statistics and receiving dependencies are gone. The remaining name/implementation migrates in stage 6.

Inventory routes inject query, adjustment and discrepancy owners; purchasing routes inject order, supplier and receiving owners. `/prep/waste-logs` injects inventory waste directly. Stage 3 migrated the remaining service callers to inventory waste and removed the old `PrepService`. All supported imports now use the canonical inventory/notes package paths; superseded modules and duplicate methods were removed.

## Transactions, quantities and corrections

Purchase-order receiving locks the parent order, then reads its current items/receipt lots. It validates replay and commercial inputs before delegating normalized physical quantity, source, dates and receipt identities to inventory. Physical intake locks the ingredient identity before looking up/creating the stock summary, serializing simultaneous first receipts. One outer receipt savepoint covers every line; a later line failure removes earlier lots and quantity updates. Callers own the final commit.

Counts/adjustments lock the summary and use current locked lot/movement reads. Receipt quantities remain immutable: negative manual-adjustment movements add stock, positive movements remove it. Counts remove FIFO across available lots; ordinary consumption remains canonical FEFO. Conversion failures reject reconciliation rather than treating quantities in incompatible units as interchangeable. Physical receipts and explicit receipt quantities normalize to the database's six-decimal precision before rollup/replay comparison, preventing rounded lots from disagreeing with stock or rejecting an identical retry. Subprecision receipts fail before any stock write.

The extraction also corrects observed boundary bugs:

- An unavailable lot cannot receive an adjustment addition that inflates the stock summary but is absent from usable stock.
- Inventory movement receipts report physical `lot.quantity` with `lot.unit`, rather than pairing supplier-pack/original receipt quantities with a stock unit.
- Lot information supports manual/prepared lots without a supplier mapping. Stock views provide `Uncategorized` for nullable ingredient categories, preserving the required string response field.
- Lot breakdowns convert movement quantities into the lot's unit and support string/enum availability values.
- Alert inventory recovery calls counted-stock reconciliation instead of directly overwriting the summary. Missing stock or failed reconciliation leaves the alert open.
- Unreachable rollback code, displaced imports, duplicate prep imports and stock debug prints were removed where touched.

Manual waste owns its durable retry payload/result and calls canonical consumption. Reusing a key with different values fails; retries with identical values return the existing result. Prepared/raw allocation, expiration policy, attributed cost behavior and tenant scope are preserved.

Purchasing/replenishment DTOs are separate modules with explicit compatibility exports from inventory DTOs. Existing URLs and JSON shapes remain stable; the intentional validation/physical-quantity corrections above need no web/mobile type migration.

## Stage 2 validation

At completion of stage 2, the complete backend suite passed with **468 passed, 11 existing skips and 221 warnings**, including all **10** opt-in database locking/migration checks. The existing skips concern old Basic forecast/H2O tests and an order-service async-context mock; they are not new domain skips. Warnings remain in legacy Pydantic and mock usage and are not treated as proof of correctness.

Stage 2 coverage with branches enabled reported **85% combined** across `app.services.inventory` and `app.services.purchasing` (1,633 statements, 566 branches). Every public method in those packages was exercised. Order service, order serialization, physical receipt and signed-quantity helpers have 100% line/branch coverage; receiving is 97% and supplier management 95% combined. Remaining gaps include legacy discrepancy coercion/fallbacks, movement/prepared-stock view branches, waste history/filtering and consumption error/legacy-stock paths. Coverage is evidence of execution, not exhaustive correctness; no claim of full backend coverage is made.

The database checks include simultaneous first-stock receipts, simultaneous replay of one PO after older snapshots, count reconciliation after another session commits a movement, simultaneous draft edits/totals, submission ETA freshness, consumption identity, prep completion and planning locks. Local MariaDB uses the current-read configuration described in [PURCHASING_REFACTOR.md](PURCHASING_REFACTOR.md); MySQL 8.0 CI was not run remotely.

Real SQLite repository tests exercise caller rollback, whole-receipt rollback after a second-line failure, tenant boundaries, supplier-field restrictions, partial/resumed/conflicting replay, weight/count conversion, physical movement units, count additions/FIFO removal/six-decimal stock, reconciliation failure and waste identities. HTTP tests exercise actual owners and every previous inventory URL's registration. Existing EOD/forecast/reorder/prep regressions use the migrated owners/imports.

Current integrated verification is recorded in [CATALOG_PREP_REFACTOR.md](CATALOG_PREP_REFACTOR.md).

## Remaining work in the domain plan

- Stage 3 is complete; see [CATALOG_PREP_REFACTOR.md](CATALOG_PREP_REFACTOR.md). Prep completion coordinates canonical input consumption and `InventoryProductionService` output receipts. EOD spoilage orchestration remains a later extraction.
- Stage 5 decouples `InventoryStatsService` from constructing `ForecastingEngine` for historical demand. The move preserves its formulas, compatibility class name and existing constructor.
- Stage 6 moves the remaining forecast/replenishment adapter out of `InventoryService` and consolidates EOD/on-demand recommendation assembly.
- Canonical `InventoryConsumption` retains its existing direct, tenant-scoped ORM queries; move those named locking/persistence operations to a repository in a focused follow-up without changing FEFO/retry rules. The deduction owner retains its explicit alert collaborator. These moves do not establish a fully query-free backend service layer.
- Repository grouping, removal of remaining compatibility adapters and the evidence-based notes/archive cleanup follow the domain plan. Historical notes have not been deleted by this extraction.

These are tracked migrations, not additional completed claims. No tables, customer data or migrations were removed.

Stage 6 follow-up: the remaining `InventoryService` is now deleted. Its forecast, stock-watch, recommendation and suggestion-to-cart operations use the focused owners in [REPLENISHMENT_REFACTOR.md](REPLENISHMENT_REFACTOR.md). The original extraction counts above describe stage 2.
