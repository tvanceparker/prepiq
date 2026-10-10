# Purchasing service refactor

## Implemented boundary

Purchasing owns commercial commitments rather than frontend pages. The package now contains:

```text
app/services/purchasing/
├── order_service.py       # Reads, drafts, non-receipt statuses and shared totals
├── supplier_service.py    # Supplier/offer management and purchasing views
├── receiving_service.py   # Order receipt validation, replay and inventory coordination
├── serialization.py      # Order/item responses and receipt variance
└── notes.py               # Notes/review-context envelope shared with EOD
```

`purchasing_routes.py` injects these owners through `build_service`. All 17 purchasing/supplier/status/receipt handlers retain their existing `/api/v1/inventory` URLs and JSON fields. Purchasing DTOs now live in `purchasing_dto.py`; inventory DTOs explicitly re-export supported old names. Web/mobile require no contract migration.

`PurchaseOrderReceivingService` validates and locks the order, resolves supplier packs for manual intake, uses the frozen order-line unit for PO receipts, and calls `InventoryReceiptService` with normalized physical inputs. Inventory owns unit conversion, physical lots and the stock summary. A PO quantity is already an amount in its frozen line unit: receiving must not multiply it by today's pack size again.

EOD and suggestion-to-draft adapters call the same `PurchaseOrderService.create_purchase_order`. EOD supplies its planned order date, automation marker and review context; it retains its stage commits, existing-order retry lookup and written-suggestion ledger. Duplicate EOD line creation and total arithmetic are removed.

## Rules and intentional corrections

- Draft mutations require `cart`; submitted, delivered and cancelled orders reject edits with HTTP 400.
- Create/add share one item builder, including `pack_quantity` and `pack_count`. Totals sum persisted two-decimal line amounts using Decimal, then return existing float DTO fields.
- Mutations use savepoints. The request/background caller owns final commit. A failed operation rolls back its writes and can join an active transaction.
- Parent orders lock before draft edits or receiving. Item edits, total rebuilds, submission ETA and receipt replay use current locking reads, so earlier repeatable-read snapshots do not omit intervening writes.
- Order/item operations preserve tenant scope and item-parent ownership. Delivered status dispatches physical receiving; a status-only update cannot mark delivery.
- Receiving rejects unknown/duplicate receipt lines, nonpositive/nonfinite quantities, supplier offers for the wrong ingredient and explicit replay quantity/date changes. Explicit quantities normalize to the stored six-decimal precision before writes/replay comparison; subprecision quantities fail. Omitted replay quantities continue to accept the existing receipt; legacy lot-quantity fallback remains supported. Mixed pre-existing receipts can resume.
- Supplier/offer writes copy their input, validate tenant-scoped references and reject identity/private/unknown fields. Supplier mutations now join active transactions rather than opening conflicting top-level transactions; unreachable rollbacks were removed.
- List/detail share formatting, including notes, stale ETA warnings, packs and receipt variance. Read-only detail retrieval does not lock receipt lots.

The purchasing operations formerly in `InventoryService` are extracted. The catalog's mixed ingredient/supplier adapter now delegates replacement and deactivation to `SupplierService`. Offer identities must belong to the edited ingredient and tenant. See [CATALOG_PREP_REFACTOR.md](CATALOG_PREP_REFACTOR.md) for this stage 3 follow-up; ingredient policy and cadence fields now delegate to the replenishment settings operation (stage 6).

## Validation

Tests cover every public purchasing workflow and the shared serializers, with real repository tests for tenant/parent scope, draft restrictions, persisted precision, packaging, notes/review context, supplier cadence, input ownership, full/partial/resumed receipts, conflicting replay and rollback after partial writes. HTTP checks exercise the actual extracted owners and verify every previous inventory URL is registered once.

Stage 2 suite results and inventory coverage are recorded in [INVENTORY_RECEIVING_REFACTOR.md](INVENTORY_RECEIVING_REFACTOR.md); current integrated results are in [CATALOG_PREP_REFACTOR.md](CATALOG_PREP_REFACTOR.md). The initial order-service/serializer foundation had 100% line and branch coverage; that historical number does not describe the expanded purchasing and inventory packages.

Run the backend suite:

```bash
.venv/bin/python -m pytest tests/ -q -ra
```

Set `PREPIQ_TEST_MYSQL_URL` to a disposable database named `prepiq_validation` to include real row/advisory locking and migration checks. The local checks use isolated MariaDB 12.2.2 with `innodb_snapshot_isolation=OFF` and no TCP listener; CI uses MySQL 8.0. MySQL 8.0 CI remains the production-dialect check and was not run remotely in this task. The setting permits current locking reads rather than MariaDB's snapshot-conflict rejection ([MariaDB documentation](https://mariadb.com/docs/server/server-usage/storage-engines/innodb/innodb-system-variables), [MySQL locking reads](https://dev.mysql.com/doc/refman/8.0/en/innodb-locking-reads.html)).

No schema migration is needed for this extraction.

Stage 6 follow-up: `SuggestionOrderService` now owns multi-supplier cart creation with one enclosing savepoint. `PurchaseOrderService` rejects foreign and mismatched ingredient/supplier/offer references on new drafts, added items and offer reassignment. Historical drafts with removed mappings retain their existing ETA fallback. See [REPLENISHMENT_REFACTOR.md](REPLENISHMENT_REFACTOR.md).
