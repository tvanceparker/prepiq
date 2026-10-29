# Mobile Architecture

## Purpose

This document describes the current mobile app structure and the parity expectations it has with the web client and backend.

## Stack

The mobile app currently uses:

- Expo SDK 58, React Native 0.88.1 and React 19.3
- React Navigation
- TanStack Query
- React Native Paper
- auth and theme context providers

## Dependency maintenance

The app targets Expo Go SDK 58. The committed npm lockfile resolves Expo 58.0.21, React Native 0.88.1, React 19.3.0, Reanimated 4.7.1 and Worklets 0.13.0. Expo selects matching native module versions; keep that graph aligned rather than independently updating native packages. `mobile/package-lock.json` is tracked and CI uses `npm ci --legacy-peer-deps --no-audit --no-fund` so installs reproduce the validated graph.

Use Node 24 LTS, at least 24.3.0. `mobile/.nvmrc`, package engines and the mobile CI step select this supported release; Node 20 and the machine's older Node 25 are not supported for SDK 58. With nvm, run `nvm install && nvm use` inside `mobile/`. On this development Mac, Node 24 is also installed separately by Homebrew; select it for the current terminal with `export PATH="/opt/homebrew/opt/node@24/bin:$PATH"`. No shell startup file is changed by the upgrade.

