# Historical notes archive

Archived on 2026-10-15 during backend stage 9. Original filenames and existing dates are retained; Markdown links follow the moved files.

| Area | Records | Retained purpose |
| --- | --- | --- |
| `audits/` | Food-waste pipeline audit | Historical baseline behind the later stock/forecast/replenishment fixes. |
| `investigations/` | Restaurant 4 inventory review, 2026-01-22 | Evidence and assumptions for one dated incident. |
| `seed-blueprints/` | Basic, Pro and Master restaurant blueprints | Provenance for the old tier/seed snapshots. Current runtime tiers are Basic/Full. |
| `auth/` | Implementation summary, quick start, testing guide and migration note | Historical implementation record. Current behavior/checks are consolidated in the active auth docs. |
| `database/` | Three original schema/data exports | Original evidence associated with the archived investigations and seed snapshots. All exports were moved byte-for-byte. |

The database exports are historical backups, including previously tracked tenant rows in `schema_with_data.sql`. They are retained here solely as original investigation/seed evidence, outside the active documentation path. They are not a current schema specification or an installation procedure; their rows are not reproduced in documentation. This archival move does not change a database or publish a new export.

Use the current [reorder guide](../reorder-engine-guide.md), [launch gates](../launch-signoff.md), [auth documentation](../../docs/AUTH_AND_TENANCY.md) and [migration context](../../scripts/migrations/README.md). Current executable test data is maintained in `scripts/demo_food_waste_dataset.py` and the test fixtures.
