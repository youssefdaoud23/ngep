# NGEP delivery roadmap

Goal: an independent, self-hosted, AI-flexible enterprise application platform. Neptune is a capability benchmark, not a code source or a claim of parity. The releases below are engineering milestones, not promises of production readiness.

## Release policy

- Keep main deployable. Preserve application IDs, immutable published schemas, records, workflow jobs, and the existing Compose volume. Back up before migrations; verify rollback/restore. Never delete data to upgrade.
- Every release must have API tests, browser acceptance and Docker health checks. Use fixtures for external systems, then separately record real-system acceptance. A fixture is not live-system certification.
- Authentication and authorization are enforced on the server. No unrestricted code execution, broad external credentials, or public exposure before their explicit security gates. Never commit secrets or proprietary vendor code.
- Document operator actions, limitations, migration steps, negative tests and acceptance evidence. Do not use feature count as a parity score.

## Delivered foundation (source and automated acceptance)

- [x] 0.1–0.1.1: Docker, private-LAN boundary, drafts, publishing and authenticated runtime.
- [x] 0.2: multi-page/nested visual editor and schema v2.
- [x] 0.3: typed logical tables, records, form bindings.
- [x] 0.4: allowlisted REST API tester and GET runtime widgets.
- [x] 0.5–0.5.1: NGEP branding, durable n8n outbox, retry/history, volume migration.
- [x] 0.6–0.6.1: reviewed AI form/table generation, Ollama, Claude, OpenAI, Gemini and compatible models.
- [x] 0.7: read-only SAP OData V2/V4 metadata and entity discovery, app widgets.
- [x] 0.7 latest CI: API, JS, Docker and browser regression (run 46140487425).
- [x] 0.8.0: local RBAC, app assignments, scoped widgets and audit; CI 46143312938 passed all checks.
- [x] 0.8.1 source: encrypted AI provider vault, UI management and credential replacement.
- [x] 0.8.2 source: encrypted destination-bound integration credentials, rotation and disable.
- [x] 0.8.3 source: optional direct TLS, bounded request concurrency and crash-recoverable offline vault key rotation.
- [x] 0.8.4 source: opt-in OIDC authorization code + PKCE and explicit linked accounts.
- [x] 0.9.0 source: responsive themes/layouts, searchable palette, templates, new components, duplicate/undo/redo and optimistic atomic publication; acceptance pending.
- [x] 0.9.0–0.10.1: designer, analytics, business rules and query/action bindings passed full CI (46149924555 latest).
- [x] 0.11.0 source: published launchpad metadata, search/category/favorites, scoped deep links.
- [x] 0.12.0: scoped expiring agent credentials, stdio MCP bridge, human-reviewed draft proposals; full CI 46150831785 passed.
- [x] 0.13.0: opt-in PostgreSQL backend and verified offline migration; both SQLite and PostgreSQL jobs passed (46151417043).
- [x] 0.13.1 source: backend identity guard, frozen SQLite and verified non-divergent rollback.
- [x] 0.13.2 source: optional-column schema evolution, normalized record relationships and typed query builder.
- [x] 0.13.3: publication-pinned grid projection and browser regression fix; CI 46152718121 passed.
- [x] 0.14.0 source: isolated OData V4 transaction simulator, CSRF sessions, conditional updates and durable receipts; fixture CI passed (46157922481).
- [ ] 0.14 real SAP sandbox acceptance: explicitly deferred by operator; no real write enablement. Continue independent milestones.
- [x] 0.15.0 source: installable PWA static shell, encrypted device-only submission outbox, account-bound idempotent synchronization; fixture CI passed (46158467194).
- [x] 0.16.0: deterministic portable app packages, isolated empty-table imports, immutable-version history and rollback; CI passed (46158898594).
- [x] 0.17.0: readiness, redacted diagnostics, SQLite backup verification and safe restore staging; CI passed (46159362133).
- [x] 0.18.0 source: enterprise workspace shell and shared design tokens, catalog controls, role-aware navigation, keyboard command search and theme.
- [x] 0.18.1: early read-only UI5 XML analyzer and limited native draft conversion, before full OpenUI5/runtime work; full CI passed (46162471170).
- [x] 0.19.0: pinned React/TypeScript/Vite build and first designer island (palette/outline); CI passed (46163132134).
- [x] 0.20.0: checksum-pinned local OpenUI5 render-only comparison with sandboxed literal control model; full SQLite, PostgreSQL, Docker and browser acceptance passed (46164062329), including parent/API isolation. Preview locale explicitly set to English / en-US. Executable legacy runtime remains deferred. Canvas/properties and Puck evaluation remain follow-ups.
- [x] 0.21.0 source: generic UI5 ZIP inventory with bounds, file hashes, per-view analysis, manifest counts and script hints; full SQLite, PostgreSQL, Docker and browser CI passed (46167494315); exact Neptune export adapter remains pending.
- [x] 0.22.0 source: React canvas and component-first inspector grouping, with original canonical commands and runtime sample renderer. Local TypeScript build and full SQLite, PostgreSQL, Docker, browser CI passed (46174229929); nested drag/drop, reorder and undo/redo verified. Property controls remain existing DOM implementation.
- [x] 0.22.1 source: audit hardening of ingress, dashboard submission and binding IDs; build context and backup/version docs. See AUDIT-2026-11-28.md. Full CI passed (46176025940); merged to main.
- [x] 0.30.0 source: private portable reusable blocks, immutable versions, adjustable panels and typed inspector fields; full CI passed (46187627157), merged.
- [x] 0.29.0 source: professional application designer, React common inspector, responsive design surface and workspace acceptance; full CI passed (46186031456), merged.
- [x] 0.28.0 source: durable pure workflow runs and independent sample library; full CI passed (46184416169), merged.
- [x] 0.27.0 source: React native workflow visual editor and trace highlighting; full CI passed (46183128306), merged.
- [x] 0.26.0 source: saved native definitions and immutable publication, API/library/editor/history and database migration/restore coverage; full CI passed (46182262824), merged.
- [x] 0.25.0 source: restricted opt-in literal Neptune conversion, synthetic tests and complex-reference rejection; full CI passed (46180099497), merged.
- [x] 0.24.1 source: observed Neptune export inventory; two actual tutorial references verified; dedicated upload/API and full CI passed (46179650892); merged.
- [x] 0.24.0 source: native bounded workflow simulator and authenticated lab; graph persistence, visual designer, durable execution and external actions remain open. Full SQLite, PostgreSQL, Docker and browser CI passed (46178273412); merged to main.
- [x] 0.23.1 source: review-bound draft creation and stricter literal migration checks. Full SQLite, PostgreSQL, Docker and browser CI passed (46177877177); merged to main. Real export acceptance remains open.
- [x] 0.23.0 source: explicit literal XML-only multi-view conversion, deterministic path-scoped IDs, combined comparison model and blocked unsupported dependencies. Full SQLite, PostgreSQL, Docker and browser CI passed (46176341440); merged to main. Real Neptune adapters and behavior parity remain open.
- [ ] 0.17 remaining: independent penetration test, production load/soak tests, PostgreSQL disaster recovery rehearsal, dependency inventory/review, external monitoring and actual deployment acceptance.
- [ ] Live deployment and real AI/SAP/n8n integration acceptance: not independently verified.

