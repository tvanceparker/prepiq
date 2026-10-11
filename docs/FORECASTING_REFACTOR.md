# Forecasting extraction

Stage 5 of [the domain plan](BACKEND_DOMAIN_PLAN.md). Sales/integrations was integrated first on `refactor/backend-services`; this stage builds on that commit.

## Implemented owners

| Owner | Responsibility |
| --- | --- |
| `forecasting/pipeline.py` — `ForecastingEngine` | Tenant planning lock, run ledger, recovery, per-item orchestration and frozen material outputs |
| `forecasting/basic_service.py` — `BasicForecastService` | Basic entry point into the same pipeline, with caller-owned commit and no ordering |
| `forecasting/features.py` | One calendar_v1 predictor schema for training and inference; rejects legacy predictors requiring unavailable future inputs |
| `forecasting/strategies.py` | Pure history preparation, baseline/intermittent/zero calculations and strategy selection |
| `forecasting/training.py` | H2O training from an observable frame, chronological validation split and model persistence; no database session |
| `forecasting/accuracy_service.py` — `ForecastAccuracyService` | Observable-outcome scoring and accuracy persistence, independent of model initialization |
| `forecasting/persistence_service.py` — `ForecastPersistenceService` | Versioned forecast headers and exact daily quantities; no request commit |
| `forecasting/query_service.py` — `ForecastQueryService` | Forecast views and authoritative finalized-run state |
| `forecasting/accuracy_query_service.py` | Persisted accuracy views and the existing raw-data diagnostic |
| `forecasting/contract.py`, `snapshot.py`, `serialization.py`, `metrics.py`, `model_store.py` | Canonical state policy, lossless run snapshots, strategy metadata, metrics and tenant/item model artifacts |
| `catalog/material_demand_service.py` — `MaterialDemandService` | Dated gross material expansion from menu/recipe/batch definitions, shared by actual sales and forecasts |
| `sales/material_usage_service.py` — `SalesMaterialUsageService` | Sales-derived ingredient usage fallback for inventory statistics; explicit business-date anchor |
| `reporting/sales_analytics_service.py` — `SalesAnalyticsService` | Existing sales reports and supplier-cost valuation extracted intact from the mixed service |

The reporting extraction is necessary to delete the mixed sales/forecast root service. At that extraction it did not finish stage 8. Configuration and reporting are now extracted; [REPORTING_COSTING_REFACTOR.md](REPORTING_COSTING_REFACTOR.md) documents the retained distinct costing policies. Alert recovery remains.

## Removed code and callers

Removed root files `forecasting_engine.py`, `forecasting_engine_basic.py` and `sales_forecast_service.py`; removed the forecast contract/snapshot/metrics/model-path files from `services/utils/`. Application, script, test and HTTP dependency imports use the new owners; no forwarding facades or inheritance splits remain.

The old Basic file had a canonical `run()` adapter surrounded by a second unused training/feature/scoring implementation. Only its supported run workflow survives, under `BasicForecastService`. Old tests for that retired implementation are replaced by canonical persistence, scoring, calendar schema, trainer and Basic-entry tests. Forecast-error/observed-lag feature expectations are intentionally retired: they conflict with the existing calendar_v1 pipeline. Seven skipped legacy tests disappear with their obsolete implementation, not by declaring them correct.

The no-op `initialize()` method and its callers, uncalled forecast wrapper/metadata logger and unused SMAPE helper are removed. Uncalled weather enrichment is removed from the engine: calendar_v1 does not consume weather. Transport adapters remain separately reviewable integration code. The uncalled gross batch-prep suggestion helper is removed; supported date-aware net production planning already uses `PrepPlanningService`.

Inventory statistics constructs a sales material-usage reader, never the forecasting engine. A subprocess import check verifies that importing statistics does not import H2O or the pipeline. Actual usage remains a fallback inferred from current recipes, distinct from persisted physical consumption.

## Preserved invariants and intentional correction

- The existing planning lock, ledger recovery, stage ownership, commit options and frozen replay behavior remain. Material snapshots retain exact Decimal quantities, dates and item identity even if recipes later change.
- Sales queries and aggregation use business dates, with an explicit `as_of_date` for statistics/scoring. Statistics caches remain keyed by both window and anchor date.
- Training and inference use the same calendar columns; chronological validation, the 20-row minimum, model manifests and future-artifact rejection remain. Predictor failures retain fallback behavior.
- Accuracy writes require complete/closed observations and forecasts issued before the measured day. Unknown, missing and censored days are excluded. Verified zero-sales days remain observable; aggregate MAPE/WAPE are undefined when actual demand is all zero. Daily legacy percentage conventions remain unchanged.
- Forecast persistence creates new versions and keeps historical daily breakdowns, including six-decimal fractional predictions. The caller commits or rolls back.
- Existing HTTP paths, DTO fields, Basic/Full gating and financial reporting formulas remain. The raw accuracy endpoint remains its existing diagnostic calculation; it is not the authoritative observable-outcome scoring used for retraining.

One strategy bug was exposed when replacing mocks with actual calculations: `0.0` intermittency was treated as missing by `value or 1.0`. A measured zero now stays zero, allowing steady demand to select the baseline path. This can intentionally change fallback forecasts for dense demand. Explicit regression cases cover zero, sparse history, recent demand and cold starts.

## Verification

The full database-enabled backend suite passed: **595 passed, no skips**. The extracted forecasting/material/reporting modules reached **86% branch-inclusive coverage**; the canonical pipeline itself is **65%**, so recovery and predictor branches still have coverage gaps. Every surviving public operation in the measured modules executed during validation. All 18 disposable-database concurrency/migration checks also passed. Tests exercise real repositories for material quantities/units, sales dates, tenant isolation, accuracy replay/zero/censored outcomes, forecast versions and caller rollback. Predictor transport is replaced at its boundary for training success, failure and invalid prediction shapes. Existing frozen Basic/Full replay, EOD, replenishment and HTTP contract checks also run.

The remaining database dialect limitation is unchanged: local disposable validation uses MariaDB 12.2.2 with snapshot isolation disabled; CI validates MySQL 8. No live provider calls or customer database changes are part of this extraction.

Stage 6 is replenishment: move recommendation/context/policy/projection ownership out of the reduced root inventory service and share on-demand/EOD assembly.
