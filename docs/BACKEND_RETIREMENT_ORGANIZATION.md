# Backend retirement and organization

Stage 9 completes the structural [backend domain plan](BACKEND_DOMAIN_PLAN.md). Domain services now use directly owned repositories and DTOs; the remaining native-operation root services and verified-unused source are retired. The current ownership inventory covers **315 application Python modules** exactly.

## Organization and ownership

- **45 repositories** now live in domain packages under `app/repositories/`. The generic `base_repository.py` stays at the layer root. EOD suggestion persistence belongs with the EOD stage that writes it. Domains without a separate persistence owner do not need empty repository packages.
- **25 DTO modules** now live under `app/schemas/<domain>/`. Mixed Admin/Settings/Dashboard/Sales-Forecast files are split into identity, restaurant, reporting, forecasting, sales, catalog, platform and EOD contracts. Waste DTOs belong to inventory; prep schedules and batch definitions have separate owners.
- All application, test and script imports use the canonical module. Inventory/prep/dashboard/sales forwarding exports and old flat DTO paths are removed. There are no compatibility files that hide the new ownership.
- Schema dependency tracing removes **126 unused or redundant declarations**, including unsupported native payment/device/terminal DTOs and duplicate replenishment literals. Nested models, aliases and validators required by supported contracts remain. Auth device-registration compatibility is retained.
- Cross-domain serialization, unit conversion and tier normalization live in `app/utils/`. No domain business rules are moved into a generic service/helper context.

The file moves preserve implementation and quantities. The useful SOLID boundary is the owner of a rule or workflow: an older screen-oriented route may import several domain contracts, while each contract and write implementation has one maintained definition.

## Retired code

References were checked across application code, tests, scripts, route registration, provider construction and dynamic ORM loading.

| Retired source | Removal evidence | Preserved supported behavior |
| --- | --- | --- |
| Root Order service and unmounted orders routes | Production sync/webhooks already call canonical sales ingestion; remaining consumers were the unmounted router and native-operation tests. | Order persistence, modifiers, actual-sales recording, replay and inventory deduction remain in sales/inventory owners. Read-only order reports remain. |
| Root Team service, unmounted team routes and team DTOs | The service/DTO consumers belonged to that unmounted surface. | Identity account/role administration and report reads of historical shifts/clock events remain. |
| Cross-tenant permission utility, its unmounted route and old default-permission constants | The only caller was the unmounted bulk endpoint; no supported maintenance script imported it. | Tenant-scoped role administration and existing seed/migration scripts remain. The unused permission-deletion helper that committed inside its repository is removed; role cleanup still uses its active flushing helper. |
| Socket manager | Its only source consumer was the retired native order service; no websocket router was registered. | External POS ingestion and supported HTTP APIs have no socket dependency. |
| Toast/Clover adapter stubs and empty QuickBooks/traffic/helper packages | No supported adapter construction or source/script caller; the provider map contains Square. | Existing registered Toast/Clover `not_implemented` webhook responses remain unchanged. |
| Obsolete synchronous `app/db/init_db.py` | No caller; it imported obsolete sync session/model names. | Async session setup, explicit migration scripts and disposable test schema fixtures remain. |
| Eleven repository wrappers | No remaining source/script/test caller after native consumers retire. | ORM mappings remain registered and report owners retain their direct scoped queries. |

The eleven wrappers are batch recipe forecast breakdown, error logs, lead-time data, menu-item batch usage, recipe modifiers, spoilage data, supplier preferences, traffic data, clock events, scheduled shifts and payments. Weather persistence remains because backfill/history scripts use it.

Six tests solely exercising retired native-order operations are removed. The shared sales-marker expectation from the native completion test is retained as a real-database test of canonical sales recording after ingestion.

## API and persistence contracts

AST comparisons also verify 200 retained original DTO declaration/validator trees against their canonical destinations. A before/after comparison of the complete canonical OpenAPI document is identical: **138 paths**, request/response fields, defaults, component schemas and operation definitions are preserved. Web/mobile interfaces and API wrappers therefore retain their current JSON contract.

All **51 ORM mappings and table contracts** remain intact, including historical order, shift, device, payment, terminal and cash-drawer data. Mapper configuration and foreign-key target resolution pass. ORM module files and migration SQL are unchanged; Python source retirement does not perform schema/data retirement.

The model loader still imports immediate ORM modules. Keeping their stable flat paths preserves string relationships and registry behavior; grouping repositories and DTOs does not require grouping ORM files or renaming SQL tables.

## Notes and documentation

The current reorder guide and launch gates remain active in `notes/`, now indexed by [its README](../notes/README.md). Benchmark code, results and interpretation already live together under `scripts/benchmarks/` from stage 6.

**Twelve historical notes/exports** move into [the archive](../notes/archive/README.md): four auth narratives, three seed blueprints, an audit, an incident review and three database exports. Markdown records carry archival context and updated links. The three SQL exports retain identical SHA-256 hashes and bytes as original investigation/seed evidence; their exported rows are not reproduced in documentation. The obsolete POS scratch note has no unique unfinished requirement and is removed.

Current auth behavior and useful manual checks are consolidated in [Auth and tenancy](AUTH_AND_TENANCY.md). Migration context lives [beside the SQL scripts](../scripts/migrations/README.md). Active architecture/API/services/integration docs describe registered capabilities; historical extraction counts remain labeled snapshots and link forward.

## Validation

**820 backend tests pass with no skips**, including **37 database-enabled checks**. The local disposable server was MariaDB 12.2.2/InnoDB; CI retains its MySQL 8 fixture. DTOs and shared unit/tier primitives reached **96% coverage with branch measurement**. New architecture checks enforce:

1. HTTP routes delegate persistence to services.
2. Repositories leave commit/rollback to workflows.
3. Domain imports are explicit and avoid retired flat/helper paths.
4. Internal application import targets exist after retirement.
5. Historical tables remain registered with resolvable relationships/foreign keys.
6. The ownership CSV matches current application modules exactly.

The six new boundary checks replace the six retired native-only tests in the overall count; supported behavioral regressions remain. Final lint, formatting, compilation, retirement searches, Markdown links, OpenAPI/model comparisons and archival hash checks pass. No client code changes are required for this package reorganization.
