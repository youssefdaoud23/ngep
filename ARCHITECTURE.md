# Architecture

## Implemented (0.1)
Browser designer and runtime -> authenticated same-origin HTTP API -> SQLite.
Optional outbound workflow adapter -> operator-configured n8n webhook.
One instance, one administrator; session IDs and CSRF tokens are held in process memory, and restart invalidates sessions. Password supplied by operator through environment. No public application runtime. SQLite uses transactions and foreign keys; publishing stores immutable version snapshots. Submissions reference a specific published version. Browser rendering uses DOM text APIs, not user HTML. Backend validates field types, required inputs and version. Fixed operator webhook destination, no per-app arbitrary URLs.

## Decisions
A dependency-free Python/JavaScript vertical slice precedes the planned React/Puck and PostgreSQL architecture. This minimizes install complexity and validates the versioned application schema and workflow contract. The frontend is disposable; keep the schema/API migration-compatible. Move to PostgreSQL before concurrent multi-instance deployment. Keep workflow engine independent and use customer-operated n8n; commercial embedding requires license review. No proprietary Neptune code or customer data.

## Designer schema (0.2)
Version 2 stores pages with recursive component trees; IDs are globally unique within a schema, including page IDs. Container depth and component counts are bounded by server validation. Input values remain keyed by stable component IDs across pages; decorative components never enter submissions. Legacy flat schemas remain valid and unchanged in the database; the editor converts a draft to v2 only on save. Published snapshots and existing records are preserved. Multi-page runtime collects one record; it does not yet support arbitrary navigation, data sources or component scripts. The dependency-free frontend continues for this milestone; React/Puck is deferred until the richer schema and event/data-binding contracts are established.

## Data catalog (0.3)
Additive SQLite tables data_tables and data_records store immutable typed column definitions and JSON records with stable IDs, revisions and archive flags. All access uses parameterized queries; no arbitrary SQL or physical dynamic table creation. The existing authenticated administrator manages all tables. v2 schemas optionally reference a form data_binding (one target table, input IDs mapped to column keys) and read-only data_table components. Server validates table references and field compatibility; publication requires mappings for required columns. Submission and structured record insertion share one transaction; webhook dispatch remains after commit. List operations are paged, record size bounded, and writes check revision. No per-app ACLs, relations, indexes on logical fields, schema changes or external database access yet. PostgreSQL is deferred until the catalog contract is established.

## REST API designer (0.4)
Immutable api_operations definitions reference operator-approved origins and optional environment token aliases. All execution is authenticated and CSRF protected. Direct pinned IPv4 transport, verified HTTPS, no redirects or arbitrary headers; only explicitly approved origins, with link-local/reserved targets rejected. Non-GET requires explicit confirmation in the tester. The schema v2 api_result component references a GET operation and optional JSON path; loads on user action and renders text-safe JSON or a bounded table. No automated writes, dynamic parameters, per-app ACLs or response persistence. An operator-approved origin is a trust boundary, not a sandbox for arbitrary hosts. No default outbound access.

## NGEP Automation (0.5)
The transactional SQLite outbox (automation_jobs, automation_attempts) is linked to submissions; a single process worker claims queued jobs under BEGIN IMMEDIATE and sends outside transactions. Target aliases resolve only to operator-configured URLs and tokens; a destination hash prevents silent redirection after configuration changes. No redirects, proxy environment routing, response body persistence or secret exposure. Stable idempotency keys are sent but the receiver must deduplicate. Default manual retry; explicit idempotent targets may retry uncertain responses at most three times. Interrupted running jobs are marked uncertain during startup; the design is single-instance, not exactly-once delivery. Legacy pending jobs are not replayed. No n8n execution completion signal. Active identifiers use NGEP. A one-time migration copies the legacy volume and recovers configuration from container metadata; the original data remains untouched.

## NGEP AI (0.6)
Configured provider endpoints are separate from the REST catalog. Fixed transport paths, verified HTTPS for credentials/cloud, validated/pinned IPv4 and no redirects. Only static instructions and an explicit prompt are sent, never application records. One concurrent generation per process; no persistence during generation. Model output is untrusted and restricted to a small recursive component schema with server-assigned IDs; no existing integrations or scripts. The review endpoint creates a new unpublished draft and optionally a new logical table with deterministic typed bindings in one transaction. The user must publish manually. No schema migration, model hosting, AI agent tools, or existing-app editing.

## SAP Connector (0.7)
Operator-configured OData roots with optional HTTPS basic or bearer authentication and entity allowlist. Separate read-only endpoints for metadata and bounded entity reads. Metadata XML rejects DTD/entity declarations and resolves entity types/keys, including simple inheritance. V2 d.results and V4 value payloads map to scalar fields; no next-link following or arbitrary queries. SAP components reference service alias and entity set. No stored SAP credentials in application schema. The operator must not repoint an existing alias to an unrelated system. No write actions or principal propagation. Fixture tests are not real SAP acceptance.

## Identity and scoped runtime (0.8)
Additive users, app_grants and audit_events tables; original environment account stays a recovery administrator. Managed credentials are salted PBKDF2-SHA256; user role/enable/revision checked against persistent state on each authenticated request. Admin and developer are trusted globally; runtime users have a deny-by-default route allowlist and per-app published access checks. Runtime widgets resolve their exact node from the current immutable published version, never caller-selected integration/table IDs, and API JSON paths are projected server-side. Role/assignment/password changes invalidate old sessions. Audit is best-effort request outcome persistence after route completion; no request contents. No per-record/field rules, tenant isolation, SSO, vault, transactional audit, or public exposure.

