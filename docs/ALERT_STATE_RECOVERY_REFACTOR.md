# Alert state and recovery dispatch

Stage 8 is implemented. The root Alerts service and its unused statistical imports, direct sales repair writes, duplicate activity logger and stale mutation helpers are removed. Existing alert routes, DTO response shapes, severity vocabulary and permission behavior remain supported. No ORM tables or historical records are removed.

## Owners and callers

| Owner | Responsibility |
| --- | --- |
| `alerts/AlertStateService` | Tenant notification recording, reads/counts, acknowledgment, resolution and open-notification refresh. `record_alert` retains the ORM return contract for sales-quality diagnostics; `create_alert` returns normalized operator fields. |
| `alerts/AlertRecoveryService` | Validates the repair target and allowed input, calls the affected domain's canonical mutation, then resolves the notification in the same transaction. |
| `alerts/operator_copy.py` | Pure severity normalization and existing operator copy. Formatting copies the input and omits malformed/nonfinite quantities. |
| `inventory/InventoryDiscrepancyStateService` | Locks and transitions tenant review records linked to the alert, including historical duplicates. It does not write notifications or stock. |
| `sales/SalesMutationService` | Owns sale quantity/channel edits, menu reference validation and business-date preservation. |
| `inventory/InventoryAdjustmentService` | Owns counted-stock reconciliation, signed lot movements and inventory review-flag clearing. |

Routes inject state and recovery separately through `build_service`. Forecasting, sales-quality checks, replenishment and inventory deduction/review workflows now record/refresh/resolve notifications through the state owner. Their detection and stock rules remain in those domains. Scoped repository reads still supply deduplication and review candidates; they do not provide competing alert lifecycle writes.

## Lifecycle and repair contract

- New alerts are `Active`. Severity aliases `high`/`critical` become `urgent`; the public vocabulary stays `info`, `warning`, `urgent`. An omitted role defaults to `system`; an explicit employee must belong to the tenant.
- Open feeds include `Active` and `Acknowledged`. The badge counts only `Active`, preserving current client behavior.
- `Resolved` is terminal. Repeated transitions preserve the resolution timestamp and do not duplicate activity entries. A late acknowledgment cannot reopen an alert or its discrepancy. A resolved legacy alert missing its timestamp is backfilled when explicitly resolved again.
- Refresh updates only message, metadata and optional severity on an open notification. It preserves acknowledgment. A later failure creates a new notification when the previous one is resolved.
- `DataQuality:NullOrZeroQuantity` and `DataQuality:QuantityOutlier` accept finite nonnegative whole sale quantities through the sales validator. `DataQuality:MissingChannel` requires an explicit nonblank channel within the existing length limit. Other payload fields cannot change tenant, menu identity or sale timestamp.
- `Inventory:DeductionFailed` requires a tenant ingredient, existing stock, available lots and an explicit finite nonnegative counted quantity. Alert units are converted to inventory units before reconciliation. Required/available metadata cannot invent a count. Batch-only and ambiguous ingredient/batch repairs remain unsupported; production/prep owns those workflows.
- Missing, foreign and malformed targets or invalid repairs return the existing failure/HTTP 400 contract. An already resolved supported repair returns success without reapplying sales or stock edits, even if the retry payload differs.

## Transactions and locks

Repositories flush; callers commit. Repair and resolution share an outer savepoint. Domain operations may create inner savepoints; any later closure failure rolls back domain changes, linked review state, movements and activity together. Activity recording uses the shared best-effort helper in its own savepoint, so an audit failure does not poison a valid business transaction.

Recovery takes the tenant workflow lock. Inventory recovery then locks stock before discrepancy records and the alert, matching stock-count reconciliation. State transitions lock linked discrepancies before the alert. Mutation lookups refresh existing ORM instances with current locking reads and lock discrepancy identities in ascending order. Inventory recovery rechecks ingredient/batch identity and unit after the alert lock; metadata changed since the initial read cannot redirect a prepared count. This prevents a previously loaded `Active` instance from overwriting a committed resolution under `REPEATABLE READ`.

## Validation

The regression suite covers each public state/recovery operation, pure copy, existing HTTP URLs and response shapes, tenant/reference guards, invalid repair fields, timestamps/business dates, signed lot reconciliation, caller rollback, injected closure failure, audit failure isolation and retries.

Disposable database checks exercise stale acknowledgment, concurrent sale/count recovery, recovery after a committed manual count, count/acknowledgment lock ordering, low-stock resolution after an older snapshot and changed inventory-target metadata. EOD summary checks confirm that alert resolution removes the linked repair target without including another tenant or business date. **Final backend validation: 820 passed, no skips**, including **37 database-enabled checks**. Alert state/recovery, pure copy, linked discrepancy state and their alert/discrepancy repositories reached **95% coverage with branch measurement**; all **13 public state/recovery operations** were entered. The disposable local server was MariaDB 12.2.2/InnoDB with `REPEATABLE READ` concurrency cases; CI retains the MySQL test fixture contract. Lint, formatting, compilation, supported-caller retirement searches, documentation links and the exact **307-module** ownership inventory passed. Web/mobile alert payloads and response types were reviewed; the supported schema shapes remain unchanged.

## Next slice

Stage 9 audits proven-unused facades/wrappers/stubs, groups repositories and DTOs where useful, and consolidates active docs versus historical notes. The ownership CSV remains an exact map of current `app/` Python modules. Dormant ORM mappings need a separate relationship/history/migration audit before any schema retirement.

Stage 9 continuation: [backend retirement and organization](BACKEND_RETIREMENT_ORGANIZATION.md) completes domain repository/DTO grouping and the verified source/notes cleanup. Earlier counts and remaining-work descriptions above record that slice’s original snapshot.
