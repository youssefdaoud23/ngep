# Native workflow persistence and execution plan

## Baseline
The existing native_workflow.py validator/interpreter is pure, deterministic and bounded. Keep its format and node semantics canonical. The existing automation.py n8n outbox remains separate; no n8n configuration changes or replacement of active jobs.

## 0.26 — saved workflow definitions
- Add native_workflows and native_workflow_versions, with opaque IDs, canonical validated graph JSON, optimistic draft_revision, and immutable published version snapshots. A version belongs to one workflow. No deletion/renaming of published history.
- Add both tables to studio.initialize_schema and the dependency-ordered migrate_database.TABLES manifest; preserve old databases through additive initialization. Existing backup verifies all tables; exercise actual saved records in migration/restore tests, including checksums.
- Use existing developer/admin API authorization and CSRF; runtime users cannot access drafts, edit, publish or simulate arbitrary graphs. Extend identity.audit route patterns; never log graph content or input values.
- Create/read/update/publish/list/history endpoints with explicit expected_revision checks and transactional version increment. Simulate a validated draft or selected immutable version; neither simulation nor publication triggers execution.
- Workflow lab UI: list, new, edit/save, revision conflict feedback, publish and inspect immutable history. Preserve standalone simulation. No external effect, schedule or real dispatch until later milestones.
- Acceptance: both SQLite and PostgreSQL, canonical graph round-trip, stale revision rejection, immutable versions, authorization/CSRF, unchanged legacy n8n jobs, upgrade/migration and backup verification, browser lifecycle and Docker health. Test re-opening an existing database.

## 0.27 — graph editor
Build visual node and branch-edge editing on the same graph format, not another workflow schema. Maintain keyboard navigation, accessible connection editing, node palette, validation/error feedback, deterministic graph round-trip, and simulation trace highlighting. Start with existing four node types and no third-party runtime dependencies until justified.

## 0.28 — durable execution
Separate version-pinned run queue, immutable inputs, bounded step receipts, unique idempotency key and terminal state. Reserve runs transactionally, claim under a lock, and distinguish safe retry from uncertain external effects. Pure graphs first; durable execution does not imply exactly-once third-party effects. Require explicit published-app binding and authorization before submission triggers. Add explicit approved integration capabilities, scheduling and inbound hooks only after separate threat-model and failure/recovery acceptance. No arbitrary code, generic network access or credential exposure.
