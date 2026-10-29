# Database schema audit and approved repairs

`app/db/models/` defines the runtime mapping contract. The historical files in `scripts/migrations/` are not an ordered installer. Do not run the entire directory against an existing database.

The audit tool compares table/column presence, MySQL column types and nullability against all current ORM mappings. It reads schema metadata, never application rows. It does not audit indexes, foreign keys, defaults, collations, data quality or tenant isolation. Integer display widths and Boolean spelling are normalized; integer ranges/signedness, decimal precision/scale, enum labels and string lengths remain visible. An ORM `String()` without a declared length accepts any reflected VARCHAR length without inventing one.

Run from the repository root:

```bash
.venv/bin/python scripts/audit_database.py
.venv/bin/python scripts/audit_database.py --env-file local.env
.venv/bin/python scripts/audit_database.py --snapshot data/schema-audit/before.json
```

The default dotenv file is `local.env` when present, otherwise `.env`. Existing process environment variables take precedence. Connection URLs use SQLAlchemy's structured URL builder so special characters in passwords are escaped. JSON output and sanitized failures omit credentials, connection values and application rows.

Exit status is `0` when no mapped-contract differences are found, `2` when differences remain, or `1` when the audit fails. Extra unmapped tables and columns are listed for review and are never deleted. Type differences are review evidence, not generated migration instructions: MariaDB may expose JSON storage as LONGTEXT, for example, and wider live VARCHAR columns can be compatible. The tool deliberately does not infer or modify JSON validation constraints.

`--snapshot` saves a column metadata snapshot before any repair and refuses to overwrite an existing file. It contains types and nullability only; it is not a restorable database backup. Snapshots under `data/` are ignored by Git.

## The automatic repair allowlist

```bash
.venv/bin/python scripts/audit_database.py --apply --snapshot data/schema-audit/before-approved-repairs.json
```

`--apply` invokes only [0017_add_traffic_count.py](../scripts/migrations/0017_add_traffic_count.py) and [0018_allow_nullable_employee_login_code.py](../scripts/migrations/0018_allow_nullable_employee_login_code.py). Both mapping contracts are checked before either repair can run. The 0017 repair requires the current mapping to declare `traffic_data.traffic_count` as nullable INT and requires `traffic_data` to already exist. A database-scoped advisory lock protects the presence check and addition. The migration adds exactly this column when absent:

```sql
ALTER TABLE `traffic_data` ADD COLUMN `traffic_count` INT NULL;
```

For 0017, an existing column is left untouched, including any unexpected type or nullability. The 0018 repair requires an existing integer `employees.login_code` column and makes it nullable to match the optional employee-create contract. It retains the live integer declaration, default, comment, column position and indexes; unsupported declarations require manual review. It never rewrites login-code values. An already-nullable column is left untouched.

Both repairs use database-scoped advisory locks and are idempotent. They do not backfill or change rows, create tables, drop anything, or run historical migrations. All other nullability and type differences are reported without modification. MySQL DDL commits implicitly, so successful changes are not protected by a surrounding application rollback.

## Local verification, 2026-10-28

The read-only pre-repair scan found all 51 mapped tables among 56 live tables and exactly one missing mapped column: `traffic_data.traffic_count`. Column metadata was captured under `data/schema-audit/2026-10-28-before-0017.json` before repair. The approved column addition was applied and a second guarded run performed no repair; the post-repair scan has no missing mapped tables or columns. Both verification commands retain exit status `2` because the other type/nullability differences remain. The initial scan also found 39 nullability differences. The separately approved 0018 repair changed only employee login-code nullability; before/after metadata confirmed its type, default and all employee indexes were preserved. The post-repair audit lists 38 remaining nullability differences and 61 raw type differences, including MariaDB JSON storage aliases. A later guarded run of both repairs performs no changes.

Examples left for a separate review include:

- `employees.login_code` integer width still differs from the mapping; its nullability is now aligned by 0018.
- `prep_schedule.status` is a live ENUM containing `scheduled`, `in_progress` and `completed`; the mapped string and API can represent `cancelled` as well. The tool does not broaden this enum automatically.
- Restaurant subscription enums and several integer ranges differ from the mappings. Existing legacy tier compatibility does not authorize rewriting live rows or enum labels.
- MariaDB LONGTEXT-backed JSON and historical ledger nullability require interpretation before any schema change.

The automated tests use isolated metadata and fake connections. They verify read-only defaults, exact drift reporting, type normalization, snapshot preservation, secret-safe failures, advisory-lock preconditions and idempotent allowlisted DDL. They do not execute DDL on a customer database.
