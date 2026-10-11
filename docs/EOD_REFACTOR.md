# EOD orchestration extraction

Stage 7 of [BACKEND_DOMAIN_PLAN.md](BACKEND_DOMAIN_PLAN.md), implemented October 11, 2026.

## Owners

| Owner | Responsibility |
| --- | --- |
| `eod/service.py` — `EODService` | Tenant planning lock, Basic/Full dispatch, stage sequence, durable checkpoints, failure recording and manual force policy. |
| `eod/sales_stage.py` — `SalesDeductionStage` | Read dated actual sales and reconcile them through inventory's canonical recipe usage and movement operations; record stage completion only after successful deductions. |
| `inventory/expiry_service.py` — `InventoryExpiryService` | Lock stock, lots and current movements; write off the remainder after the last usable trading day, including prepared stock. |
| `eod/forecast_stage.py` — `ForecastStage` | Invoke the canonical forecast pipeline, which owns accuracy; restore frozen materials with exact dates, units and decimal quantities. |
| `eod/reorder_stage.py` — `ReorderStage` | Invoke policy bootstrap, classification and the shared recommendation builder; save the result and stage flag together. |
| `eod/suggestions.py` — `SuggestionStore` | Persist complete recommendation snapshots and restore review constraints for retry. Legacy rows without snapshots remain review-only. |
| `eod/purchase_order_stage.py` — `PurchaseOrderStage` | Group eligible saved recommendations, supply EOD run/supplier identity and system context, and call canonical purchasing. |
| `eod/query_service.py` — `EODQueryService`; `eod/summary.py` | Tenant-scoped summary reads and pure status, downstream trust and guidance formatting. Summary requests construct no forecasting or replenishment engines. |
| `eod/runner.py` | Business-date scheduling, scheduler cursor updates and independently owned background sessions. |

These are composed collaborators. Forecast selection, recommendation arithmetic, recipe expansion, physical consumption and purchase-order lifecycle rules remain with their existing domain owners. EOD repositories stay in the current repository layer; table definitions and migrations are unchanged.

## Checkpoints and recovery

Default background runs retain a connection-owned tenant planning lock across all commits. Full runs commit:

1. The running ledger, so status is visible while the job executes.
2. Sales successes and discrepancies. Shortfalls stop the pipeline with sales incomplete; already committed movement identities protect successful items on retry.
3. Expiry write-offs. There is no new spoilage flag: locked lot status and committed movements make replay safe.
4. Canonical forecast outputs and forecast completion. The pipeline owns both accuracy passes.
5. Complete recommendation snapshots and reorder completion, including an explicitly empty result.
6. Purchase-order writes, suggestion-to-order links and PO completion.
7. Finalization.

A failed stage rolls back its uncommitted changes, reloads the ledger and records the failing stage. A fresh service resumes completed stages from durable state. A lost final commit acknowledgement leaves an already durable successful outcome intact. This is retry-safe orchestration; external delivery remains subject to failure and retry.

`commit=False` uses an attempt savepoint and never commits or rolls back the caller's transaction. Failure rolls back EOD work inside that savepoint while preserving preceding caller work. Success stays uncommitted for the caller. The caller remains responsible for committing promptly; the job lock ends when the method returns.

Only manual triggers can force a rerun. Force resets EOD stage flags; inventory movement identities, frozen canonical forecasts and existing EOD order identities remain authoritative. A normal replay of a finalized run preserves its warnings and timestamps and reports zero new work.

## Deliberate corrections

- PO retries read the saved recommendation set. A completed empty result remains empty even if stock or policies subsequently change. A new empty reorder result clears older saved rows. Force is the explicit workflow for rerunning EOD stages.
- The canonical forecast pipeline already evaluates rolling and daily accuracy; EOD's duplicate evaluations were removed. Forecast/accuracy failures stop the forecast stage and retain earlier stock checkpoints. Optional policy bootstrap uses savepoints, so database failures can be recorded without poisoning later work.
- Invalid force/tier inputs are rejected before ledger mutation. An invalid scheduler force request cannot downgrade a finalized date.
- Manual background tasks receive tenant/user/date values and open their own session. Scheduler discovery and each restaurant's execution use separate sessions, so one restaurant's rollback does not expire the discovery rows for other restaurants.
- Zero grace means zero minutes. Overnight service belongs to its opening date. DST folds choose the later close; nonexistent spring close times choose the instant after the gap. Successful scheduler cursors only advance, and a failed date stops that restaurant's later dates.

## Retired source and preserved contracts

Deleted `app/services/eod_service.py` and `app/utils/eod_runner.py` after migrating bootstrap, dependencies, routes and tests. Removed the unused prep-incomplete alert loop, sales-existence wrapper, real-time-mode wrapper, duplicate accuracy passes and recipe/repository construction, and both mutable suggestion lists. No compatibility facade remains.

`GET /api/v1/eod/finalize` remains an asynchronous launch with the same response fields and force input. `GET /api/v1/eod/summary` retains status, forecast trust, counts, repair targets, stage names, historical review rules and guidance. No client type changes are required. Dormant source, unrelated historical notes and schema exports remain for the later retirement audit.

## Validation

See `tests/eod_orchestration/` for real persisted failures after every stage and commit checkpoint, caller transactions, partial sales repair, frozen packs after configuration edits, summary warnings, background session ownership, overnight/DST scheduling, tenant failure isolation and database concurrency. Existing EOD, inventory, forecasting, replenishment and purchasing regressions also run in the full backend suite. Full backend validation: **665 passed, no skips**, including **22 database-enabled concurrency/migration checks**. The local disposable server was MariaDB 12.2.2/InnoDB with repeatable read and `innodb_snapshot_isolation=OFF`; CI uses MySQL 8. The concurrency DDL fixture now preserves native `Text` columns so complete purchase-order review notes are exercised. No live application database was used.

Coverage for `app/services/eod/` and inventory expiry: **92% with branch measurement**, with all **23 public operations entered**. Formatting, changed-owner lint, compilation, supported-import retirement searches, documentation links and the exact **280-module** ownership inventory passed.
