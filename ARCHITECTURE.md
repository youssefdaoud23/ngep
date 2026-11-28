# Architecture

## Implemented (0.1)
Browser designer and runtime -> authenticated same-origin HTTP API -> SQLite.
Optional outbound workflow adapter -> operator-configured n8n webhook.
One instance, one administrator; session IDs and CSRF tokens are held in process memory, and restart invalidates sessions. Password supplied by operator through environment. No public application runtime. SQLite uses transactions and foreign keys; publishing stores immutable version snapshots. Submissions reference a specific published version. Browser rendering uses DOM text APIs, not user HTML. Backend validates field types, required inputs and version. Fixed operator webhook destination, no per-app arbitrary URLs.

## Decisions
A dependency-free Python/JavaScript vertical slice precedes the planned React/Puck and PostgreSQL architecture. This minimizes install complexity and validates the versioned application schema and workflow contract. The frontend is disposable; keep the schema/API migration-compatible. Move to PostgreSQL before concurrent multi-instance deployment. Keep workflow engine independent and use customer-operated n8n; commercial embedding requires license review. No proprietary Neptune code or customer data.

## Boundaries and gaps
Prototype only: single admin, no SSO/RBAC/tenant isolation, no TLS termination, no durable workflow queue, no real SAP adapter, no arbitrary code execution, no frontend framework, no mobile/offline. Session expiry 8h; no persistent audit log or production-grade brute-force protection. Configure secure cookies when behind HTTPS. Deploy only on trusted networks until hardening. Workflow delivery is synchronous best effort; ambiguous failures can occur, so downstream deduplication should use submission ID. Published versions are stored but no rollback UI yet.
