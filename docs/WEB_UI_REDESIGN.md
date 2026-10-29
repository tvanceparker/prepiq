# PrepIQ operations console

Implementation branch: `redesign/web-operations-console`. Baseline client cleanup `c4078e6` was integrated into local `main` before the redesign. The user approved continuing beyond the pilot to all web and native Basic/Full pages. No remote push or deployment is included.

## Implemented foundation and migration

All registered web pages use the PrepIQ foundation: React Aria interaction, owned TypeScript controls, CSS Modules, Lucide and semantic TanStack tables. MUI, its icon/date-picker packages, Emotion, Material React Table, Tailwind, the old theme adapter and obsolete wrappers/types are removed. Unused duplicate Basic/Full settings/admin presentation and dormant upload/delete scaffolding are retired. React, routing, Query and CRA remain in place. CRA still vendors Tailwind internally; the app has no direct Tailwind dependency, configuration or directives and no longer invokes it.

The visual language uses graphite surfaces, warm white text, amber actions, firm borders, 5px corners and a 4/8px scale. Coordinated light mode uses warm neutral surfaces. Dark is the missing/invalid preference fallback; explicit light/dark/system choices persist while signed out. Header changes are local; account preferences write through the existing server workflow. Both themes use shared chart typography, colors and tooltips.

- `src/ui/` owns presentation/interaction. Feature hooks own requests, mutations, derived data and invalidation. MUI types, `sx` and scattered CSS colors are rejected across the complete source graph.
- Tables retain sorting, search, per-column filters, grouping, expansion, pagination, keyboard/mouse resizing and row actions. Dense content scrolls within a labelled keyboard-focusable region. Physical quantities are not summed across incompatible units.
- Dialogs contain errors and retain drafts after rejection. Pending writes prevent dismissal. Controlled forms send explicit writable fields, preserve polymorphic IDs and validate finite physical quantities. Saving a partial restaurant schedule keeps unspecified days closed.
- Charts retain their original engines and offer visible text/table alternatives. Missing accuracy remains unavailable, menu IDs stay distinct, and waste daily totals are not fabricated from an overall type ratio. Quick analytics uses real report data, labels estimates and displays observed local-hour sales-unit buckets.
- Buttons and status messages include text/icons alongside color. Keyboard focus, modal restoration, touch targets and reduced motion are part of the shared components.
- Login, route loading, denied-tier, POS callback and 404 use the same foundation. The OAuth callback validates/consumes its state and avoids duplicate code exchange under strict effects. Existing routes and tier policy remain intact.

## Page/state inventory

[WEB_UI_INVENTORY.csv](WEB_UI_INVENTORY.csv) is regenerated from every runtime module, registered page, component use and source-level state signal. Its migration column describes source ownership, not an accessibility certification. [WEB_UI_CHECKLIST.md](WEB_UI_CHECKLIST.md) records the page groups and behavior evidence.

The production browser suite discovers routes from `AppRoutes.tsx`, supplies schema-shaped API fixtures, requires actual populated values, captures screenshots and scans WCAG-tagged rules with axe. Its matrix covers Basic/Full, dark/light, populated/empty/error and phone states. Redirect, 404 and denied-tier adapters are included; live OAuth/provider exchanges are not invoked. The detailed `screen-matrix.json`, `screen-failures.json` and `accessibility.json` artifacts identify exactly what ran.

The original pilot regression paths remain: upload conflict/overwrite/results, searchable purchasing methods and pack conversion, draft editing, receipt rejection/retry, keyboard focus containment/restoration, touch drawer navigation and header target sizes. Added tests cover query/write recovery, sales/menu edit payloads, forecast gaps, supplier/batch/prep draft retention, nested component identities, stock navigation, settings errors/preferences, partial hours and OAuth state replay.

## Reproducing validation

Run from `frontend/`:

```bash
npm ci --legacy-peer-deps
npm run check:structure
npm run typecheck
npm run lint
CI=true npm test -- --watch=false --runInBand
CI=true npm run build
npm run test:ui
npm run inventory:ui
```

`test:ui` serves the production build and intercepts API requests; it performs no live backend writes. It uses installed Chrome on macOS, `CHROME_EXECUTABLE_PATH` when provided, or Playwright Chromium elsewhere (`npx playwright install chromium`). CI installs Chromium and runs the review after building.

Artifacts go to the OS temporary `prepiq-ui-review/` directory or `UI_REVIEW_OUTPUT`. Screenshots are review references, not committed product assets. The source/API guards check unresolved/shadowed/orphan modules, mounted endpoint targets, retired dependencies and token boundaries. `react-is` is an explicit React 18 chart peer after removing the former indirect MUI dependency.

Native has the coordinated console through Paper adapters, not DOM components; see [MOBILE_ARCHITECTURE.md](MOBILE_ARCHITECTURE.md). The private Full and Basic demo logins, date refresh and real reporting checks are documented in [ROLLING_DEMO.md](ROLLING_DEMO.md). Populated demo verification also exposed and fixed fractional forecast response validation, a Decimal/float scoring failure and missing Full analytics context.

WCAG 2.2 AA remains the technical target. Browser scans, keyboard exercises, source checks and screenshots provide evidence, not a whole-product conformance certification. VoiceOver/TalkBack, Safari/Firefox, native device focus/large text/keyboard and OS share-sheet interaction remain manual acceptance work. Production native exports validate the graph, not those device interactions. Schema audit findings beyond the two narrow repairs remain a separate review.

## Validation record

The migration baseline passed TypeScript, zero-warning lint, source/API/UI guards, **130 web tests in 37 suites**, a production build and a separate fresh locked npm installation/build. The final Chrome run passed **336 screen states and 355 axe scans with zero findings**, page overflow or uncaught runtime errors. Both tiers cover populated, empty, server-error and phone states; chart layout and real sale/menu failure/retry interactions were exercised. The native app passes **35 regressions**, TypeScript and fresh iOS/Android production exports. Backend regression and live demo read/write evidence is recorded with the rolling demo.

Representative screenshots use deterministic fictional fixtures: [Full dark sales](ui-preview/full-dark-sales.png), [Full light overview](ui-preview/full-light-overview.png), [purchasing](ui-preview/full-dark-purchasing.png) and [Basic phone forecast](ui-preview/basic-phone-forecast.png). The larger local artifact set contains every reviewed state and its JSON scan record.

## Inline batch editors

Both `/menu/prep-batches` and `/prep/batch-recipes` use the same library-and-editor layout as the recipe editor for creation and editing. [Inline batch editor preview](ui-preview/full-dark-inline-batch.png). The former create-only `BatchRecipeModal` is retired. Long component forms stay in the page so names, yields, units and nested components have space; brief archive confirmations remain inline notices. The single draft preserves edits through background refreshes or save failures, blocks duplicate pending writes, selects the created batch by its server ID and returns keyboard focus after Cancel/save. A successful create followed by a failed library refresh offers Reload without repeating the mutation.

The inline-editor follow-up passes **135 web tests in 37 suites**, TypeScript, zero-warning lint, structure checks and a production build. Targeted browser review covered both batch routes in dark/light at desktop, tablet and touch-phone sizes: **12 workflow cases and 36 axe scans, with zero findings or runtime errors**. Creation/cancel focus, raw and nested identities, pending saves, failed-save retry and created-record selection were exercised.
