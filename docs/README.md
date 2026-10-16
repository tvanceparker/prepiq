# Docs Index

## Purpose

This folder has been reset from older point-in-time implementation notes into a cleaner technical documentation set.

The files listed below are now the primary docs set for this repository.

## New Core Docs

- `AUTH_AND_TENANCY.md`
- [IDENTITY_RESTAURANT_REFACTOR.md](IDENTITY_RESTAURANT_REFACTOR.md) — account/role and restaurant configuration owners, atomic batches and concurrent updates
- [REPORTING_COSTING_REFACTOR.md](REPORTING_COSTING_REFACTOR.md) — read-only report owners, distinct valuations and compatibility repairs
- `ARCHITECTURE_OVERVIEW.md`
- `DATA_MODEL.md`
- `SERVICES_INDEX.md`
- `API_SURFACES.md`
- `FEATURE_TIERS.md`

## New Operational Deep Dives

- `EOD_PIPELINE.md`
- [EOD_REFACTOR.md](EOD_REFACTOR.md) — implemented orchestration, background sessions, checkpoints and retry tests
- `FORECASTING_SYSTEM.md`
- `INVENTORY_DEDUCTION_AND_PO.md`
- [CATALOG_PREP_REFACTOR.md](CATALOG_PREP_REFACTOR.md) — implemented catalog/prep ownership, graph locking, and production checks
- [PURCHASING_REFACTOR.md](PURCHASING_REFACTOR.md) — implemented purchasing boundary, behavior changes, and checks
- [INVENTORY_RECEIVING_REFACTOR.md](INVENTORY_RECEIVING_REFACTOR.md) — stock/receiving ownership, transaction rules and checks
- `REPLENISHMENT_POLICY_ENGINE.md`
- [REPLENISHMENT_REFACTOR.md](REPLENISHMENT_REFACTOR.md) — shared recommendations, forecast reads, stock watch and retired root services
- `ALERTS_AND_DIAGNOSTICS.md`
- [BACKEND_RETIREMENT_ORGANIZATION.md](BACKEND_RETIREMENT_ORGANIZATION.md) — domain repositories/DTOs, retired source, notes archive and architecture checks
- [ALERT_STATE_RECOVERY_REFACTOR.md](ALERT_STATE_RECOVERY_REFACTOR.md) — alert lifecycle, domain recovery, atomic repair and retry checks
- `INTEGRATIONS.md`

## New Client Docs

- `FRONTEND_ARCHITECTURE.md`
- `MOBILE_ARCHITECTURE.md`

## Review Guidance

The target domains, ownership boundaries, file structure, and migration sequence are in [BACKEND_DOMAIN_PLAN.md](BACKEND_DOMAIN_PLAN.md). [BACKEND_DOMAIN_OWNERSHIP.csv](BACKEND_DOMAIN_OWNERSHIP.csv) maps every current Python module to its proposed owner or infrastructure/legacy disposition. Read these before the next service extraction.

The current backend cleanup proposal and complete `app/` inventory are in [BACKEND_REFACTOR_PLAN.md](BACKEND_REFACTOR_PLAN.md). It records proposed work, removal candidates, notes cleanup, and the pre-refactor test baseline; it is not a description of changes already implemented.

Suggested reading order:

- core docs first
- operational deep dives second
- client docs third

## Cleanup Status

The prior legacy implementation notes have been retired from `docs/` and replaced by the files listed in this index.

Stage 9 completes the structural domain plan. Current operational notes are indexed in [notes/README.md](../notes/README.md); historical records live in [the archive](../notes/archive/README.md).
