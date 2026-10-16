# Identity and restaurant configuration extraction

Implemented October 11, 2026 on `refactor/identity-restaurant-services`, based on the completed EOD extraction at `129a8eb`. This completes the configuration part of stage 8 in [BACKEND_DOMAIN_PLAN.md](BACKEND_DOMAIN_PLAN.md). Reporting/costing and alert recovery remain; this is not completion of the entire backend plan.

## Owners and composition

| Owner | Responsibility |
| --- | --- |
| [AuthService](../app/services/identity/auth_service.py) | Login/token creation, current-account/permission reads, logout activity, existing device registration compatibility. Global username lookup is limited to login; subsequent account reads are tenant-scoped. |
| [AccountService](../app/services/identity/account_service.py) | Verified password/email/phone changes, account preferences and account information. |
| [UserAdministrationService](../app/services/identity/user_administration_service.py) | Supported account creation, updates, disabling and listing. Workforce scheduling remains separate. |
| [RoleAdministrationService](../app/services/identity/role_administration_service.py) | Role/permission reads, atomic sync batches and one canonical cleanup operation for role deletion. |
| [RestaurantProfileService](../app/services/restaurant/profile_service.py) | Restaurant contact details and operating hours; normalized subscription-tier reads. |
| [RestaurantSettingsService](../app/services/restaurant/settings_service.py) | Restaurant operating policy and locked JSON merges, with explicit delegation for sales metadata. |
| [SalesObservationSettingsService](../app/services/sales/observation_settings_service.py) | Coverage windows and per-date completeness/censoring metadata, despite their storage on the restaurant row. |
| [ActivityQueryService](../app/services/platform/activity_query_service.py) | Activity reads joined to tenant-scoped employee names, including system entries. |
| [EODDiagnosticsService](../app/services/eod/diagnostics_service.py) | Existing read-only persisted-write diagnostics, still exposed through the admin URL. |

Settings and admin route modules inject several owners instead of defining domains by page or URL prefix. POS connection/mode/sync operations retain their existing integration owners; sales-quality diagnostics retain their sales owner. There are no root service forwarding facades.

## Configuration and transaction rules

Requests still own the final commit. Account/admin/configuration mutations use savepoints and the established tenant-first lock order. Verification, JSON merges, role lookup, account unassignment and mapping changes use current locking reads with `populate_existing`, including writes performed after an earlier repeatable-read snapshot. This prevents stale password verification, lost preferences and duplicate same-name roles through these supported owners.

Restaurant profile writes are limited to name, email, phone, address, city, state, ZIP and operating hours. Hours are stored as a native JSON list; the existing response validator still accepts legacy JSON strings/dictionaries. Stored `pro`/`master` tiers display as `full` without rewriting subscription records.

Restaurant settings accept forecast length, timezone, EOD close policy/delay, sales channels and coordinates. JSON writes allow inventory deduction mode and legacy kitchen/layout preferences. Coverage/censoring metadata delegates to sales, which validates dates, ordered coverage windows and supported observation statuses. A combined update rolls back both owners if either part fails. Incoming dictionaries are copied; existing unknown keys are preserved, while new unowned keys are rejected.

External POS mode and credentials remain integration-owned. The old general-settings `pos_mode` response field retains its historical `register` default for compatibility; mode changes must use `/settings/pos/mode`. Kitchen/layout preferences previously assigned as unmapped ORM attributes now persist as whitelisted JSON values. They do not rewrite the legacy device-display columns.

Account preference writes accept theme and auto-logout minutes and retain other existing preferences. Password verification occurs against the current locked hash before any verified credential change. Missing/foreign accounts return 404; disabled accounts return 403 for self-service operations. Unassigned roles are valid nullable account information.

## Role and account corrections

Role sync validates permission names within the tenant and checks supplied role IDs against the named tenant role. Duplicate/conflicting role names are rejected. Both explicit deletion and sync deletion call the same cleanup: remove local mappings, unassign local employees and delete the role. A late mapping/deletion failure restores preceding changes inside the batch while preserving unrelated caller work.

