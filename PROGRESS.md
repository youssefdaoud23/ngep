# NGEP continuation checkpoint

Updated 2026-11-28 (Europe/Prague). Canonical repository: https://github.com/youssefdaoud23/ngep

## Verified baseline

- Current implementation: v0.29.0; merge commit a2b0df64d61860d32059da6cb533f601a7e423a9. Documentation may advance main beyond that commit; verify the remote head.
- v0.29.0 professional designer: PR 12, exact head 18fbbb3193853a61ec958f657dacef2d46ebd5f8, CI 46186031456 both jobs passed including Docker/browser, React build and 78 local tests (76 pass, 2 skip). Compact command toolbar, independent desktop panes, icon library, collapsible outline, React common inspector, design width controls, page/application disclosures and status footer. Canonical schema/runtime unchanged; advanced binding controls remain DOM-based. Public Neptune App Designer docs informed general workspace conventions only; no vendor assets or code. Screenshot capture is optional in browser tests, not executed; upload workflow edit declined by GitHub credential scope and removed. No live visual inspection of the production deployment.
- v0.28.0 durable pure native runs and sample library: PR 11, CI 46184416169 passed (SQLite, PostgreSQL, Docker and browser). Local suite: 78 tests, 76 passed, 2 skipped, 0 failed. Published-version runs, actor/request deduplication, atomic trace receipts and bounded restart recovery accepted. Four explicit independent synthetic samples: purchase request, inventory dashboard, approval routing and incident routing. API test verified inventory total 190 to 200 after submission; browser verified sample creation, live dashboard and durable workflow receipt.
- v0.23.1 migration review hardening: PR 5, CI 46177877177 passed, merged.
- v0.24.0 native bounded workflow simulation: PR 6, CI 46178273412 passed, merged.
- v0.24.1 Neptune export inventory: PR 7, merge 415ee104d2c1687e6597eb584ff92e85128a67f5, CI 46179650892 passed (including targeted upload/API and browser tests).
- v0.26.0 saved native workflows: PR 9, CI 46182262824 passed (including versioned workflow migration/restore and browser lifecycle); 74 local tests, 72 passed, 2 skipped. Published workflow versions do not dispatch runs.
- v0.27.0 visual editor: PR 10, merge 0f48077dcdf907e55070ec1e9bd507907fd87758; TypeScript/Vite build passed, initial browser attempt failed on selector accessible names, corrected head 1d63730c6973d38fdfd810b0b311e59f483fdc3b passed both CI jobs 46183128306, including visual edit/save/history/trace browser acceptance. No new dependencies. Auto-layout only; no freeform layout persistence.
- v0.25.0 literal Neptune conversion: PR 8, CI 46180099497 passed (SQLite, PostgreSQL, Docker and browser). Local full suite: 72 tests, 70 passed, 2 skipped, 0 failed.
- Explicit conversion accepts the narrow observed .planet9 single-App/Page hierarchy, supported literal standard UI5 properties, stable names, ordered positions and review fingerprints. Creates an unpublished native draft only. No proprietary runtime execution, auto-publish or real application equivalence claim.
- Two vendor tutorial exports observed: Base64 UTF-8 JSON root app.objects, 104/105 objects, 135/137 attributes, 14 model entries each. Public reference: https://github.com/neptune-software-marketplace/neptunesoftware-dxp-abb-odata-workorders-offline . The finished reference was correctly blocked by the new converter because of scripts, bindings, model and unsupported controls. Do not redistribute reference files. Successful conversion was verified on independent synthetic fixtures, not a simple export from a running licensed Neptune.
- MacBook Pro reference image neptunesoftware/planet9:v23.10.10 present, no container. Do not start it without approval. Actual legacy behavior remains unverified.
- Production Mac Mini checkout /srv/data/ngep has not been updated or independently verified. Existing n8n untouched.

## Exact continuation

1. Continue v0.30 designer usability and reusable blocks: follow [DESIGNER-DESIGN.md](DESIGNER-DESIGN.md). Implement user-owned validated reusable block definitions with fresh component IDs and explicit dependency remapping or rejection; continue typed advanced inspector, panel sizing and keyboard navigation. Preserve schema/runtime and draft publication boundaries. Verify actual screenshots against synthetic sample apps when possible.
2. Continue native automation after v0.28 pure-run acceptance: published app bindings, explicit triggers, scheduling and capability-limited external actions in separately tested increments. Do not treat pure-run recovery as external exactly-once delivery. Add data retention and granular run authorization before production. Keep existing n8n delivery independent.
3. Continue Neptune migration in parallel, starting with authorized simple real .planet9 export plus behavior observations; expand literal properties, binding/event adapters and unsupported controls with explicit acceptance gates. Complex tutorial remains a blocker fixture, not a migrated app.
4. Continue professional React designer, security hardening and live integration acceptance per ROADMAP.md.

## Working rules

Use Joe MCP on authorized MacBook Pro as normal joe user; temporary project checkout under /tmp, disposable dependency caches, remove all project-owned downloads and scratch files after safely pushing work. No production edits, no unrelated files or shared caches. No SAP sandbox available; continue synthetic milestones. Current task checkpoint: task_5ebd3121613b461fac8b750d22733152. Verify live GitHub state at each continuation. Keep this file current with actual outcomes, not promises.
