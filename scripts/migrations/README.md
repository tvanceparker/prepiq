# Migration context

Current SQLAlchemy mappings under `app/db/models/` define the backend's runtime schema contract. This directory contains historical/manual schema changes and seed scripts; there is no complete automatically applied migration chain. Duplicate numeric prefixes and alternative POS/device migrations are existing history, not an ordered installer.

For an existing database, compare its schema with the current mappings and the feature migration's preconditions before applying the relevant change. Startup registers ORM models and starts EOD scheduling; it does not apply migrations or create production tables. The obsolete synchronous `app/db/init_db.py` entry point is retired. Disposable test fixtures create their own schemas; the MySQL fixture requires the `prepiq_validation` database.

## Authentication history

The useful context from the old auth migration note is:

- `001_add_device_management_fields.sql` adds device health columns and renames `device_fingerprint` to `fingerprint_hash`. `0005_add_device_fingerprint.sql` represents another historical fingerprint change, so the applicable script depends on the existing schema. Current registration persists a SHA-256 fingerprint hash.
- `002_add_mfa_prep_fields.sql` adds preparatory MFA columns; it does not implement MFA authentication in the current application.
- `003_create_token_blacklist_optional.sql` creates optional revocation storage. Current auth does not consult a blacklist; logout clears the refresh cookie and records activity.

Current auth behavior and manual checks are documented in [Auth and tenancy](../../docs/AUTH_AND_TENANCY.md). The original migration narrative remains [archived](../../notes/archive/auth/auth_migrations.md).

## Operational contracts

Purchasing receipt identity, discrepancy history, forecast snapshots and food-waste contracts have their own migration files and focused database tests. The active [launch gates](../../notes/launch-signoff.md) track release evidence. Archived exports under `notes/archive/database/` describe old snapshots and are retained as investigation evidence; they do not replace mappings or migration review.

## Current schema audit and approved repairs

Use `scripts/audit_database.py` for a read-only JSON comparison against current mappings. Its optional `--snapshot` captures column metadata, and `--apply` runs only the idempotent `0017_add_traffic_count.py` addition and `0018_allow_nullable_employee_login_code.py` nullable-only widening; it never applies this historical directory as a chain or rewrites other differences. See [Database schema audit](../../docs/DATABASE_SCHEMA_AUDIT.md) for the command, scope, exit codes and remaining manual review items.
