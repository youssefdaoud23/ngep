# NGEP continuation checkpoint

Updated 2026-11-28 (Europe/Prague). Canonical repository: https://github.com/youssefdaoud23/ngep

## Verified baseline

- Current implementation: v0.25.0; merge commit 0e0a464c706e198c396a0366a82fa199b061d130. Documentation may advance main beyond that commit; verify the current remote head.
- v0.23.1 migration review hardening: PR 5, CI 46177877177 passed, merged.
- v0.24.0 native bounded workflow simulation: PR 6, CI 46178273412 passed, merged.
- v0.24.1 Neptune export inventory: PR 7, merge 415ee104d2c1687e6597eb584ff92e85128a67f5, CI 46179650892 passed (including targeted upload/API and browser tests).
- v0.25.0 literal Neptune conversion: PR 8, CI 46180099497 passed (SQLite, PostgreSQL, Docker and browser). Local full suite: 72 tests, 70 passed, 2 skipped, 0 failed.
- Explicit conversion accepts the narrow observed .planet9 single-App/Page hierarchy, supported literal standard UI5 properties, stable names, ordered positions and review fingerprints. Creates an unpublished native draft only. No proprietary runtime execution, auto-publish or real application equivalence claim.
- Two vendor tutorial exports observed: Base64 UTF-8 JSON root app.objects, 104/105 objects, 135/137 attributes, 14 model entries each. Public reference: https://github.com/neptune-software-marketplace/neptunesoftware-dxp-abb-odata-workorders-offline . The finished reference was correctly blocked by the new converter because of scripts, bindings, model and unsupported controls. Do not redistribute reference files. Successful conversion was verified on independent synthetic fixtures, not a simple export from a running licensed Neptune.
- MacBook Pro reference image neptunesoftware/planet9:v23.10.10 present, no container. Do not start it without approval. Actual legacy behavior remains unverified.
- Production Mac Mini checkout /srv/data/ngep has not been updated or independently verified. Existing n8n untouched.

## Exact continuation

1. Start v0.26 from current main: implement saved workflow definitions, optimistic draft revisions and immutable version publication using the pure existing native_workflow validator. Follow [WORKFLOW-DESIGN.md](WORKFLOW-DESIGN.md); add schema and migration manifest tables, tests and UI lifecycle. Do not repeat completed analyzer/conversion or simulator work.
2. v0.27 visual graph editing, then v0.28 durable runs. Keep existing n8n delivery independent.
3. Continue Neptune migration in parallel, starting with authorized simple real .planet9 export plus behavior observations; expand literal properties, binding/event adapters and unsupported controls with explicit acceptance gates. Complex tutorial remains a blocker fixture, not a migrated app.
4. Continue professional React designer, security hardening and live integration acceptance per ROADMAP.md.

## Working rules

Use Joe MCP on authorized MacBook Pro as normal joe user; temporary project checkout under /tmp, disposable dependency caches, remove all project-owned downloads and scratch files after safely pushing work. No production edits, no unrelated files or shared caches. No SAP sandbox available; continue synthetic milestones. Current task checkpoint: task_5ebd3121613b461fac8b750d22733152. Verify live GitHub state at each continuation. Keep this file current with actual outcomes, not promises.
