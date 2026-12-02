# Rolling restaurant demos

The local database has separate **PrepIQ Full Demo** and **PrepIQ Basic Demo** restaurants. Existing restaurants are preserved. The Full demo is the main review environment; Basic exercises the lighter workflows.

## Login and refresh

Open the ignored local `data/demo/registry.json` for each demo username and generated password. The directory is mode 0700 and the file 0600. Do not commit or publish that file. Credentials and staff identities survive normal daily refreshes.

The backend refreshes enrolled demos before accepting requests at startup, then its scheduler checks hourly and at 00:01 America/Boise. It rebuilds an enrolled demo once per local date, without a login. Restarting the backend catches up after downtime. A same-date check leaves edits alone; the next daily rebuild resets operational edits. Both clients display a demo notice. A stopped backend cannot run background updates.

```bash
# Create another tier only if it is not already enrolled:
.venv/bin/python scripts/rolling_demo.py provision --tier full
.venv/bin/python scripts/rolling_demo.py provision --tier basic

# Catch up, or intentionally reset only the registered demo tenants:
.venv/bin/python scripts/rolling_demo.py refresh
.venv/bin/python scripts/rolling_demo.py refresh --force

# Real authenticated read/API checks, with no server lifespan/customer jobs:
.venv/bin/python scripts/verify_rolling_demo.py
```

These commands use the repository `.env`; they do not print credentials. `--date YYYY-MM-DD` is an explicit fixture-testing override. Automatic operation always uses the current America/Boise date.

## What moves together

- A rolling year of synthetic sales, with weekly/seasonal variation, six menu items and two channels. Timestamps are stored as UTC; reporting groups local-hour demand using the restaurant timezone.
- Menu recipes, raw ingredients, a prepared salsa batch, supplier costs, cadence and physical packs.
- Current stock, lots and expiries, historical sales/waste/production movements, completed prep with replay provenance, and current/future scheduled prep.
- Historical delivered purchases, pending deliveries and an editable cart, with canonical purchasing statuses.
- Canonical persisted forecasts, daily/period accuracy and current EOD/replenishment outputs, plus an operational alert.

The fixture uses the production history-driven fallback forecasting strategies and scoring/persistence owners. It does not start H2O training on every refresh. Forecast issue dates simulate historical issuance, and each forecast uses its own history cutoff; displayed accuracy describes synthetic fixture outcomes. Missing observations remain missing. The demo does not fabricate a connected POS, weather health, native workforce orders or production performance claims.

## Isolation and failure behavior

Enrollment requires both the private local registry and a matching server-owned token/version/enabled marker. A restaurant name, subscription tier or client flag cannot enroll a tenant. The registry is bound to the configured database. Customer restaurants are never selected for reset.

Refresh acquires the same tenant planning lock used by forecasting/EOD and a tenant row lock. It deletes/recreates only that demo's operational rows inside the caller-owned transaction, preserving employee/role identities. The anchor date changes in the same transaction as the rebuilt outputs. Failures roll back; other demo tenants and customer processing are isolated. Existing external POS connections stop a refresh so fixture operations cannot import or alter connected merchant data. Unmapped historical tables are never dropped.

The public settings response exposes only the demo notice metadata, excluding the enrollment proof. Normal settings updates cannot write the enrollment marker. Keep demonstrations separate from real operations: operational IDs change during a daily rebuild and in-progress forms may need reopening afterward.

## Validation

`tests/demo/` exercises rolling dates, deterministic demand, enrollment rejection, tenant isolation, repeat checks, date advancement, credential retention, canonical EOD/accuracy output and purchasing/production identities. Production API verification covers populated reporting, inventory, prep, purchasing, settings and administration reads. The local schema audit and two narrowly scoped repairs are recorded in [DATABASE_SCHEMA_AUDIT.md](DATABASE_SCHEMA_AUDIT.md).

The final full backend suite passed **818 tests, with 37 skipped**. Local verification passed **41 real authenticated reads** and **23 business write operations**, including employee creation without a login code, receiving/production/waste retries and settings restoration. Original restaurants' sales counts and date ranges remained unchanged. A real midnight rollover was then exercised through `refresh_demo_restaurants()` without a login: both registered demos advanced sales, stock-movement and EOD dates together. Failed-refresh injection proves that all tenant-scoped mapped rows and the prior anchor roll back unchanged.

The diagnostic `scripts/exercise_rolling_demo.py` is intentionally bounded to the locally enrolled Full demo ID 9. It leaves operational mutations for an explicit reset, restores settings and disables its generated test account. It does not target customer tenants or external POS providers.


## Public shared entry

The web `/demo` page uses `POST /api/v1/auth/demo`; it never embeds the private demo password or registry in the browser bundle. The backend must explicitly enable `ENABLE_PUBLIC_DEMO=true`. It resolves only the single Full demo in the private, database-bound registry, verifies the server-owned enrollment marker and active same-tenant account, and issues an independent visitor token and refresh cookie. Callers cannot select a restaurant or tier. Regular credential login remains available.

Public visitor tokens cannot write admin or settings/configuration routes, so a visitor cannot rename/disable the shared login, change its password, or reconnect providers. The restriction survives token refresh. Normal owner sessions retain existing behavior. Browser entry asks before switching an existing signed-in account; logging out returns to the login screen without immediately signing back in.

Visitors share the same operational data. Logout/browser close does not erase their changes. Operational rows reset on the existing daily demo rebuild. Active visitor screens refetch server data about every ten seconds and on focus/visibility return, pausing for dialogs, unsaved forms and pending mutations. A form reset or successful mutation resumes updates. This is periodic data refresh; simultaneous edits to the same record still follow the existing server concurrency rules and can overwrite stale edits where a workflow has no conflict check.
