# Replenishment extraction (stage 6)

Implemented on `refactor/replenishment-services`, based on the forecasting extraction. This stage gives recommendations and replenishment configuration domain owners while preserving HTTP paths and response fields. EOD's stage orchestration remains the next slice.

## Ownership

| Owner | Responsibility |
| --- | --- |
| `replenishment/preview_service.py` | Choose cached/fresh inputs, preserve forecast provenance, group recommendations for the existing inventory URL |
| `replenishment/material_forecast.py` | Read finalized tenant ledgers, frozen dated material quantities and legacy breakdowns; preserve exact units and dates |
| `replenishment/stock_watch_service.py` | Compute stock health and thresholds without changing alerts |
| `replenishment/recommendation_service.py` | One supplier/stock/decision/pack/explanation assembly used by EOD and previews |
| `replenishment/engine.py` | Evaluate the four existing policies, unit-aware statistical limits, ABC classification and low-stock rules |
| `replenishment/context_builder.py` | Resolve policy, cadence, confirmed inbound and usable inventory using explicit repositories/statistics |
| `replenishment/policy_math.py` | `PolicyCalculator`: existing fresh, stable, recipe-dependent and intermittent quantity rules; explicit recipe readers and safety-stock calculation |
| `replenishment/policy_bootstrap.py` | Infer missing policy settings, preserve existing manual configuration, isolate each ingredient's failure |
| `replenishment/settings_service.py` | Whitelisted ingredient policy and supplier cadence writes; catalog/purchasing adapters delegate these fields |
| `replenishment/policy.py`, `values.py`, `explanation.py`, `lot_projection.py`, `packs.py` | Pure normalization/cadence, formatting, FEFO projection and physical pack contracts |
| `purchasing/suggestion_order_service.py` | Atomic multi-supplier cart creation from flat or internally grouped suggestions |
| `scripts/benchmarks/` | Offline benchmark implementation, original JSON results and interpretation; no production algorithm switch |

The engine's calculation collaborators no longer receive the entire engine. Its decision inputs specify the stock unit rather than relying on a mutable last-decision unit dictionary. Removed forwarding methods, eight engine normalization methods and the unused single-item ABC facade; useful cache behavior tests now exercise the context that decisions actually use. Explanation formatting is a pure function. Catalog definitions, commercial supplier terms, stock mutations and forecast training have separate owners.

## Retired sources

Deleted `app/services/inventory_service.py`, `app/services/reorder_forecast_engine.py`, the old `app/services/reorder/` package and `app/utils/replenishment_policy.py`. Callers and DI use the owning packages directly; no root forwarding facades remain. IngredientRepository's redundant locking getter now uses the same optional current read in BaseRepository. Removed obsolete imports, an unused cadence calculation and duplicate EOD suggestion persistence calls.

The benchmark implementation moved out of the application; the two benchmark evidence files moved out of `notes/` with guide/audit links and generation provenance retained. Other notes dispositions remain in the domain plan. No application schema/table migration is part of this extraction.

## Contracts and intentional corrections

- Existing suggestion, stock-level, last-EOD-date and suggestion-to-cart URLs/DTOs remain. The HTTP cart request accepts flat items; the internal coordinator also supports grouped suggestions. Foreign or mismatched cart references return a client error.
- EOD requires a configured usable supplier. Previews preserve the unspecified-supplier option and their forecast-horizon shelf-life fallback. Those input differences are explicit arguments to shared assembly.
- Forecast/material quantities are in physical units; supplier conversion precedes whole-pack rounding. Existing reserve, MOQ, shelf/max-stock caps, FEFO, confirmed inbound and review gates remain. History/material quality warnings propagate to the item and its explanation.
- Request workflows leave commit/rollback to the caller. Fresh forecasting uses `commit=False` inside a savepoint; failed database work cannot poison frozen-input fallback. An enclosing savepoint prevents a later supplier failure from leaving earlier carts pending.
- Fallback provenance now identifies the selected finalized run. Quality degradation preserves confidence/version. Stock watch uses the restaurant's business date, consistent with ordering.
- The legacy reader's unsupported run-date argument is now implemented. It scopes the forecast origin/completion cutoff, retains every menu's ingredient contribution, uses a half-open horizon and keeps Decimal quantities. Legacy material inputs require review because they lack a canonical frozen snapshot.
- The canonical purchasing writer validates tenant-scoped ingredient/supplier/offer identities and pairings on creation, item additions and offer reassignment. Historical orders with removed mappings retain the existing submission ETA fallback.
- Low-stock alert IDs are compared as numbers. Ingredient locks and current alert reads prevent duplicate identities after an earlier transaction snapshot; missing-policy bootstrap also reads the locked current ingredient before writing.

## Validation

Database-backed tests cover shared EOD/preview quantities and explanations, fractional unit conversions/packs, zero demand, review gates, frozen/legacy windows, multiple menu contributions, tenant isolation, inactive items, request rollback, failed forecast recovery, partial settings edits and atomic mixed catalog/offer edits. Existing policy, FEFO, inbound, supplier cadence and end-to-end ordering regressions remain.

Disposable database tests cover concurrent alert identity and a manual policy committed after bootstrap's earlier snapshot, alongside the existing inventory/purchasing/catalog/sales concurrency and migration tests. Local database validation uses MariaDB 12.2.2 with snapshot isolation disabled; CI uses MySQL 8. No customer database or live provider is involved.

Full backend suite: **628 passed, no skips**, including 20 disposable-database concurrency/migration cases. Branch-inclusive coverage is **90%** across replenishment and suggestion-to-cart creation (decision engine 97%, forecast reader 98%, preview 95%, settings 94%). Remaining uncovered branches include malformed input guards and some degraded inventory/explanation paths; this is not a claim of 100% branch coverage. All 71 public functions/methods in this extraction executed during validation; this includes the empty-demand and prep-component inference cases. Source/import retirement, the exact 271-module ownership inventory, module compilation, changed-owner lint and benchmark/documentation links were checked as well.
