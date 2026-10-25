# Mobile Architecture

## Purpose

This document describes the current mobile app structure and the parity expectations it has with the web client and backend.

## Stack

The mobile app currently uses:

- React Native
- React Navigation
- TanStack Query
- React Native Paper
- auth and theme context providers

## App Composition

The mobile app root currently composes:

- `QueryClientProvider`
- `AuthProvider`
- `ThemeProvider`
- `PaperProvider`
- `NavigationContainer`
- `RootNavigator`

This means mobile follows the same high-level provider-first pattern as the web app, with theme and auth as first-class concerns.

`mobile/index.ts` registers `src/App.tsx`. There is one authentication context and one application shell (`components/AppLayout.tsx`). The former backup application, token-only context, alternate login/home screens and unused layout wrappers are retired.

## Navigation Model

Navigation lives under `mobile/src/navigation/` and uses a tier-aware sidebar-style information model.

`RootNavigator` switches between sign-in and authenticated navigation. The login screen does not navigate into a nested stack itself. `routes.tsx` registers stable screen components; wrapping a screen inside a render would give it a new component identity and reset its state.

`routePolicy.ts` defines stack parameter types and derives available screens from the sidebar model. Sales upload and inventory count repair remain reachable as workflow deep links on Basic. The older `inventory_pos` route name is a Full alias for purchase orders, not a native point-of-sale screen. Full dashboard shortcuts target registered screen names.

The current mobile navigation organizes product areas into grouped sections such as:

- Dashboard
- Sales & Forecasting
- Menu & Recipes
- Inventory
- Prep Management
- Analytics
- Admin Panel
- Settings

## Tier Model

The mobile app currently uses two navigation buckets:

- `basic`
- `full`

This mirrors the practical client-access model and should stay aligned with the documented backend-to-client tier translation.

`utils/subscriptionTier.ts` normalizes `pro`/`master` to `full`; unknown values do not grant Full navigation. Client navigation is presentation policy; the backend remains responsible for authorization and tenant isolation.

## Screen Organization

The mobile app organizes screens under `mobile/src/pages/` by domain, including:

- admin
- analytics
- auth
- dashboard
- inventory
- menu
- prep
- sales
- settings

Unused native order/team screens, websocket hooks, kitchen/waiter/team/order API clients and their unreferenced types are retired with the backend surfaces they targeted. POS connection settings remain under settings and use the external integration API.

Domain data hooks under `src/hooks/` own shared query/mutation behavior. Page-specific hooks compose those owners for screen actions. For example, the recipe editor composes canonical menu hooks, waste has a focused prep hook, and `inventory/hooks/usePurchaseOrderReceipt.ts` coordinates receipt input and feedback while shared purchase-order hooks own HTTP mutations. Unused alternate inventory/menu hook implementations are removed.

## Theme Model

The app uses theme-aware composition via React Native Paper and a custom theme context. `AuthContext` owns the persisted theme; `ThemeContext` exposes that same value to the app shell and sidebar rather than maintaining a second independent theme state.

The app root switches both navigation theme and paper theme based on `themeName`.

## API And Contract Expectations

Mobile should stay aligned with backend API behavior and, where features overlap, with web interface semantics.

Important rules:

- shared backend contract changes should be reflected in mobile interfaces
- mobile should not invent divergent API shapes for shared features
- mobile may adapt UX, but should not drift from domain boundaries and workflow semantics

`api/client.ts` supplies the configured host, bearer token and refresh/retry behavior, including multipart uploads and report downloads. `api/authSession.ts` versions sessions: old refreshes and successful responses cannot restore or publish a previous account's data after logout or account replacement. New login requests wait for pending logout responses, which may clear the shared refresh cookie. Logout registers that barrier before clearing local state and aborts stalled native requests after 15 seconds.

Auth transitions cancel pending queries and clear TanStack Query data before another account can reuse the cache.

Prep transport maps UI schedule aliases to `prep_date`/`quantity_needed` for creation and normalizes the response. Updates send only the backend-supported status, actual duration and batch-count fields. Batch form payloads preserve polymorphic `reference_id`/`ingredient_type` identities, including nested batches, and require finite positive quantities and actual yields. Purchase-order receiving preserves line IDs and existing receipt values; a new receipt defaults to today's actual date rather than a future planned delivery date. Supplier retirement uses the supported `is_active=false` update and preserves historical order/ingredient links.

## Validation

Run `npm test` in `mobile/` for the Node built-in regression suite and `npx tsc --noEmit` for the complete TypeScript project. The tests execute production TypeScript modules with native storage and HTTP boundaries replaced; they cover session races, cache clearing, transport contracts and physical payload validation. They do not simulate a device UI.

From the repository root, `node scripts/check_client_structure.cjs` validates client structure and literal API targets against mounted backend routes. For production bundle validation, run `CI=1 npx expo export --platform ios --platform android --output-dir /tmp/prepiq-mobile-export` in `mobile/`. Actual device interaction still needs manual QA.

## Documentation Rule

When adding or documenting new mobile features:

- preserve API parity with backend contracts
- preserve tier-aware navigation behavior
- prefer theme-driven UI choices
- keep new mobile features consistent with current domain organization

## Assistant Implications

If the operator assistant is added to mobile, it should likely be exposed as a settings or globally reachable authenticated screen.

It should follow the same architectural expectations as web:

- backend-driven contract
- tenant-aware authenticated behavior
- shared semantics for source labels, stale state, and approval workflow
