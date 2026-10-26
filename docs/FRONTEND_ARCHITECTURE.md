# Frontend Architecture

## Runtime and ownership

The web client uses React 18, React Router and TanStack Query. The operations-console pilot uses PrepIQ-owned React Aria components, CSS Modules, Lucide and TanStack Table. The shell, Daily Overview, Inventory and Purchase Orders are migrated; MUI remains for other pages pending pilot review. See [the redesign record](WEB_UI_REDESIGN.md) and [complete source inventory](WEB_UI_INVENTORY.csv).

CRA starts at `frontend/src/index.tsx`; duplicate JavaScript entry/theme/settings implementations and the unused custom webpack configuration are retired. A module has one runtime implementation. Ambient legacy MUI extensions remain in `interfaces/mui.d.ts` until the final consumers migrate.

The provider order is BrowserRouter → QueryClientProvider → AuthProvider → legacy MUI theme → App. AuthProvider resolves a stored light/dark/system preference for the document's data-theme attribute and the legacy provider. Dark is the fallback; existing explicit choices survive sign-out. The new UI reads semantic CSS variables from `ui/tokens.css`.

Page modules load lazily behind a shared accessible loading state, keeping chart/table implementations out of the initial login bundle.

The registered product groups remain dashboard, sales, menu, inventory, analytics, prep, admin and settings. Routes and typed sidebar configuration live together under `src/routes/`. Native team/order/device-registration screens and unmounted admin screens are retired. External POS connection/mapping/sync settings remain supported.

## Data and UI boundaries

API modules own transport contracts. The preferred pattern puts resource queries and mutations in domain or page hooks, leaving rendering and local form/dialog state in pages. The workflows listed below follow that pattern. Extraction is incremental: QuickAnalytics, EodSummary, PrepLogs and PrepWasteLogs still contain inline queries, and PrepWasteLogs also contains its waste mutation. Existing single-implementation JavaScript hooks remain where they work; this cleanup does not imply a complete hooks or strict-TypeScript conversion.

Examples:

- `inventory/hooks/useInventoryTable.ts` owns stock, discrepancy and lot queries and their invalidations.
- `inventory/hooks/usePurchaseOrders.ts` owns purchase-order queries, mutations, physical pack calculations and notifications. `components/PurchaseOrderEditor.tsx` is a stable component, so parent rerenders do not reset line edits.
- `dashboard/hooks/useAlertsFeed.ts` owns paginated feed state and mutations. Failed repairs remain visible and reject; successful changes invalidate the shared badge and relevant stock queries.
- Prep schedule/batch hooks share typed transport instead of fetching the same definitions independently.
- Account preference mutations update the active AuthContext after server success.

Stock-movement actions navigate to the canonical inventory count workflow and resolve actual inventory/lot identities. They never substitute ingredient IDs or invent lot IDs.

## Session and cache lifecycle

`api/index.ts` is the authenticated Axios client for JSON, multipart and binary responses. Uploads and exports share its refresh handling; duplicate fetch wrappers are retired. `api/download.ts` preserves Blob data and response filenames.

`api/session.ts` owns browser session persistence and notifications. One atomic account record binds requests to a durable session identity. Refreshed tokens occupy a session-specific slot, so an old refresh cannot replace another account record. Legacy stored sessions are readable; logout leaves a tombstone while removing old auth keys.

Requests reject stale responses and retries after logout/account replacement, including a foreign-tab change before its storage event arrives. Refreshes share a promise within the same session. Login/logout responses do not enter refresh loops. Within each client runtime, new logins wait for pending logout responses because those responses clear the shared HttpOnly refresh cookie. This module-local barrier does not serialize cookie changes from logout requests in another browser tab.

AuthProvider cancels queries and clears the QueryClient on account transitions. Its identity-keyed children also reset local forms when the restaurant/employee changes, while ordinary token refresh retains the page. Unrelated local-storage settings survive session expiration.

These client behaviors do not replace backend token validation, authorization, revocation or tenant scoping.

## Navigation and tier handling

`utils/subscriptionTier.ts` accepts basic/full and translates pro/master to full. Unknown values do not grant Full access. Sidebar navigation uses the same translation. The mobile drawer closes after route selection; anonymous users do not render the authenticated shell. Client visibility is presentation policy, not an authorization boundary.

## Configuration and validation

Set `REACT_APP_API_BASE_URL` to override the backend address. The development fallback uses the browser's protocol and hostname on port 8000 under /api/v1.

Use npm and the tracked package-lock.json. Unused pnpm metadata, competing test runners, starter packages and custom-webpack-only direct dependencies are retired. React Scripts remains the build/test owner; migrating it is a separate compatibility project.

Run in frontend/:

```bash
npm ci --legacy-peer-deps
npm run check:structure
npm run typecheck
npm run lint
CI=true npm test -- --watchAll=false --runInBand
CI=true npm run build
```

The web source guard rejects duplicate runtime stems, unresolved relative imports and orphan source modules. The cross-client check rejects duplicate runtime stems and unsupported literal API method/path pairs in web and mobile; it does not check mobile reachability. Its API scan checks target routes, not payload or authorization equivalence.

See [the cleanup record](CLIENT_CLEANUP.md) for changes, cross-platform decisions and remaining limits.