## Planned releases in order

| Release | Scope | Exit criteria |
| --- | --- | --- |
| 0.8 | Enterprise identity, users, role-based access, app assignments, audit, credential management | Role/endpoint negative tests, disabled sessions revoked, no cross-app data access, secret-safe audit, encrypted credential storage and rotation test. Split into patches if necessary. |
| 0.9 | Professional visual designer, responsive components, reusable layouts, drag/drop, design tokens | Representative app parity with prior schemas; accessible keyboard editor, rich responsive runtime, reusable components, browser tests. |
| 0.10 | Business logic, events, conditions, validation, navigation, typed API parameters, workflow orchestration | Declarative bounded actions and authorization, preview/debug, tests for failures, idempotency and prohibited actions. No arbitrary code by default. |
| 0.11 | App launchpad, categories, search, favorites, assigned apps | Role-aware launchpad, direct-link authorization, mobile-friendly runtime, no draft exposure. |
| 0.12 | NGEP MCP for coding agents | Scoped credentials, read and draft tools, explicit write authorization, no secret disclosure or automatic publication; Claude Code/Codex smoke tests. |
| 0.13 | PostgreSQL, relations, query builder, schema evolution, external DB connectors | Tested SQLite-to-Postgres migration preserving IDs, versions and records; rollback rehearsal; bounded queries and permissions; concurrent load tests. |
| 0.14 | SAP transactional integration | Real authorized SAP sandbox, CSRF/session handling, read/write allowlists, least privilege, concurrency and idempotency, audit and negative tests; principal propagation/SSO where supported. |
| 0.15 | Mobile/PWA, offline data and sync | Offline queue, encrypted local storage where feasible, conflict policy, retry/deduplication, access revocation and device tests. |
| 0.16 | Project packaging, Git, dev/test/prod environments, transports, rollback | Export/import with dependency resolution, no secrets, deterministic manifests, promotion approval and recoverable rollback. |
| 0.17 | Reliability, performance and security hardening | Threat model, dependency/SBOM review, penetration testing, load/soak tests, backup/restore drills, monitoring, operational runbook. |
| 0.18 | Professional cockpit | Accessible role-aware navigation, responsive shell, consistent tokens, catalog search and regression tests. |
| 0.19 | React/TypeScript visual designer | Incremental migration, existing schema round-trip and publication parity; retain rollback path. |
| 0.20 | OpenUI5 compatibility runtime | Version-pinned open-source UI5 controls, separate isolated renderer, controlled data bridge. |
| 0.21 | Legacy application analysis | Authorized export inspection, component/dependency inventory and compatibility report. |
| 0.22 | Native and compatibility conversion | Reviewed mappings, no silent loss, unsupported items block parity. |
| 0.23 | Migration parity certification | Original-vs-migrated visual and behavioral fixtures; real authorized app acceptance separate. |
| 0.24 | Advanced visual workflows | Bounded declarative workflow graph and execution controls. |
| 1.0 | Production-ready release candidate | Acceptance on representative real workflows, independent security review, supported deployment, upgrade/rollback, operational documentation and agreed performance/reliability targets. No claim of Neptune parity without evidence. |

