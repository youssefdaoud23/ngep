# NGEP frontend and migration architecture

## Goal

Make NGEP a professional, independent enterprise development platform. Preserve existing application schemas, IDs, versions, database records and server-side controls. Neptune is a compatibility target, not a source of proprietary code. Do not claim feature or behavioral parity without evidence.

## Frontend increments

0.18 establishes shared semantic design tokens, workspace navigation, global destination search, account chrome, responsive layouts, light/dark modes and application library controls. It deliberately reuses the existing renderer to avoid a big-bang rewrite.

0.19 introduces an independently built React + TypeScript frontend with Vite, a local component system based on shadcn/ui and Tailwind, and a typed API client. Evaluate Puck against the existing nested schema and drag/drop behavior; maintain stable IDs and use a lossless schema adapter, not a second canonical schema. Introduce rich grids using TanStack Table, charts using ECharts, and later a sandbox-aware code editor (Monaco). Pin dependencies, retain lockfile and licenses, build locally into Docker, serve only approved static assets, no CDN or remote runtime code. Add component, keyboard, responsive, visual regression and complete old-schema round-trip tests. Replace screens incrementally; do not remove the existing implementation until acceptance.

## Compatibility and migration tracks

0.20: a separately isolated OpenUI5 renderer using pinned, locally hosted Apache-2.0 open-source distribution. Start with standard controls, XML view structure, models and binding paths. Imported source is untrusted. No arbitrary JavaScript execution in the Studio origin. Any eventual executable compatibility runtime must use a separate origin and explicit capability-limited broker (not cookies, generic network access or parent DOM); CSP, strict postMessage protocol and negative tests required. Use original app-owned source only with authorization. Proprietary Neptune helpers must be independently implemented from documented behavior; do not copy vendor runtime or use unlicensed SAPUI5-only controls.

0.21: read-only import analyzer, start with authorized exported source artifacts or synthetic fixtures. Inventory files, versions, controls, IDs, hierarchy, bindings, translations, event handlers, models, API/AJAX calls, custom CSS and external dependencies. Bound input size and depth, reject archive traversal and external entities, never execute or fetch content during analysis. Real export formats vary by Neptune edition/version; support explicitly identified formats only. Unknown formats return an unsupported report, not a guessed conversion.

0.22: two conversion modes: native schema conversion for supported controls and declarative events; compatibility mode for supported UI5 structure. Preserve source IDs where valid or emit explicit deterministic mapping. Produce a draft, never auto-publish. Unmapped controls/scripts/models/API calls remain visible blockers; never silently discard functionality. External integrations are disconnected until manually authorized and remapped. ABAP behavior remains on the SAP backend; no claim of automatic ABAP translation.

0.23: parity harness with input/output traces, navigation, bindings, visible state, screenshots at multiple sizes, expected integration calls, error behavior and data changes. Synthetic fixtures run on both sides; authorized sanitized legacy exports and original runtime observations are needed for real certification. Record per-test pass/fail/not-tested and environment/version; unresolved dependencies block full equivalence. Never claim all Neptune apps run unchanged.

## Acceptance and licensing

Public repository: synthetic examples and independently written adapters only. Never upload customer application exports, credentials, proprietary runtime files or SAP business data. Before real migration obtain permission to use a sanitized export and observe original behavior; confirm relevant licenses. No SAP sandbox is required for synthetic analyzer and renderer work. Live SAP and production security acceptance remain separate. Real application migration certification needs original expected behavior even without a SAP sandbox.

Early increment 0.18.1 implements static standalone UI5 XML analysis and limited native conversion. This is independent of the full OpenUI5 renderer; see MIGRATION.md for exact scope and blockers.

0.19.0 implementation: React 19 and TypeScript 5 with pinned Vite 7 and npm lockfile; a separate mounted tool pane renders a schema projection and invokes existing designer commands. This first increment is not a complete React rewrite or Puck integration. The application canvas, inspector and runtime remain original until parity tests establish replacement safety.

0.20.0 adds a render-only OpenUI5 comparison for the analyzer's literal subset. The preview uses an opaque-origin browser sandbox, local pinned framework assets and no imported executable source. A future executable legacy runtime still requires a separately isolated origin and a reviewed capability broker; this preview is not that runtime.

0.21.0 adds generic read-only ZIP inventory, bounded in memory with no file extraction or script execution. It classifies files, counts manifest declarations and reports lexical controller hints and per-view findings. Real Neptune package adapters, cross-file model/event mapping and behavior parity remain open.

0.22.0 (frontend milestone): React now owns nested canvas selection, drop zones and reorder chrome. The existing renderer supplies inert sample nodes; a stable bridge invokes the canonical draft commands. Existing inspector controls are grouped component-first, not rewritten yet. Puck adoption is deferred rather than introducing a second schema/drag-and-drop engine before the nested layout, IDs, bindings and history contract have a lossless round-trip adapter. No dependency was added. Real Neptune package conversion remains a separate compatibility track.

Puck assessment (documentation review): nested layouts are supported via slot fields storing arrays of ComponentData; custom fields and onChange are available. A safe spike must map NGEP pages and nested components to Puck and back without losing IDs, field mappings, rule references, integration configuration, page metadata or unknown supported properties. Keep NGEP canonical and validate unchanged round trips before adding a dependency. References: https://puckeditor.com/docs/editor/api-reference/fields/slot and https://puckeditor.com/docs/editor/api-reference/components/puck .
