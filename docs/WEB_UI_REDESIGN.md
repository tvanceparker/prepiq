# PrepIQ web UI: operations console

Implementation branch: `redesign/web-operations-console`. Baseline cleanup commit: `c4078e6`, integrated into local `main` before this work. No remote push or deployment is part of this slice.

## Review checkpoint

This is the agreed foundation and representative-screen pilot. The shell, Daily Overview, Inventory Table and Purchase Orders (including both creation methods, draft editing and receiving) use the new system. Remaining pages retain their existing UI until the pilot is reviewed. Whole-app removal of MUI is the next migration stage, not a completed claim.

The visual direction is graphite surfaces, warm white text, amber actions, firm borders, small corner radii and compact operational layouts. Light mode uses coordinated warm neutral surfaces. Dark is the fallback for missing/invalid preferences; explicit light/dark/system preferences are preserved, including while signed out. Appearance changes in the header are browser-local; the existing account-settings workflow remains the server preference writer.

## Ownership and component rules

- `frontend/src/ui/` owns React Aria controls, CSS Modules, semantic table rendering, workspace patterns and tokens. It has no MUI, Emotion or Material React Table dependencies.
- `tokens.css` defines both palettes, spacing, typography, radii, focus, motion and chart colors. Shared component styles consume these variables. Interactive colors change immediately across themes to avoid transient contrast failures.
- Feature hooks own requests, mutations, calculations and invalidation. UI components own presentation state. The table owns filtering, sorting, grouping, expansion, pagination and sizing; it does not fetch or mutate domain data.
- Use explicit variants and ordinary styling props. Do not expose MUI types, `sx`, or page-specific color literals in migrated components. New icons use Lucide. Existing chart engines remain available for the later reporting migration.
- Native table markup supplies row/column semantics; React Aria supplies controls, selections and modal focus management. TanStack Table is the data engine. Inventory category aggregates deliberately avoid adding incompatible physical units.
- Dialog errors render inside their active modal, so the modal's background isolation cannot hide failure feedback from assistive technology. Errors and warnings require dismissal; noncritical notifications expire after eight seconds.
- Dense tables scroll within a labeled, keyboard-focusable region. Mouse and keyboard column resizing are supported. Coarse-pointer controls use at least 44px heights; table resize handles are 24px wide.

The existing MUI provider and theme remain as a compatibility boundary for unmigrated pages. Their removal follows the final consumer migration. No React/build-system upgrade or backend contract migration is included here.

## Complete source inventory

[WEB_UI_INVENTORY.csv](WEB_UI_INVENTORY.csv) records every active runtime JS/TS source module, all 32 routed pages, component elements, source-level state signals and migration status. Generate it with `npm run inventory:ui` in frontend/. State signals identify review locations; they do not prove behavior, coverage or accessibility.

| Page group | Pilot / pending coverage |
| --- | --- |
| Dashboard | Daily Overview is the pilot. Alerts, EOD summary, quick analytics and menu quick entry remain pending. |
| Inventory | Inventory and purchase orders are the pilot. Stock movements, ingredient catalog and suppliers remain pending. |
| Menu | Builder, recipe editor and prep batches remain pending. |
| Prep | Schedule, batch recipes, prep logs and waste logs remain pending. |
| Sales | Upcoming forecast, menu mix, accuracy, patterns and explorer remain pending. |
| Analytics | Ingredient trends, dish profitability, waste and optimization remain pending. |
| Administration | Tenant and user management remain pending. |
| Settings | Restaurant, integrations and account settings remain pending. |
| Public / adapters | Login, authenticated loading, tier-denied and 404 presentation remain pending; URLs, redirects and access rules are preserved. |

For each pending page, review the main view and every dialog/form/table/chart, in dark and light themes, with loading, error/retry, empty, validation, pending mutation and applicable access-denied states. Preserve actions, payloads, selection identities and failure recovery before marking a page migrated. Retired Basic/Full dashboard implementations and the unused quantity chip are removed; their active behavior is represented by the pilot.

## Validation

Validated October 25, 2026: 92 web tests across 20 suites, TypeScript, zero-warning ESLint, source/API/UI boundary guards, a fresh locked npm installation and its CI=true production build. The production fixture-browser run passed 16 WCAG-tagged axe scans with no violations, plus upload overwrite/results, searchable ingredient ordering and physical pack conversion, receipt retry, keyboard focus restoration, touch navigation and 44px header controls. No uncaught browser errors were observed.

Run from frontend/:

```bash
npm ci --legacy-peer-deps
npm run check:structure
npm run typecheck
npm run lint
CI=true npm test -- --watchAll=false --runInBand
CI=true npm run build
npm run test:ui
```

`test:ui` serves the production build locally and uses Playwright with deterministic API fixtures. It performs no live backend writes. It uses an installed Chrome on macOS, `CHROME_EXECUTABLE_PATH` when provided, or Playwright Chromium elsewhere. Install the latter with `npx playwright install chromium`. CI installs Chromium and runs this check after building.

Screenshots, accessibility findings and results are written under the operating system's temporary directory in `prepiq-ui-review/`, or `UI_REVIEW_OUTPUT` when set. The reviewed run is also copied to the ignored local `frontend/screenshots/ui-pilot/` directory. Pass a build directory after `npm run test:ui --` to validate another production artifact. Coverage includes the three pilot pages in both themes at desktop/phone sizes, intermediate page bounds, receiving failure/retry, keyboard modal focus containment/restoration, touch navigation and header target sizes. The inventory and purchase editor tests also cover actual stock/receipt identities, quantities, retained drafts and stable forms.

`check:structure` includes the pilot import-graph guard. It rejects MUI/Emotion/Material React Table dependencies and `sx` in the migrated graph, as well as new shared CSS color literals outside the tokens. Existing source-reachability and cross-client API-target checks remain active.

WCAG 2.2 AA is the technical target. Automated axe scans and exercised keyboard paths are evidence for the pilot, not a whole-application conformance certification. Screen-reader interaction and Firefox/Safari review remain manual acceptance work. Backend behavior and native mobile presentation are unchanged by this pilot.

## Next stage after review

Confirm the pilot's appearance, density and interactions. Apply any review changes to the shared foundation, then migrate the remaining page groups against the inventory. Remove MUI, its icons/date-picker packages, Material React Table, Emotion, legacy theme/types and Tailwind only after the final consumers are migrated and the full regression/browser checks pass.
