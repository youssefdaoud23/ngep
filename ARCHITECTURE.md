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

## Network boundary (0.1.1)
Default host binding is all IPv4 interfaces on port 8099. Application requests require a direct socket peer in configured RFC1918 subnets or 127.0.0.1. Common forwarding headers are rejected; they are never trusted for source attribution. CIDRs can be narrowed to a specific LAN. This is defense in depth, not a replacement for a Docker-aware firewall and router policy: SNAT and proxies can obscure peer identity. Public tunnels and reverse proxies are unsupported. Existing .env files and volumes are unchanged.

## Boundaries and gaps
Prototype only: single admin, no SSO/RBAC/tenant isolation, no TLS termination, no durable workflow queue, no real SAP adapter, no arbitrary code execution, no frontend framework, no mobile/offline. Session expiry 8h; no persistent audit log or production-grade brute-force protection. Secure cookies require HTTPS. Deploy only on trusted networks until hardening; the network filter is not a substitute for TLS or a perimeter firewall. Workflow delivery is synchronous best effort; ambiguous failures can occur, so downstream deduplication should use submission ID. Published versions are stored but no rollback UI yet.