Use `npx expo install <package>` for SDK-aware changes, then `CI=1 npx expo install --check` and `npx expo-doctor` to check compatibility. Do not suppress the checker or change SDK major versions to resolve a patch warning. SDK 54 was upgraded through 55, 56 and 57 before 58, following the [Expo upgrade guide](https://docs.expo.dev/workflow/upgrading-expo-sdk-walkthrough/). After dependency changes, stop the old Metro process and run `npm start -- --go --clear` in `mobile/`. An empty bundler cache notice during this rebuild is expected. The phone and computer need LAN access to each other, with the backend listening on `0.0.0.0:8000` for API requests.

SDK 58 migration changes follow the [release notes](https://expo.dev/changelog/sdk-58): input refs and shared styles use React Native's strict public types, refresh handlers resolve to void, and file exports await asynchronous writes before opening the share sheet. Prep date pickers leave status-bar management to the app. Obsolete architecture/edge-to-edge flags and legacy splash config are removed; the existing splash image is configured with `expo-splash-screen`, automatic appearance uses `expo-system-ui`, and `babel-preset-expo` configures Worklets without a duplicate Babel plugin. Existing Paper, React Navigation, calendar and Victory APIs are retained.

The SDK 58 graph passed a clean `npm ci`, the online compatibility check, all 20 Expo Doctor checks, 37 native regressions, TypeScript, client structure checks, iOS/Android Hermes production exports and Expo Go development bundles. The local development manifest reports SDK `58.0.0` and generates a LAN bundle URL. Physical phone interaction remains a separate manual check.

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

## Native Console Design

All reachable Basic and Full screens use the graphite/amber operations-console design: authentication, overview and alerts/EOD, sales and forecasting, inventory and purchasing, catalog and recipe/batch editing, production/waste, analytics, administration, and settings. React Native Paper remains the native interaction implementation. It is adapted through `src/ui/`; native code does not import web DOM components or React Aria.

- `ui/tokens.ts` is the native semantic palette corresponding to `frontend/src/ui/tokens.css`: graphite surfaces, warm text, amber actions, explicit borders and distinct status/chart colors in both appearances.
- `theme.ts` adapts every Paper color slot, typography and React Navigation theme. Screens import controls and the typed theme from `ui/`, keeping Material defaults and literal colors outside the screen graph.
- `ui/index.tsx` defines flat outlined cards, 5-point corners, 44-point touch controls, 48-point fields, semantic snackbars and native input adapters. Callbacks, input props and compound control APIs are preserved.
- `createStyles` and `createValues` keep screen styles, status copy and chart palettes reactive when appearance changes. Theme hooks belong in components or hooks, never calculation helpers or render loops.
- `AuthContext` persists the explicit dark/light/system preference. Dark is the fallback, system follows the device, and logout preserves the local appearance. Sign-in, the navigation drawer and account preferences expose all three choices. The app respects the device's reduced-motion setting.

The native shell adapts its drawer to phone/tablet width, exposes labelled actions, hides underlying content from screen readers while the drawer is open, and closes with the Android back button or accessibility escape. Sign-in accommodates the keyboard and safe-area insets; the long restaurant settings form scrolls inside its dialog. Other workflows retain their native scrolling and form/dialog behavior.

### Charts and report honesty

`ui/charts.tsx` supplies a semantic Victory theme and `ChartFrame`. Charts provide a visible text summary and a screen-reader image description generated from plotted values; decorative SVG descendants are hidden. Line styles and visible legends supplement series colors. Both palettes meet tested text, control-boundary and chart-mark contrast requirements. The menu-mix treemap uses actual positive metrics and proportional areas, replacing the former placeholder.

Full overview reads `/dashboard/pro-overview` and displays actual inventory, prep and delivery sections. Basic retains sales upload/template actions and uses `/dashboard/daily_overview`; unavailable forecasts or accuracy remain unavailable. Quick analytics reads `/dashboard/quick-analytics` for sales estimates, units, item ranks, daily totals and local-hour unit buckets. It labels current-price revenue estimates and quantity-based order/customer approximations rather than inventing growth, hourly orders, category shares or health badges.

Forecast accuracy preserves missing observations as gaps, not perfect scores or zeroes, and keeps distinct menu IDs in separate series. Waste type selection filters the actual type breakdown; the daily trend stays the server's all-type totals. The client does not estimate daily type values from an overall ratio. Purchasing shows indeterminate progress while generating suggestions because the API exposes no stage or percentage progress.

### Demo notice

`hooks/useDemoMode.ts` shares the `['restaurantSettings']` query with settings consumers (five-minute staleness). The shell displays “Demo workspace · Synthetic data refreshes daily. Changes to operational data are temporary.” only when the authenticated server response contains `settings.prepiq_rolling_demo.enabled === true`. This is a notice and does not grant access, select a tenant or alter requests.

## API And Contract Expectations

Mobile should stay aligned with backend API behavior and, where features overlap, with web interface semantics.

Important rules:

- shared backend contract changes should be reflected in mobile interfaces
- mobile should not invent divergent API shapes for shared features
- mobile may adapt UX, but should not drift from domain boundaries and workflow semantics

`api/client.ts` supplies the configured host, bearer token and refresh/retry behavior, including multipart uploads and report downloads. `api/authSession.ts` versions sessions: old refreshes and successful responses cannot restore or publish a previous account's data after logout or account replacement. New login requests wait for pending logout responses, which may clear the shared refresh cookie. Logout registers that barrier before clearing local state and aborts stalled native requests after 15 seconds.

Auth transitions cancel pending queries and clear TanStack Query data before another account can reuse the cache.

Spreadsheet templates and sales exports use the authenticated transport, then `utils/shareDownload.ts` awaits writing the returned bytes to a temporary private cache file before opening the OS save/share sheet. The helper supports React Native Blob via FileReader, sanitizes response filenames and deletes the temporary file after sharing completes or fails, including a partially written file on write failure. Expo FileSystem/Sharing use the versions bundled with SDK 58. The client does not claim a document was saved when the user dismisses the sheet. The sales export includes the selected menu-item filter.

Identity administration uses typed create/update contracts. Employee creation includes required username/password and explicit nullable phone/pay-rate keys; the role starts unselected. Editing preserves existing account and pay details, and a blank password is omitted from the patch. The employee editor owns validation, a synchronous pending guard, inline errors and retryable drafts; pending requests block dismissal and duplicate submissions. Deactivation follows the same pending/error behavior. Restaurant profile edits accept overnight service hours, require valid times on open days, and retain the dialog/draft when the server rejects a save. The screen propagates save failures to its active editor. Native administration inherits the app's console theme rather than introducing a default Paper provider.

Prep transport maps UI schedule aliases to `prep_date`/`quantity_needed` for creation and normalizes the response. Updates send only the backend-supported status, actual duration and batch-count fields. Batch form payloads preserve polymorphic `reference_id`/`ingredient_type` identities, including nested batches, and require finite positive quantities and actual yields. Purchase-order receiving preserves line IDs and existing receipt values; a new receipt defaults to today's actual date rather than a future planned delivery date. Supplier retirement uses the supported `is_active=false` update and preserves historical order/ingredient links.

## Validation

Run in `mobile/`:

```sh
# Use Node 24 (nvm use, or the Homebrew PATH above).
npm ci --legacy-peer-deps --no-audit --no-fund
CI=1 npx expo install --check
npx expo-doctor
npm test
npm run typecheck
CI=1 ./node_modules/.bin/expo export --platform ios --platform android --output-dir /tmp/prepiq-mobile-console
```

The 37 Node built-in regression tests execute production TypeScript with native/HTTP boundaries replaced. They cover auth/logout races, query-cache isolation, mounted API contracts, batch/receipt identities, appearance fallback, semantic contrast, reactive styles, shared control behavior, real Full overview selection, treemap area, missing forecast observations, honest waste trends, strict demo notice metadata, private export file lifecycle including asynchronous writes and rejection cleanup, complete employee payloads and pending/error drafts, and overnight restaurant profile validation. A source guard rejects scattered colors, direct Paper screen imports and theme hooks in plain helpers.

From the repository root, `node scripts/check_client_structure.cjs` checks client structure and literal API targets against mounted backend operations. Current TypeScript and production iOS/Android exports pass; artifacts are emitted under `/tmp/prepiq-mobile-console` rather than the repository.

### Device QA still required

Production exports validate the source/module/native dependency graph, not device interaction. A simulator or physical device should verify:

- Basic and Full navigation, drawer focus/Android back/VoiceOver/TalkBack, dark/light/system updates, large text and reduced motion.
- Keyboard and safe-area behavior on small phones, long supplier/recipe/restaurant forms, date pickers and stacked dialogs.
- Sales document selection, overwrite confirmation, template and filtered spreadsheet save/share flows on both OSes.
- Real supplier/order creation, partial receiving and dates/line IDs, stock count/discrepancy repairs, nested recipes/batches, prep completion and waste with a controlled test tenant.
- Chart label fit and text alternatives across narrow/wide screens, long names and empty/error/missing-observation datasets.

No customer database is used by the native regression suite. Native UI screenshots and actual OS sharing interactions have not been verified in this task environment.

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
