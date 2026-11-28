# NGEP continuation checkpoint

Updated 2026-11-28 (Europe/Prague). Canonical repository: https://github.com/youssefdaoud23/ngep

## Verified baseline

- Main implementation head before this documentation update: ec32b57224116c7066f976825ce31bae52aab51a (v0.24.0).
- v0.23.1 migration review hardening: PR 5, CI 46177877177 passed, merged.
- v0.24.0 native bounded workflow simulation: PR 6, CI 46178273412 passed, merged. Local 64 tests: 62 passed, 2 skipped. No persisted graph/run or external effects yet.
- v0.24.1 Neptune inventory: PR 7, head 81e83b535c647b070a3c15c0eb4849fd457d4437, CI 46178847502 smoke/Postgres both passed. Still open, targeted upload/API acceptance outstanding.
- Two actual vendor tutorial exports observed: Base64 UTF-8 JSON, root app.objects, 104/105 objects, 135/137 attributes, 14 model entries each, no missing parents/cycles. Public reference: https://github.com/neptune-software-marketplace/neptunesoftware-dxp-abb-odata-workorders-offline . Do not redistribute the files.
- MacBook Pro reference image neptunesoftware/planet9:v23.10.10 is present, but container absent. Do not start it without approval. Actual legacy behavior not certified.
- Production Mac Mini checkout /srv/data/ngep: not updated or independently verified. Existing n8n untouched.

## Exact continuation

1. Finish PR 7 targeted API and browser upload tests; merge only exact green head.
2. Implement opt-in literal .planet9 conversion against independently authored fixtures and observed structural metadata; fail closed on unsupported attributes, scripts, models, custom components and unknown hierarchy. No automatic publication or real-runtime parity claim.
3. Advance native workflows through persistence, visual editing and durable runs (ROADMAP.md).

## Working rules

Use Joe MCP on authorized MacBook Pro as normal joe user; temporary project checkout under /tmp, disposable dependency caches, remove all project-owned downloads and scratch files after safely pushing work. No production edits, no unrelated files or shared caches. No SAP sandbox available; continue synthetic milestones. Current task checkpoint: task_5ebd3121613b461fac8b750d22733152. Verify live GitHub state at each continuation. Keep this file current with actual outcomes, not promises.
