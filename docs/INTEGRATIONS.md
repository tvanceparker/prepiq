# Integrations

The active backend supports external POS connection, mapping, synchronization and webhook orchestration through focused services under `app/services/integrations/`. Provider transport lives under `app/integrations/pos/`; weather transport and offline backfills remain separate support tooling.

| Owner | Responsibility |
| --- | --- |
| `POSConnectionService` | OAuth, encrypted credentials, connection state and disconnect. |
| `POSMappingService` | Tenant-scoped item mappings and menu matching. |
| `POSSyncService` | Provider synchronization and normalized order dispatch. |
| `POSWebhookService` | Signature validation, merchant-to-tenant routing and event dispatch. |
| `OrderIngestionService` (`sales/`) | Canonical normalized order persistence, sales recording and replay. |

The supported provider map contains Square. Connection exchanges and encrypts tokens, resolves location/merchant identifiers and records tenant merchant mappings. Sync/webhook workflows call the sales owner; they do not depend on native order entry or sockets. See [sales/integrations extraction](SALES_INTEGRATIONS_REFACTOR.md).

The existing `/api/v1/webhooks/pos/toast` and `/clover` URLs retain their `not_implemented` responses. Their unused adapter classes and empty QuickBooks/traffic integration placeholders are removed. Their presence in old enums or client scaffolding is not an implemented provider capability.

Native POS payment, terminal, cash-drawer, kitchen and waiter HTTP surfaces are not mounted. Root native order/service/socket source is retired; active `/auth/register-device` compatibility, current settings fields and historical ORM tables remain. Supported settings OAuth/sync/mode and `/pos/mappings` URLs are unchanged.

Provider credentials stay encrypted, Square signatures are verified before tenant routing, and mapping/ingestion repositories remain tenant-scoped. Provider/operational rules are unchanged by package organization. See [the retirement record](BACKEND_RETIREMENT_ORGANIZATION.md) for removal evidence and retained persistence.
