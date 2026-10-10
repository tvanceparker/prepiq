# Purchasing Service Refactor

## Implemented boundary

Purchasing is organized by business responsibility rather than frontend page. Order creation and editing share the same draft rules and totals regardless of which screen calls them.

```text
app/services/purchasing/
├── order_service.py     # PurchaseOrderService: reads, drafts, non-receipt statuses
└── serialization.py     # Order/item responses and receipt variance classification
```

`app/api/v1/purchasing_routes.py` injects `PurchaseOrderService` through `build_service`. Seven read/draft endpoints retain their `/api/v1/inventory/purchase_orders` URLs and existing DTOs. Web and mobile require no contract migration.

Inventory still owns physical receiving, stock movements, lots, supplier management, and reorder suggestions. Its status handler dispatches `delivered` to receiving and delegates other statuses to purchasing. Suggestion-to-order orchestration delegates each draft creation to purchasing, preserving review context and packaging. EOD's existing receipt, reorder, and commit boundaries remain in place.

This extraction removes 13 purchasing methods from `InventoryService`, including duplicate list/detail serialization and repeated item-total calculations. It also removes unused imports, an unused item accumulator, and a duplicate inventory-repository assignment. The notes envelope helper remains in its existing shared location because EOD and other services still use it.

## Rules and intentional corrections

- Every draft mutation requires `cart`. Add/update now enforce the same restriction as remove/delete; submitted, delivered, and cancelled orders reject these edits with HTTP 400.
- Creating and adding items share one item builder. Adding an item now preserves `pack_quantity` and `pack_count`.
- Totals sum persisted line amounts using decimal arithmetic before returning the existing float DTO fields. Creation therefore agrees with the database's two-decimal line precision, as subsequent edits do, rather than returning an unrounded pre-persistence total.
- Purchasing mutations use savepoints. The request or background caller owns the final commit. A failed item or total write rolls back that operation, and creation can join an already active transaction.
- Mutations lock the tenant-scoped parent order first. Item edits, total rebuilds, and submission ETA calculations use current locking reads, so a pre-existing repeatable-read snapshot does not overwrite an intervening edit or omit newly committed items.
- Order/item lookups enforce tenant scope and item-parent ownership. Existing reference-input validation rules are unchanged.
- Delivered status requires physical receiving. Purchasing cannot mark delivery through a status-only write.
- List/detail share serialization, including notes, stale ETA warnings, packaging, receipt variance, and legacy receipt-lot quantity fallback. Read-only detail retrieval no longer locks receipt lots.

## Validation

`tests/purchasing/` covers every purchasing service method and shared serializer, including HTTP contracts, missing entities, tenant/parent scope, every non-draft mutation, submission ETA, persisted precision, packaging, notes/review context, partial updates, rollback after partial writes, and suggestion-to-draft delegation in a shared transaction. Receipt regressions remain in `tests/inventory/test_purchase_order_receipt.py`.

The complete backend run passed with **426 passed and 11 existing skips**, including all eight database locking and migration checks. The purchasing service and serializers have **100% line and branch coverage** (160 statements, 40 branches). This coverage statement concerns the extracted package, not the entire backend. No purchasing tests are skipped.

Three added database checks in `tests/food_waste/test_mysql_concurrency.py` exercise simultaneous additions, simultaneous quantity/price edits, and submission after another session commits new items. They establish older snapshots explicitly under `REPEATABLE READ`.

Run the backend suite:

```bash
.venv/bin/python -m pytest tests/ -q -ra
```

To include row-lock and migration checks, set `PREPIQ_TEST_MYSQL_URL` to a disposable database named `prepiq_validation`. The existing CI workflow uses MySQL 8.0 and runs the entire backend suite. The local checks used an isolated MariaDB 12.2.2 instance with `innodb_snapshot_isolation=OFF` and no TCP listener. That setting permits current locking reads; MariaDB's snapshot-isolation mode instead rejects records changed since the transaction's snapshot ([MariaDB variable documentation](https://mariadb.com/docs/server/server-usage/storage-engines/innodb/innodb-system-variables)). MySQL 8.0's `FOR UPDATE` uses current reads ([MySQL locking-read documentation](https://dev.mysql.com/doc/refman/8.0/en/innodb-locking-reads.html)). MySQL 8.0 CI remains the production-dialect check; this task did not run CI remotely.

No schema migration is needed for this extraction.
