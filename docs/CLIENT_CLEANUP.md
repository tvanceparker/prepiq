# Web and mobile cleanup

Implemented on refactor/client-cleanup from backend revision 83327a1, October 22, 2026.

## Scope and decisions

Review the active web and mobile import graphs, routes, API adapters, state ownership and validation. Retire source that is unreachable or targets retired backend surfaces, and fix concrete client failures.

Keep MUI on web, React Native Paper on mobile, React Router/React Navigation, and TanStack Query. The platforms have different React versions and rendering requirements; a new shared React package would add coupling. Align API semantics and domain ownership while keeping native presentation separate.

No backend implementation or database schema changes are part of this slice. The preceding backend audit remains a separate remediation backlog.

## Implemented changes

- Canonical web TypeScript entry/theme and one implementation per hook. Removed JavaScript shadows that made runtime behavior disagree with TypeScript checks.
- Retired unreachable native team/order/kitchen/waiter/device flows, duplicate screens/hooks/components/types, old source archives, unused UI branches and obsolete package-manager/build metadata.
- Lazy web page boundaries reduce the initial JavaScript bundle from about 634 kB to 159 kB gzip without changing route URLs. Header controls remain visible across narrow and desktop layouts.
- Strict basic/full normalization with pro/master compatibility. Stable typed mobile screen identities, repaired dashboard links, drawer dismissal and valid subscription navigation.
- Session-bound requests, shared refresh handling, cancellation/cache clearing across accounts, and protection against stale refresh/success responses. Web checks durable identity before queued storage events; its page subtree resets on restaurant/employee changes.
- Within each client runtime, new login waits for old logout responses on both platforms, preserving immediate local sign-out without allowing that runtime's late logout response to clear the next login's refresh cookie.
- Authenticated uploads/downloads on both clients; configured transport replaces duplicate fetch and hardcoded-host upload paths. Response filenames and Blob payloads remain intact.
- Correct menu-delete adapters and supported supplier archiving, repeated array query parameters, typed prep request/response adapters, and preserved nested batch identities.
- Canonical stock count actions use actual inventory/lot IDs. Shared lot queries isolate delayed selections; count/receipt/repair mutations invalidate related views.
- Alerts retain failed rows and show accurate mutation feedback. The badge and feed use shared invalidation.
- Focused purchasing and receiving hooks, stable web line editor, finite receipt quantities, complete physical pack conversion and actual receipt-date defaults. Confirmed supplier groups leave the cart before retrying a later failed group.
- Account preferences update the active theme. Mobile has one persisted theme owner; web resolves system changes for both MUI and document styles.
- Pruned unused dependencies and declared the already-used Day.js directly. npm/package-lock remain authoritative for web.
- CI runs client structure/API-target checks, both TypeScript projects, zero-warning web lint, and both regression suites.

## Validation

Regression tests exercise production hooks/modules with HTTP/native boundaries replaced, including session races, account cache isolation, pending mutations, receiving failures and transport payloads. Web production builds and both mobile Hermes exports validate complete import/bundle paths.

Final checks passed:

- Web: 84 tests across 18 suites, TypeScript, zero-warning ESLint and a production build with CI=true. A separate fresh npm install also passed the tests, typecheck and build.
- Mobile: 16 tests, TypeScript and production Hermes exports for both iOS and Android.
- Structure: 201 web source modules with no duplicate implementations, unresolved relative imports or orphan runtime modules; 218 resolvable literal API calls across both clients checked against 153 mounted operations.
- Production Chrome smoke test with mocked API responses: protected-route login, actual inventory-table rendering, lazy purchasing page, drawer dismissal and logout. Header bounds checked at 320, 390, 600, 768, 1024 and 1440 pixels; no uncaught page errors. This does not exercise a live backend or native device UI.

The web source guard treats the actual CRA entry, tests and supported tooling entries as roots and rejects orphan runtime modules. The cross-client URL guard compares resolvable literal API methods/paths with mounted backend routes. Neither replaces runtime integration tests.

See [web architecture](FRONTEND_ARCHITECTURE.md) and [mobile architecture](MOBILE_ARCHITECTURE.md) for commands and current owners.

## Practical limits

- Mobile regression tests are not device UI automation; native interaction still needs manual QA.
- Logout/login ordering is coordinated within each running client. Separate browser tabs can still race cookie-clearing logout responses; durable session identity checks protect client data, but cross-tab cookie ordering needs additional coordination.
- Multi-supplier orders use separate HTTP transactions. An unknown network acknowledgement requires backend idempotency to eliminate retry ambiguity.
- Manual client interfaces and older single-implementation effect hooks still exist. Tighten them when changing their workflows; do not claim a complete strict-TypeScript or generated-contract migration.
- Existing backend audit findings, such as costing units and forecast transaction ownership, are unchanged.
- React Scripts and its transitive deprecation warnings remain. Replacing the build stack requires its own tested migration, rather than dependency upgrades mixed into this cleanup.