## Follow-up capabilities tracked across milestones

- Identity: SSO/OIDC, per-object authorization, service identities and tenant isolation; production TLS and session protection.
- Data: filters, relationships, schema evolution, reporting, export, access policy at record/field level.
- APIs: OAuth lifecycle, secure credential manager, parameter bindings, pagination, action events, governed egress.
- Automation: n8n management integration, inbound events, execution completion reconciliation, dead-letter handling and license review.
- AI: UI provider manager, encrypted API keys, model validation, iterative draft editing, prompt templates, usage budgets, provider acceptance, MCP without shell access.
- SAP: real service compatibility, transactional test cases and SAP authorization mapping. Native ABAP/Fiori coverage remains a separate research track.
- Packaging: license selection and third-party license inventory, template catalog and marketplace only after governance.

## Current milestone: v0.31 — published application bindings to pure native workflows

Implemented first source increment: deny-by-default server-side permission model for runtime users, managed local accounts, explicit app grants, scoped runtime data access and request audit. CI acceptance passed for the initial role boundary. Keep the environment-configured bootstrap admin for recovery. Do not enable public exposure or claim enterprise production readiness. AI provider vault and management UI added in 0.8.1. General integration vault added in 0.8.2; TLS and offline master-key rotation in 0.8.3. OIDC foundation added in 0.8.4. Real IdP acceptance, provider logout synchronization and stronger audit/revocation tests remain.

Visual designer foundation delivered in 0.9.0. Data-bound metrics and charts added in 0.9.1. Declarative business rules added in 0.10.0, typed GET parameter bindings and action buttons in 0.10.1; launchpad added in 0.11.0; scoped MCP access added in 0.12.0; PostgreSQL backend and offline migration added in 0.13.0; optional relationship columns, schema evolution and typed queries added in 0.13.2. Advanced relation-bound runtime forms and external DB connectors remain follow-ups. SAP transaction foundation implemented against the isolated simulator; real-system validation deferred at operator request. Continue v0.15 and later independent work. React/TypeScript palette, structure and canvas reuse original schema and mutation commands; the component-first inspector still uses existing property controls. Puck integration is deferred pending a lossless schema adapter. Next independent tracks: common React property controls, generic multi-view conversion and parity fixtures. Real deployment, IdP and integration acceptance remain external gates.

The next frontend and compatibility tracks are described in FRONTEND-AND-MIGRATION.md. No proprietary vendor sources are copied into NGEP. Exact Neptune parity is never inferred from a synthetic test or estimated feature count.


## Prioritized continuation (2026-11-28)

The exact session checkpoint is [PROGRESS.md](PROGRESS.md); the native workflow implementation plan is [WORKFLOW-DESIGN.md](WORKFLOW-DESIGN.md). Read it before starting a new task; reconcile with live GitHub main/PR state rather than restarting completed research.

| Order | Deliverable | Acceptance gate |
| --- | --- | --- |
| 1 | 0.24.1: observed Neptune export inventory | Both reference files recognized; upload, authorization and read-only boundary tested; CI green. |
| 2 | 0.25: first native literal .planet9 conversion | Preserve hierarchy, order and literal properties; unknown or lossy behavior blocks conversion; reviewed unpublished draft only; API/browser regression. |
| 3 | 0.26: native workflow definitions and versions | Persist validated graphs with optimistic edits and immutable versions; SQLite/Postgres migration and backup tests; no n8n dependency. |
| 4 | 0.27: visual workflow designer | Accessible node/edge editing, branch paths, validation, simulation and saved graph round-trip. |
| 5 | 0.28: durable native runs | Version-pinned runs, transactional queue, step receipts, restart recovery, bounded retries; then explicitly approved connectors and triggers. |
| 6 | 0.29+: professional application designer | React property inspector, reusable components, accessible layouts and regression coverage. |
| Parallel | Migration parity | Binding/event mapping, capability-limited compatibility runtime, real Neptune fixtures and original-vs-migrated behavior evidence. |
| Release gate | Enterprise deployment | Tenant/data policies, live SAP/IdP/AI acceptance, independent security review, load tests and recovery rehearsal. |

No SAP sandbox is presently available. Do not block independent milestones on it. Do not start or change the existing Neptune installation or n8n without operator approval. These version numbers are planned increments, not feature-parity percentages.
