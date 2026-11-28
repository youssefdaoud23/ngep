# NGEP security boundary and threat model

This document is a design review, not an independent audit. NGEP is single-instance, private-LAN-first prototype software. Do not expose it through a public tunnel, router forwarding or an untrusted proxy.

| Boundary | Existing controls | Residual risk / production gate |
| --- | --- | --- |
| Network | Direct source allowlist, forwarding header rejection, optional direct TLS, bounded request threads | NAT/source rewriting, local malicious hosts, firewall rules and trusted certificates require operator verification. |
| Identity | Local password hashing, expiring sessions, CSRF, RBAC, assigned apps, opt-in OIDC | Trusted developers/admins have broad workspace privileges; no full multi-tenant isolation or device management. IdP integration needs live verification. |
| Data | Parameterized SQL, validated schemas/values, immutable published snapshots, scoped widgets | Row/field-level policy beyond app projection, audit retention and high-volume database performance need review. |
| Integrations | Explicit origins, pinned IPv4 DNS resolution, no redirects, credential vault, bounded responses | Approved destinations and developers must be trusted; not a hardened egress gateway. No real SAP writes. |
| Coding agents | Scoped hashed tokens, expiry/revocation, reviewed draft proposals | Granted drafts may contain sensitive information; human review required. No shell or record access via MCP. |
| Offline | AES-GCM, passphrase-derived keys, account-bound submission receipts, no auth API cache | Device compromise, XSS, weak passphrases and browser storage loss remain risks. |
| Packages | Validated canonical JSON, checksum, new isolated empty tables, no transferred integrations | Checksums are not authenticity signatures. Review labels/descriptions for confidential data. |
| Recovery | Offline instance lock, verified SQLite backup and restore staging, vault pairing, database migration identity marker | Protect backups containing master keys. PostgreSQL recovery, retention, DR and actual production restoration require rehearsal. |
| Availability | Bounded server threads, request timeouts, durable workflow outbox and readiness | No HA/multi-instance support, formal capacity targets, external monitoring, load or soak certification. |

Never include passwords, keys, API tokens, customer records or raw integration payloads in issues or logs. Rotate exposed credentials using the approved procedure. If a vulnerability is suspected, restrict network access, preserve logs and snapshots, revoke affected agent keys and review audit events; test fixes in a separate instance before release. Real security acceptance requires independent review, penetration testing and remediation. 