## Managed AI credentials (0.8.1)
Dedicated vault metadata and encrypted provider rows; AES-256-GCM with independent nonces and associated data binding alias/revision/enabled. The master key is a separate persistent Docker volume, generated once with 0600 permissions and checked against a database fingerprint at startup. Admin-only metadata/CRUD/test API, no plaintext key reads. Active catalog combines environment providers (read-only, take precedence) and managed entries, with revision checks and no retained key reuse across changed endpoints. No external KMS; master-key rotation is an offline operation. Integration credentials use the same authenticated encryption with a distinct namespace and immutable destination bindings; managed REST keys are origin-scoped, SAP/n8n aliases are bound to exact configured destinations and resolved at read/delivery time.

## Transport and vault maintenance (0.8.3)
Optional direct TLS with operator certificates, secure cookies and TLS 1.2 minimum. Bounded server worker slots and socket read/handshake timeouts; no raw request URLs in access logs. A persistent advisory lock excludes multiple processes and offline key rotation. Rotation stages and fsyncs a new key before the SQLite re-encryption transaction, then atomically promotes it; startup resolves interrupted rotation by the committed fingerprint. A key backup must match the database snapshot.

## OIDC (0.8.4)
Optional single issuer, explicit HTTPS endpoints and confidential client, authorization code + S256 PKCE, one-time browser-bound state, nonce and signed RS256 ID tokens with issuer/audience/subject/time checks. Only existing enabled managed accounts explicitly linked by issuer/client/subject can sign in. Local account roles remain authoritative; no email linking or automatic provisioning. Tokens are ephemeral. Direct TLS and real IdP configuration required. No provider logout synchronization, group mapping or live IdP certification.

## Visual designer (0.9)
Optional schema-v2 theme and page layout enums, per-node width and controlled component types. Rendering uses validated attributes and static CSS, no user code. Editor history is local; duplicates receive new IDs. Additive draft_revision column and BEGIN IMMEDIATE compare-and-swap protect concurrent edits and atomically create publication snapshots. All legacy published schemas remain unchanged.

## Analytics (0.9.1)
Bounded parameterized SQLite JSON aggregation over typed table records. Metric and grouped chart specifications reference a table and validated columns. Runtime resolves only exact published widgets; direct analytics APIs remain developer/admin only. No arbitrary SQL; 3-second best-effort query limit and top 12 groups.

## Declarative logic (0.10)
Validated bounded rule list in schema-v2 with typed conditions, deterministic visibility/required/rejection/workflow effects, no evaluation of code. Sources may not be visibility targets. Server validates source values, clears hidden values, enforces conditional required/rejection, and decides workflow delivery within the submission transaction. Frontend mirrors effects; published schema remains authoritative.

## Runtime events (0.10.1)
Allowlisted GET query names declared by immutable API operations; published widget maps names to validated always-visible form inputs. Encoded parameters cannot override fixed queries or destinations. Action buttons invoke only existing local navigation/reset/submit/refresh operations. No user code or unrestricted external mutations.

## Launchpad (0.11)
Published snapshot metadata, scoped list query, account-specific persistent favorites and authenticated runtime deep links. No access inferred from favorite or link. Metadata versioned with published app, no draft information in launchpad. Additive table only.

## Agent access (0.12)
Separate TLS/loopback-only bearer endpoints, SHA-256 digests of high-entropy tokens, explicit app grants and read/propose permissions. The local stdio bridge exposes only scoped list/read/proposal operations. Human-reviewed proposal queue uses optimistic draft revisions, protected integration bindings and current credential validity. Acceptance is a draft transaction; published data remains immutable. No general session authentication, shell, records or provider credentials through agent access. No live client acceptance yet.

## PostgreSQL backend (0.13)
Optional PostgreSQL 16 adapter retaining typed JSON-record storage and parameterized SQL. Dedicated schema, transaction-scoped advisory writer lock matching existing SQLite single-writer semantics, process advisory instance lock, bounded statements, fail-stop on guard loss. Explicit offline migration validates all source tables, copies in FK order and verifies row counts/hashes plus encrypted vault data before marking destination ready. SQLite remains unchanged/default; no reverse migration, multi-instance scaling or physical relational designer yet.

## Network boundary (0.1.1)
Default host binding is all IPv4 interfaces on port 8099. Application requests require a direct socket peer in configured RFC1918 subnets or 127.0.0.1. Common forwarding headers are rejected; they are never trusted for source attribution. CIDRs can be narrowed to a specific LAN. This is defense in depth, not a replacement for a Docker-aware firewall and router policy: SNAT and proxies can obscure peer identity. Public tunnels and reverse proxies are unsupported. Existing .env files and volumes are unchanged.

## Boundaries and gaps
Prototype only: local RBAC, optional OIDC, no tenant isolation, optional direct TLS, no live SAP acceptance or transactional SAP writes, no arbitrary code execution, no frontend framework, no mobile/offline. Session expiry 8h; no tamper-proof transactional audit or production-grade brute-force protection. Secure cookies require HTTPS. Deploy only on trusted networks until hardening; the network filter is not a substitute for TLS or a perimeter firewall. Workflow delivery is asynchronous via a durable outbox; ambiguous failures still require downstream deduplication. Published versions are stored but no rollback UI yet.
