# Native workflow persistence and execution plan

## Baseline
The existing native_workflow.py validator/interpreter is pure, deterministic and bounded. Keep its format and node semantics canonical. The existing automation.py n8n outbox remains separate; no n8n configuration changes or replacement of active jobs.

## 0.26 — saved workflow definitions (accepted; PR 9 / CI 46182262824)
- Add native_workflows and native_workflow_versions, with opaque IDs, canonical validated graph JSON, optimistic draft_revision, and immutable published version snapshots. A version belongs to one workflow. No deletion/renaming of published history.
- Add both tables to studio.initialize_schema and the dependency-ordered migrate_database.TABLES manifest; preserve old databases through additive initialization. Existing backup verifies all tables; exercise actual saved records in migration/restore tests, including checksums.
- Use existing developer/admin API authorization and CSRF; runtime users cannot access drafts, edit, publish or simulate arbitrary graphs. Extend identity.audit route patterns; never log graph content or input values.
- Create/read/update/publish/list/history endpoints with explicit expected_revision checks and transactional version increment. Simulate a validated draft or selected immutable version; neither simulation nor publication triggers execution.
- Workflow lab UI: list, new, edit/save, revision conflict feedback, publish and inspect immutable history. Preserve standalone simulation. No external effect, schedule or real dispatch until later milestones.
- Acceptance: both SQLite and PostgreSQL, canonical graph round-trip, stale revision rejection, immutable versions, authorization/CSRF, unchanged legacy n8n jobs, upgrade/migration and backup verification, browser lifecycle and Docker health. Test re-opening an existing database.

## 0.27 — graph editor (accepted; PR 10 / CI 46183128306)
Build visual node and branch-edge editing on the same graph format, not another workflow schema. Maintain keyboard navigation, accessible connection editing, node palette, validation/error feedback, deterministic graph round-trip, and simulation trace highlighting. Start with existing four node types and no third-party runtime dependencies until justified.

## 0.28 — durable execution (pure manual runs accepted; PR 11 / CI 46184416169)
Separate version-pinned run queue, immutable inputs, bounded step receipts, unique idempotency key and terminal state. Reserve runs transactionally, claim under a lock, and distinguish safe retry from uncertain external effects. Pure graphs first; durable execution does not imply exactly-once third-party effects. Require explicit published-app binding and authorization before submission triggers. Add explicit approved integration capabilities, scheduling and inbound hooks only after separate threat-model and failure/recovery acceptance. No arbitrary code, generic network access or credential exposure.

### 0.28 implementation sequence (implemented; external actions remain separate)

First durable run scope is pure published graphs, manually queued by trusted developers/admins. Do not expose triggers, app bindings, scheduling, HTTP or SAP actions in the initial release.

1. Add native_workflow_runs (opaque run ID, workflow_id/version FK, canonical input JSON, input hash, request/idempotency ID, initiating actor, queued/running/completed/failed status, attempt counter, timestamps, bounded result JSON) and native_workflow_run_steps (run ID, ordered step index, node ID, outcome, next node). Include both in the ordered migration manifest after workflow definitions and versions. Decide explicit input/result retention and sensitive data policy before production; no inputs/traces in audit messages.
2. POST a confirmed manual run with a specific immutable published version and high-entropy request ID. Canonicalize/validate bounded scalar inputs before reservation. Deduplicate the same request ID within the actor scope only when workflow/version/input digest matches; conflict otherwise. Never silently switch to a newly published version or execute a draft.
3. Claim queued runs under the existing database writer lock; release transaction before pure evaluation. Persist outcome and ordered bounded trace atomically. If interrupted, requeue only this pure idempotent computation under a bounded recovery count; distinguish future side-effecting work as uncertain, never reuse this automatic recovery policy for external effects.
4. Implement a separate native worker and read-only list/detail/history, status and bounded pagination. Expose queue confirmation, immutable version selection and execution receipt in the UI. Preserve native dry-run simulation separately. Existing automation.py n8n queue remains untouched.
5. Test concurrent claims, duplicate request conflicts, version pinning across edits/publication, missing input failures, restart after claim and before commit, recovery limits, non-operator authorization/CSRF, SQLite/Postgres row checksums, backup/restore, browser lifecycle, and unchanged n8n jobs. Use synthetic data only. Fail closed on unsupported nodes. A green pure-run milestone is not external exactly-once certification.

Later milestones: published application event binding with actor authorization and transactional reservation; scheduler and inbound webhook registration with explicit authentication and dedupe; then separately authorized capability-limited API/data/SAP nodes with destination binding, replay policy, durable per-effect receipts and safe uncertain state. Keep user data and existing n8n deployment separate.


## 0.31 — native workflow binding on application submission (next)

Initial scope: pure internal workflows only. Add an optional version-pinned app schema binding using the existing native workflow identifiers and published version numbers. Map named workflow input fields to validated application input IDs or explicitly typed constants; do not infer mapping from labels. Validate draft and publication separately, reject missing published versions, invalid/hidden mappings and unsupported types. Published snapshots preserve the exact version and mapping. Reuse normalized submitted values only after server-side rule and field validation.

Refactor the pure run reservation to accept an existing writer transaction, so the submission, linked data record (if any), existing offline receipt, and native run reservation either commit together or roll back together. Derive a separate namespaced stable idempotency key from the immutable submission identity, never from mutable draft data or the latest version. Preserve current manual-run API and n8n outbox behavior; test interaction explicitly. Runtime submitters cannot invoke arbitrary graphs or inspect operator history. Bound and validate mapped input before persistence. Do not disclose input/result contents in audit messages.

Add designer selection and mapping controls, explicit published binding/version display and submission receipt link for authorized developers. Test SQLite/Postgres, duplicate offline submissions, publish/version pinning, invalid bindings, conditional values, transaction rollback, permission boundaries, legacy n8n jobs, backup/migration and browser sample. Decide retention and per-run access before production. Defer scheduling, webhooks and external actions to later separately accepted increments.