`RolePermissionRepository` now flushes removal operations instead of committing midway through a service workflow. Its composite queries check both mapping and role tenant scope. Its bulk-removal helper retains the permission-maintenance caller. The dormant `PermissionService` and its other persistence behavior remain a separate retirement/audit task.

Employee accounts have an independent lifecycle: the role ORM relationship no longer uses employee `delete-orphan` cascade. Cleanup also detects inconsistent cross-tenant account/mapping references to an owned role and rejects deletion with 409, avoiding mutation through legacy corrupt relationships. Missing or foreign role IDs return 404.

Account administration hashes passwords and validates role assignments. Explicit `role_id: null` unassigns an account. Mutation responses omit password hashes and preserve the legacy numeric JSON encoding of pay rates; the existing list DTO contract remains unchanged. Web/mobile interfaces already describe these public account/configuration fields, so no client type changes are required.

Login rejects disabled employees and removes the temporary password-length/hash-prefix diagnostics. `/auth/me` loads the employee in the requested tenant and derives both permissions and the displayed role from that account. Permission reads enforce role, mapping and permission tenant predicates. It no longer accepts an unused JWT role argument.

Token extraction, legacy permission gating and refresh-cookie behavior still use signed claims; this slice does not add central token revocation. Device registration and shared-access role behavior are preserved. Disabling an account blocks login, current-account reads and self-service settings, but is not a promise that every previously issued access/refresh token is immediately revoked.

## Activity and removed source

Settings/admin/auth activity writes use the shared savepoint-isolated recorder. Auth supplies explicit tenant/employee IDs and keeps its original plain-text audit details. A failed audit insert does not undo an otherwise successful configuration write in the tested database-error path. Activity reads use one joined query rather than concurrent calls on a shared session; missing/system/foreign employee names produce `Unknown`.

Removed `app/services/admin_service.py`, `app/services/settings_service.py` and `app/services/auth_service.py` after migrating routes, dependencies and tests. Removed the uncalled admin default-role initializer, the uncalled cross-tenant restaurant-permissions updater, duplicated audit implementations/construction and unused imports. Supported repository maintenance/script helpers remain where caller searches found actual usage. ORM registration, tables and schema exports were retained.

## Validation and continuation

Behavioral tests live in [tests/configuration](../tests/configuration): tenant/field guards, verified credential changes, caller rollback, role-batch/deletion failures, safe account responses, legacy tiers/hours, sales observation ownership, failed audit writes, system activity entries and existing HTTP endpoints. Existing auth/admin and route-contract tests target the new owners.

Five database tests exercise simultaneous settings/preferences merges, competing password changes, same-name role sync and deletion of accounts/roles committed after an earlier snapshot. The disposable server uses MariaDB 12.2.2/InnoDB with repeatable read and `innodb_snapshot_isolation=OFF`; CI uses MySQL 8. Test DDL omits foreign-key constraints: these checks verify service invariants and row locking, rather than production schema enforcement. No live application database is used.

Full backend validation: **723 passed, no skips**, including **27 database-enabled checks**. The extracted services and shared activity recorder reached **98% coverage with branch measurement**, and all **25 public service operations** were entered. Changed-owner lint, formatting, compilation, supported-import retirement checks, documentation links and the exact **289-module** ownership inventory passed. Existing route-contract snapshots were preserved; HTTP tests also cover numeric mutation responses and password-hash omission.

Historical next step at this extraction: finish reporting ownership while preserving the distinct current-supplier recipe valuation and latest-PO profitability policies; then split alert recovery dispatch from alert state. Stage 9 covers remaining repository/DTO/helper grouping, dormant workforce/native-POS/permission callers and historical notes. The ownership map covers all 289 current application Python modules. Earlier extraction documents and active notes remain linked; their historical test counts are not rewritten.

Reporting/costing is now implemented; see [REPORTING_COSTING_REFACTOR.md](REPORTING_COSTING_REFACTOR.md). Alert recovery is the next stage 8 slice.

Stage 9 continuation: [backend retirement and organization](BACKEND_RETIREMENT_ORGANIZATION.md) completes domain repository/DTO grouping and the verified source/notes cleanup. Earlier counts and remaining-work descriptions above record that slice’s original snapshot.
