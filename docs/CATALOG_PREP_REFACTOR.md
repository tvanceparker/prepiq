# Catalog and prep refactor

Implemented stage 3 of [BACKEND_DOMAIN_PLAN.md](BACKEND_DOMAIN_PLAN.md), October 10, 2026.

Recipe definitions, scheduled work and physical stock now have separate owners. Catalog defines what a product contains; prep coordinates making it; inventory owns input movements and the produced stock. Both menu and dashboard endpoints use the same menu writer, so changing a price or importing a row cannot follow a second mutation algorithm.

```text
app/services/catalog/
├── menu_service.py          # Menu items, recipe links and menu reads
├── menu_import_service.py   # CSV/XLSX parsing; delegates each row to menu
├── ingredient_service.py    # Ingredient definitions; composes purchasing
├── recipe_service.py        # Recipes, component replacement and lifecycle
├── batch_recipe_service.py  # Batch definitions, dependencies and lifecycle
├── graph_validation.py      # Shared reference, cycle, unit and quantity rules
└── recipe_usage.py          # Canonical expansion used by forecast/deduction

app/services/prep/
├── schedule_service.py      # Scheduled work, status changes and history
├── production_service.py    # Completion identity and inventory coordination
└── planning_service.py      # Canonical dated material demand/recommendations

app/services/inventory/production_service.py  # Physical prepared-stock output
app/utils/activity_logging.py               # Shared audit formatting/recording
```

The old `MenuService` and `PrepService` modules, waste forwarding methods and duplicated dashboard menu writes are removed. All application/test/script consumers use the owning packages. The shadowed first `PrepScheduleCreate` declaration and duplicate recipe-component deletion are also removed. Batch-definition DTOs live in `batch_recipe_dto.py`; explicit exports in `prep_dto.py` retain supported old imports. Existing route prefixes, methods, request schemas, response models and successful JSON shapes are preserved, including dashboard's existing full PUT payload. Web/mobile types need no migration.

## Transaction and concurrency rules

Each multi-step write uses a savepoint. The request/workflow still owns the final commit; services and repositories do not commit the request. EOD's existing stage commits remain unchanged.

Catalog graph changes and prep scheduling/completion first lock the restaurant row through `CatalogGraphRepository`. This serializes these writes within a tenant until the caller commits. The lock prevents simultaneous graph edits from jointly creating a cycle and puts definition edits and production under a consistent lock order. It trades some concurrent write throughput for coherent restaurant-scale operations; an import retains the tenant lock through its request transaction.

Reference, component, parent and mutation queries use current locking reads and refreshed ORM state where required. An earlier repeatable-read snapshot cannot hide a newly committed dependency during unit validation. `BaseRepository.update/delete` expose explicit `for_update` options for these callers; existing callers retain their previous defaults. Read-only usage views do not acquire graph mutation locks.

Prep completion locks its prep identity and checks its existing output lot before consuming anything. It aggregates inputs, invokes canonical inventory consumption, calls `InventoryProductionService`, and marks the prep completed inside one atomic operation. The output receipt uses six-decimal physical stock quantities, consistent lot/summary units and the existing unique prep provenance. Replays do not create output or consume inputs again. Prepared output already summarized in grams receives grams in both the first completion and replay response: producing 1 kg into that stock reports 1,000 g added. The prep's `quantity_prepped` remains expressed in the batch yield unit.

## Intentional corrections

- Updating scalar menu fields or passing `recipes: null` preserves existing recipe links. An explicit empty list clears links.
- Menu writes validate active, tenant-owned recipe references; missing/foreign recipe updates fail rather than creating a replacement recipe.
- Ingredient edits cannot update or reparent another ingredient's supplier offer, including within the same tenant. Purchasing owns offer replacement/deactivation, including rows beyond the old 100-row query limit. Supplier units are now persisted rather than silently discarded by the old DTO.
- Empty batch component lists clear the definition. Omitted components preserve it. Component quantities must be finite/nonnegative and batch yield must be finite/positive.
- Prep history uses the lot belonging to that prep, rather than the latest lot for the same batch recipe.
- Prep creation accepts its supported fields, forces scheduled status and derives a fractional batch count when omitted. Completed production cannot be reopened or deleted through schedule CRUD. Zero-quantity components do not cause a zero-consumption error.
- Menu file imports isolate database failures per row, allowing later valid rows to succeed. Shared activity recording serializes actual ORM columns and isolates failed audit writes from business writes.

Stage 6 follow-up: mixed ingredient/offer edits delegate policy and cadence writes to `ReplenishmentSettingsService`. Inventory statistics use the sales material reader rather than model training. Canonical sales owners replaced dashboard sales writes in stage 4. Recipe costing policies remain a reporting decision. See [REPLENISHMENT_REFACTOR.md](REPLENISHMENT_REFACTOR.md).

## Validation

The integrated backend suite passes **495 tests**, with **11 existing skips**, including **15 opt-in database checks**. Local database checks use an isolated MariaDB 12.2.2 instance with snapshot isolation disabled and no TCP listener. MySQL 8.0 CI remains the production-dialect check and was not run remotely.

Real repository tests cover tenant/offer ownership, invalid references, caller rollback, archived definitions/history, component replacement, menu link preservation, CSV/XLSX parsing, recovery after an actual database constraint failure, prep assignment/filtering/expiry, unit-normalized production and durable replay. HTTP tests exercise the owning services through existing menu, dashboard and prep URLs; a baseline preserves every route's method/path/response-model/status declaration. Existing recipe-expansion, dated material planning, forecast, purchasing, EOD and waste regressions use the migrated owners.

Database checks include concurrent recipe and batch edits that would jointly form a cycle, dependency validation after an older snapshot, production waiting for committed definition edits, deletion after an older snapshot, and the existing receipt, count, draft, consumption, prep completion, planning-lock and migration regressions.

Branch-enabled coverage across catalog, prep and the inventory production receipt is **86% combined** (968 statements, 352 branches). All 33 public methods in those packages are exercised. Remaining gaps include legacy read fallbacks and dependency detail branches, graph/planner error paths and defensive production guards. This is execution evidence, not full backend coverage or exhaustive correctness.

Run the full suite using:

```bash
.venv/bin/python -m pytest tests/ -q
```

Set `PREPIQ_TEST_MYSQL_URL` to a disposable database named `prepiq_validation` to include row/advisory-lock and migration checks. See [PURCHASING_REFACTOR.md](PURCHASING_REFACTOR.md) for the local database configuration.

The next planned slice is stage 4: canonical sales importing/mutation/ingestion, followed by integration orchestration. [BACKEND_DOMAIN_OWNERSHIP.csv](BACKEND_DOMAIN_OWNERSHIP.csv) accounts for all 239 current Python modules.
