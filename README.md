# NGEP Studio

**Next-Generation Enterprise Platform — Build. Integrate. Automate.**

An independent, self-hosted low-code application studio. Version 0.30.0 is a **private-lab prototype**, not production software or Neptune feature parity.

## Start

Requirements: Docker Engine and Compose v2. On your server:

```sh
git clone https://github.com/youssefdaoud23/ngep.git
cd ngep
cp .env.example .env
nano .env
docker compose up -d --build
docker compose ps
```

Set NGEP_ADMIN_PASSWORD to a unique password of at least 12 characters. Do not commit .env. Default binding is 0.0.0.0:8099 (all IPv4 interfaces). On another device on the same LAN, open http://SERVER-LAN-IP:8099 and sign in as admin (or the configured username). Find the server IP with `hostname -I` on Linux. If the port is occupied, change NGEP_PORT in .env.

### LAN-only access

The server rejects public source IPv4 addresses before login, and rejects common proxy/forwarding headers. By default it accepts direct connections from RFC1918 private ranges (10/8, 172.16/12, 192.168/16) and 127.0.0.1. This includes other private networks, not just your Wi-Fi. For stricter access set NGEP_ALLOWED_NETWORKS to your actual LAN CIDR, e.g. `192.168.1.0/24` (example only); loopback is always allowed for health checks. To find the real subnet on Linux, run `ip -4 route show scope link`. Apply changes with `docker compose up -d`. Invalid or public CIDRs fail startup. Existing .env files without the new setting get the private-range defaults automatically.

**Binding to 0.0.0.0 is not a firewall.** Do not forward this port on your router, enable UPnP mappings for it, publish it through Cloudflare Tunnel, or put it behind a public reverse proxy. A NAT or proxy that replaces the client source with a private IP can bypass source-IP restrictions, especially if it strips forwarding headers. Use your router/firewall and preferably bind NGEP_BIND to your server's specific LAN IP if possible. For a Linux Docker host exposed to other networks, restrict the published port to the actual LAN subnet at the Docker-aware firewall (e.g. DOCKER-USER with the iptables backend); ordinary UFW INPUT rules alone may not protect published Docker ports. Do not expose this prototype publicly. HTTP transmits credentials without encryption; use only a trusted LAN, or bind to 127.0.0.1 and use SSH forwarding instead:

```sh
ssh -L 8099:127.0.0.1:8099 user@your-server
```

## Reusable component blocks (0.30)

Select a component or container, then choose **Save as reusable block** in Properties. From **Reusable blocks** in the designer library, choose a saved immutable version and insert it on the current page. The copy has fresh component IDs; undo/redo and normal draft publication apply. The library is private to the signed-in developer/admin account and versions never update existing copies. Save a selected component as a new version explicitly. Portable input, display and layout components are supported. Blocks involving business rules, table mappings, API parameters, action buttons, SAP or live data widgets are rejected rather than losing dependencies. Use only non-confidential component content. Libraries and versions are included in database migration and backup. Desktop library and inspector widths are configurable and remembered locally. The React inspector now handles typed width, tone and size selections.

## Professional application designer (0.29)

The designer uses a compact command toolbar and three-pane development workspace, searchable component library with original icons, collapsible hierarchical structure, responsive design surface, and contextual property inspector. Common component properties use a React island synchronized with the existing canonical draft and history; advanced integration and component-specific settings keep their existing controls. Page/application settings are independently collapsible. Desktop, tablet and phone design modes constrain the available canvas width (not exact device emulation); the separate interactive Preview remains available. Light/dark themes and desktop pane scrolling are supported. No schema, publishing or runtime behavior changes.

## Durable native runs and sample library (0.28)

From Automation → Saved workflows, publish a validated workflow version, supply synthetic test input and choose Queue published run. The separate native worker evaluates the pinned version and records its result and ordered steps. Native run history exposes durable receipts. Identical actor-scoped request IDs return the existing run; conflicting reuse is rejected. Interrupted pure runs can recover at startup, with at most three claims. No external actions, automatic trigger, scheduler, or SAP/n8n dispatch is implemented by this engine.

From Applications → Sample library, create independent drafts for Purchase request, Inventory dashboard, Approval routing or Incident routing. Inventory includes six synthetic records in a new local table (190 units); submit ten additional units to see 200. Samples do not publish or run automatically. Inspect, edit, preview and explicitly publish a copy before using its runtime. Use synthetic data only.

Run inputs and outputs are stored locally. Trusted developers/admins share access to this private lab's execution history. Retention, per-run authorization and encryption of arbitrary business input are production gates, not provided guarantees. Do not enter credentials or confidential data in test inputs.

## Visual native workflow editor (0.27)

The workflow lab now includes a React graph canvas with automatic layout, connected start/assignment/decision/finish nodes, selected-node properties, explicit branch targets, insertion and removal controls, and trace highlights. Visual edits update the same canonical JSON definition used by save, publish and simulation. Unsupported graph shapes remain editable only in the JSON pane; no hidden conversion or field dropping. Published history is read-only. No arbitrary code, persisted layout coordinates, trigger or external execution yet.

## Saved native workflows (0.26)

Automation → Native workflow lab or Saved workflows. Create and save validated graphs, publish immutable versions, reopen drafts, and inspect or simulate a published version independently of later edits. Save and publication require the current draft revision. Drafts and versions persist in SQLite or PostgreSQL and are included in the existing database migration and backup paths. Publication is explicit and never dispatches a job. The native workflow lab still has no triggers, durable runs, connectors or external actions; existing n8n delivery is independent.

## Literal Neptune conversion (0.25)

Explicit opt-in converts only the restricted, literal single-App/Page hierarchy of the observed .planet9 envelope. The converter reconstructs ordered standard controls and reuses the existing reviewed UI5/native mapping. Unknown settings, scripts, bindings, custom controls, duplicate names, ambiguous ordering and unsupported properties block draft creation. Review fingerprints cover the exact candidate; no publication or parity certification is automatic. Complex real tutorial exports remain blocked until their dependencies are supported.

## Neptune export inventory (0.24.1)

Migration Studio accepts the observed Base64 JSON .planet9 single-app envelope. It reports object hierarchy, UI5 classes, attribute counts, scripts, bindings and model dependencies without returning source values or creating a draft. The first adapter was verified against two publicly distributed Neptune tutorial exports and independently authored fixtures. Other export encodings and application structures are not assumed compatible. No source execution, actual app conversion or runtime certification.

## Native workflow lab (0.24)

Automation now includes a native, deterministic workflow simulator independent of n8n. Define a bounded directed acyclic graph with start, assign, branch and finish nodes, provide synthetic scalar input and inspect its step trace and selected output. The lab is authenticated, developer/admin only, and has no persistent execution, network, arbitrary code, scheduling or real business effects. Existing n8n outbox behavior is unchanged.

## Exact migration review (0.23.1)

Draft creation requires the source checksum and the deterministic review fingerprint returned by analysis. The fingerprint covers the exact proposed schema, mappings, warnings and isolated preview; changing the application name or conversion result requires a new analysis. Additional blockers reject invalid aggregations, lossy checkbox labels and preview-size mismatches. The fingerprint is not a signature or a parity certificate.

## Literal multi-view migration (0.23)

Migration Studio supports explicit conversion of a generic ZIP containing only supported standalone UI5 XML views. Views are ordered by path, IDs are deterministically scoped per source file, and merged label associations are preserved. Review the combined candidate and OpenUI5 comparison; confirm creation of a new unpublished draft. Any unsupported file or unresolved view dependency blocks the entire conversion. Default ZIP inventory stays read-only. This is not a Neptune export adapter or a behavior-parity certificate.

## Live React canvas (0.22)

The visual designer now uses a React/TypeScript canvas for nested component selection, drag-and-drop and keyboard-accessible reorder controls. Component samples reuse the existing inert runtime renderer and update as properties change, without fetching live data or executing business actions. The selected component inspector comes first, followed by page and application settings. Existing property controls, canonical draft schema, validation, undo/redo, persistence and published runtime remain unchanged. The original designer remains the source-only fallback.

## Multi-file migration inventory (0.21)

Migration Studio now accepts a generic UI5 source ZIP for read-only inspection. It lists file paths, types, SHA-256 hashes, sizes, standalone XML-view control/blocker counts, manifest declaration counts and lexical JavaScript dependency hints. It does not extract files, fetch external resources, execute code, or create drafts from ZIPs. Limits: 180 KiB archive, 64 entries, 512 KiB expanded total, 128 KiB per member (XML view analysis still limited to 48,000 bytes). Only ordinary stored/deflated ZIP entries are accepted. Unknown formats and cross-file behavior remain review blockers. Real Neptune export adapters still require authorized edition/version-specific samples. See [MIGRATION.md](MIGRATION.md).

## OpenUI5 comparison preview (0.20)

Migration Studio can compare a supported literal UI5 XML view rendered by the official locally bundled OpenUI5 1.148.10 mobile runtime with the proposed native NGEP draft. The runtime download is pinned and SHA-256 checked during the Docker build. The source analyzer provides only a bounded literal control model, not raw XML, scripts or controllers. The sandboxed opaque-origin preview has no API or credential access, and renders one selected page without business actions. This is a compatibility preview, not a fully executable Neptune runtime. Source-only Python mode disables the preview when assets are absent. See [MIGRATION.md](MIGRATION.md).

## React designer transition (0.19)

The designer now includes a locally bundled React/TypeScript tool panel for the searchable component palette and cross-page hierarchical structure navigator. It receives only a read-only projection of the existing schema and delegates selection, insertion and drag operations to the original designer. Existing canvas, property inspector, validation, draft history, runtime and APIs remain unchanged. Docker builds pinned frontend dependencies in an isolated Node 22 stage (no Node process at runtime). Source-only Python development keeps the original palette; to build the React panel locally, run `npm ci --prefix frontend && npm run build --prefix frontend` with Node 22.12+. No remote CDN assets.

## Migration Studio preview (0.18.1)

Developers can analyze an authorized standalone UI5 XML view (up to 48,000 bytes). The analyzer inventories controls/IDs and reports unsupported controls, model bindings, event handlers, controllers and properties. A limited literal-control subset can be converted into a new native draft after explicit confirmation, with deterministic ID mapping. No source execution, external connections, automatic publication or proprietary runtime. Unsupported/full Neptune export formats remain blocked pending authorized representative samples. Native layout and behavior must be reviewed; no parity certification yet. See [MIGRATION.md](MIGRATION.md).

## Professional workspace (0.18)

The new shell includes role-aware collapsible navigation, responsive mobile navigation, a keyboard-accessible workspace command palette (Ctrl/Cmd+K), light/dark theme, application counts, catalog filtering and grid/list views. It retains the existing tested designer/runtime and backend. UI preferences are stored only on the local browser. See [FRONTEND-AND-MIGRATION.md](FRONTEND-AND-MIGRATION.md) for the staged React/TypeScript designer and legacy application compatibility plan.

## Visual designer (0.9)

The designer supports searchable components, reusable built-in form/dashboard templates, component/page duplication, 60-step local undo/redo, responsive page grids, controlled theme palettes, spacing and runtime widths. Preview desktop, tablet or phone sizes before publishing. Added radio groups, toggles, time and URL fields, callouts, badges, static metric cards and spacers. Static metrics are placeholders. Live metric and bar chart widgets calculate count, sum, average, min/max (metric) or top 12 category groups (chart) over all active records. Choose approved table and columns in Properties. Runtime reads use the exact published widget; no caller-defined SQL or access to unrelated tables. Existing schema versions remain readable; new appearance properties are optional. Copying components/pages creates fresh IDs and does not duplicate database mappings.

Draft saves use optimistic revision checks and save-and-publish is atomic. If two editors modify the same draft, the stale one receives HTTP 409 instead of silently overwriting. API clients updating/publishing existing apps must supply the revision from GET /api/apps/{id} as expected_revision. No arbitrary HTML/CSS or JavaScript is executed.

## Business rules (0.10)

Open Business rules in the visual designer. Define show/hide conditions, conditional required fields, rejection messages or a single condition controlling whether the configured submission workflow runs. Comparisons are typed and bounded, with no arbitrary script execution. Source fields must remain visible (no chained visibility), and one visibility/required rule per target. Hidden values are cleared on the server even if a client supplies them. A hidden field cannot bind to a required database column. A skipped workflow leaves the submission stored with delivery status skipped. Preview evaluates the same conditions locally; the server is authoritative. Action buttons can navigate, reset, submit through normal validation, or refresh visible data widgets. Approved GET operations may declare up to 12 dynamic query parameter names; bind each to an always-visible input field in API result Properties. Fixed query keys cannot be overridden; parameters are encoded and validated on the server. No arbitrary API mutation, branching workflow graph, or custom code yet.

## Application launchpad (0.11)

Runtime users start in a dedicated launchpad listing only their assigned published apps. Developers and administrators can open it from Studio. Search names/descriptions/categories, filter by category or favorites, and mark personal favorites. In the designer, set category, description and an icon under Launchpad; these settings appear only after publication. Published names and descriptions never expose draft changes. Runtime links use #app/<id>, work after signing in, and require the same server-side app authorization. Favorites persist per account and do not grant access. Existing apps appear under Uncategorized.

## MCP coding-agent integration (0.12)

NGEP exposes an optional local stdio MCP bridge using the official Python SDK (1.x). It does not run Claude Code or Codex inside the server. Create a credential in Administration → Agent credentials with a 1–30 day expiry, selected applications and read or propose permission. Issuance and agent API calls require direct HTTPS (direct loopback HTTP is allowed for development). Copy the one-time token into a private 0600 file on the agent machine. Never commit it. Install the bridge on the coding-agent machine:

```sh
python3 -m venv .mcp-venv
.mcp-venv/bin/pip install -r requirements-mcp.txt
```

Set NGEP_AGENT_URL to your trusted HTTPS origin, NGEP_AGENT_TOKEN_FILE to the absolute path of the token file, and optionally NGEP_AGENT_CA_FILE to your trusted CA bundle. Do not disable certificate validation. Launch command is the absolute path of .mcp-venv/bin/python, with one argument: the absolute path of ngep_mcp.py. Configure those environment variables in your MCP host; do not put the actual token in command arguments or a committed config. For Claude Code, use a local stdio MCP server configuration; for Codex, use a [mcp_servers.ngep] entry in its local config.toml. See MCP.md for examples. No public exposure or forwarding is required.

Tools: list_apps, read_draft, propose_draft. Propose mode still cannot write directly: a developer/admin must open Agent proposals, inspect the proposed/current JSON, and explicitly accept into a draft or reject. Acceptance checks the original draft revision and active credential; nothing is published automatically. Agents cannot execute workflows, use integrations, access records or credentials, or change existing integration bindings. Revocation takes effect for subsequent calls and blocks pending proposal acceptance. Only credential hashes are stored. Draft content can contain sensitive information; grant carefully. Real Claude Code/Codex client acceptance remains pending; CI exercises the standard stdio protocol through the official SDK.

## Optional PostgreSQL backend (0.13)

SQLite remains the default. PostgreSQL 16 is opt-in via a separate Compose override and an explicit offline copy/verification command. Existing IDs, versions, records, jobs, users, audit, favorites, agent proposals and encrypted vault data are preserved. No automatic database migration or fallback. See [DATABASE.md](DATABASE.md) for backups, migration and rollback instructions. A persistent backend marker prevents accidental fallback; verified rollback requires identical data and retires the destination. Do not switch back after new PostgreSQL writes without a recovery plan.

## Relational data and safe schema evolution (0.13.2)

Database tables support optional columns appended after creation, with schema-revision checks. Existing column keys, types, required flags and historical records are not rewritten. Optional relationship columns can reference active records in an existing table, using a text/email label for the developer's record picker. The server verifies the target table and record and maintains normalized references; archiving a target with active references is blocked until links are cleared. Self-references and required relations are not supported. Relation columns are not form-binding targets yet; runtime grids show opaque IDs rather than fetching another table implicitly. Developer queries support up to five typed AND filters, sorting and 50-row pagination, with bounded execution and no user-authored SQL. Runtime users still only access published widget data. Published grid column lists are pinned by the server at publication; adding optional columns never expands an existing published grid. Republish deliberately to expose new columns. Older unpinned snapshots can display only original columns; if column introduction metadata is unknown, republish to restore visibility after review.

## First application

1. Sign in and create an application. Add pages and layout containers (sections or two-column grids).
2. Click or drag components from the palette; drag component headers to reorder or drop them into another container or page. Use the Move to property for keyboard-accessible relocation. Select components to edit labels, required flags, hints, placeholders and dropdown options. Refresh canvas to see property edits.
3. Save the draft and preview all pages. Publish a snapshot when satisfied.
4. Open the published runtime, navigate the pages and submit a single combined record. Required fields on all pages are validated before submission.
5. Edit the draft again: published version stays unchanged until you publish it again.

Existing 0.1 drafts automatically open as a single page in the editor; the conversion is written only when you save. Old published versions and submissions are retained and readable. No database migration is required. Limits: 20 pages, 100 total components, four component nesting levels. This is a dependency-free designer, not yet a React/Puck implementation. The runtime is a multi-page form, not an arbitrary code/app runtime.

## Database designer and bindings

1. From Applications, open Database and create a table. Define unique lowercase column keys and types (text, number, boolean, date, email). Required boolean columns accept both Yes and No.
2. Open a table to add, edit, or archive records. Edits use revision checks to prevent silent overwrites. Archived records stay in SQLite; recovery UI is not yet provided.
3. In an application designer, choose Save submissions to table in Properties. Select each input component and map it to a compatible column. Map all required columns before publishing.
4. Add a Data table component, select a table in its Properties, and preview or run the app to display the latest records.
5. Publish and submit: the typed record and existing submission history are committed together. An invalid record rolls back both. The submission history retains a link to its structured record. n8n delivery is queued durably in the same transaction when configured.

Tables are shared across the trusted developer/administrator workspace; runtime users access only widgets in assigned published apps. Table definitions are immutable for now (create a new table instead of altering a schema); records have stable IDs. Limit: 100 tables, 30 columns per table, 64 KiB per record, 50 records per list page. The runtime grid is read-only and shows the newest 50; edits and archive are in Database. This is a logical table catalog backed by SQLite JSON records, not an arbitrary SQL designer or external database connector. Existing applications and submissions are preserved through additive startup migrations. Keep a backup before upgrading.

## API Designer

Add approved origins to .env (comma-separated, no path), for example:

```ini
NGEP_API_ALLOWED_ORIGINS=https://api.example.com,http://192.168.1.20:5678
NGEP_API_TOKENS_JSON='{"erp":"REPLACE_WITH_YOUR_TOKEN"}'
```

These are examples, not live services. Leave both empty if you do not need external APIs. Never commit credentials. Apply with docker compose up -d. The origin must be reachable from the container; localhost refers to the container, not the host. Bearer tokens require HTTPS. Open API Designer, create an operation with an approved origin, HTTP method and relative path/query. Test GET or explicitly confirm each non-GET request with optional JSON body. Operations are immutable; create another to change a definition. In App Designer add an API result component, select a GET operation and optionally specify a dot-separated JSON data path (e.g. value or d.results). Preview/run and click Load API data. Arrays of objects display as a table; other JSON displays as text. No automatic write operations from runtime yet.

Outbound connections are disabled by default, operator-allowlisted, direct IPv4, no redirects, no arbitrary request headers, 64 KiB request and 256 KiB response caps, TLS certificate verification and DNS address pinning. Only approve trusted destinations; approving an origin allows authenticated admins to call paths on it, and its responses may contain sensitive data. HTTP without tokens is available for trusted LAN testing. Credentials use environment aliases, not database or browser storage; there is no secret vault yet. JSON-only, fixed paths/query, no OAuth, dynamic input parameters, pagination or persistent API response cache. Request timeouts are best-effort; not a hardened egress gateway. Existing n8n and LAN binding are unchanged.

## NGEP Automation (n8n)

Existing n8n is not changed or bundled. Configure the existing N8N_WEBHOOK_URL and optional N8N_WEBHOOK_TOKEN for the default target, or add named targets via NGEP_N8N_TARGETS_JSON in .env:

```ini
NGEP_N8N_TARGETS_JSON='{"orders":{"url":"https://n8n.example.com/webhook/orders","token":"","idempotent":false}}'
```

Use active production webhooks reachable from the container. Tokens require HTTPS; existing HTTP endpoints without tokens remain supported. Restart Compose. In App Designer enable Send submissions to n8n, select a target and publish. Submissions and their delivery jobs commit atomically; the single-instance worker sends asynchronously with the same legacy JSON payload (app_id, version, submission_id, values) and stable Idempotency-Key header. No credentials or webhook URLs reach the browser. Automation displays targets, job status and attempt history. Manual retry requires confirmation and is available for failed/uncertain/blocked deliveries, up to ten attempts. HTTP 2xx means webhook accepted, not workflow completion. A timeout, HTTP 5xx/408/429 or interrupted send can mean the workflow already executed; never assume failure means no side effects. Automatic retries are OFF unless the operator declares the target idempotent, in which case at most three attempts are made for uncertain responses. Implement deduplication in n8n before enabling that option, using the stable submission ID or idempotency key. A crash during delivery is always marked uncertain on restart. A changed target URL blocks queued jobs until restored. Old synchronous pending deliveries are marked uncertain, not replayed. No n8n API management, editor embedding, inbound webhook trigger or execution-completion reconciliation yet.

## NGEP AI

Enable a configured Ollama server using these optional .env keys (example LAN address and model, replace with your own):

```ini
NGEP_AI_OLLAMA_ORIGIN=http://192.168.88.50:11434
NGEP_AI_OLLAMA_MODEL=qwen3.5:4b
```

The model must already be installed and support Ollama's JSON mode. Do not expose Ollama publicly. localhost inside the NGEP container is not the host. An optional NGEP_AI_OLLAMA_TOKEN requires HTTPS. For a cloud endpoint compatible with /v1/chat/completions and JSON object mode, set NGEP_AI_CLOUD_ORIGIN (HTTPS, origin only), NGEP_AI_CLOUD_MODEL and NGEP_AI_CLOUD_TOKEN. Provider-specific model/parameter compatibility varies; cloud calls may cost money. Do not store tokens in Git. Both providers are disabled by default; configure one or both and run docker compose up -d.

Open NGEP AI, select a provider, describe a business form, generate a proposal and review its preview. Optionally create a new typed table and automatic field mappings; choose a unique table name. Create reviewed draft saves a new unpublished application and optional table atomically. Publish manually in App Designer. Existing apps are never modified by the AI. The model sees only your prompt and static schema instructions, not your database or credentials. Do not include sensitive records in prompts; cloud prompts require explicit confirmation. A configured Ollama endpoint must be trusted (it might itself forward requests). Model output is strictly validated against an allowlisted component subset; no tool calls, scripts, existing integration references or automatic publication. 10–4000 character prompt, one concurrent generation per process, bounded response size and best-effort extended timeout for local models. Automatic table creation requires 1–30 inputs. The model cannot implement real approval logic, SAP integration or arbitrary business rules yet. CI uses mock providers, not live model inference.

### Multiple AI providers

Set a single JSON object in .env to configure several models at once (replace the example model IDs and API keys with ones available in your accounts):

```ini
NGEP_AI_PROVIDERS_JSON='{"claude":{"kind":"anthropic","model":"YOUR_CLAUDE_MODEL","token":"YOUR_ANTHROPIC_API_KEY"},"openai":{"kind":"openai-responses","model":"YOUR_OPENAI_MODEL","token":"YOUR_OPENAI_API_KEY"},"gemini":{"kind":"gemini","model":"YOUR_GEMINI_MODEL","token":"YOUR_GEMINI_API_KEY"},"local":{"kind":"ollama","origin":"http://192.168.88.50:11434","model":"qwen3.5:4b"}}'
```

Provider kinds: anthropic (native Messages), openai (Chat Completions), openai-responses (Responses), gemini (OpenAI-compatible Google API), ollama, compatible (custom origin and optional path ending /chat/completions). Compatible servers may set token_parameter to max_tokens or max_completion_tokens and json_mode false if unsupported. All providers support token_limit (512–16384); local context is currently capped at 8192. The legacy Ollama/cloud settings still work. Model availability and JSON support depend on the provider. Select any configured model in NGEP AI without another restart. Keys are not exposed to browsers. Cloud prompts require explicit confirmation for every generation.

Claude Code and Codex CLI are separate coding agents. They can work on this Git repository using their own official authentication. NGEP does not import subscription session tokens, run agents with shell access or embed these CLIs. Direct API keys are the supported application integration; API charges are separate from any chat subscription.

## Operations and backup verification (0.17)

Administration → Diagnostics reports readiness, backend type, process counters, overload/audit failures and automation delivery states without request payloads or secrets. `/health` is liveness; `/ready` checks database initialization and is used by Compose. The offline SQLite backup utility verifies checksums, SQLite integrity, foreign keys and authenticated vault ciphertext and stages restoration only into a new directory. Backups contain sensitive records and the master key; keep them protected and off-host. PostgreSQL backup/restore remains a separate operator procedure. See [OPERATIONS.md](OPERATIONS.md) and [SECURITY.md](SECURITY.md) for backup, recovery and outstanding production gates.

## Application packaging and version rollback (0.16)

From a saved application open Versions and packages. Export deterministic JSON from a published snapshot or saved draft, with referenced empty table definitions and dependency references. Packages do not include records, credentials, endpoints, API operation definitions, audit logs or workflow executions. Workflow delivery is disabled and REST/SAP bindings are cleared with requirements listed for manual configuration. Review hardcoded schema text before sharing. Import app package creates a new draft and separate empty tables with remapped relationships, never overwrites existing apps or data. Checksums detect accidental corruption, not malicious authorship. Inspect historical published schemas and restore one as a new monotonically increasing version; this replaces the saved draft, revalidates current dependency configuration, preserves historical grid column permissions and does not roll back data. See PACKAGES.md.

## Mobile and offline submissions (0.15)

Install the NGEP web app using a supported browser over HTTPS (localhost is supported for development). The service worker caches only public static shell assets, never authenticated API responses. In an already-open published form, enable Save encrypted offline instead of submitting and enter a separate passphrase of at least 12 characters. Submit stores an AES-GCM encrypted payload in device IndexedDB; it does not send it. Sign in again when connected, open Offline outbox, unlock the entry and confirm synchronization. A durable request receipt prevents duplicate server submissions, even after a lost response; permissions, server/account binding and published version checks are enforced. Conflicting versions are retained for review, not silently migrated. Offline mode does not cache application schemas, live records, credentials or SAP data; a new offline page cannot load forms. No background sending. Limit 100 pending submissions per account and 128 KiB each. Browser storage may be erased; keep a separate copy for critical business records. A forgotten passphrase cannot be recovered. See OFFLINE.md.

## SAP transaction lab (0.14)

No SAP system needed: set `NGEP_SAP_DEMO=true` in `.env`, then rebuild/restart. Sign in as administrator and open SAP Connector → NGEP SAP simulator → Materials. Create or update synthetic materials. Update requires loading the existing record and its ETag. The simulator is an internal loopback-only OData V4 service, with CSRF token/cookie pairing and conditional PATCH. Synthetic records reset on restart; durable transaction receipts remain. Request IDs deduplicate identical requests; uncertain outcomes are never automatically retried. Real configured SAP services remain GET-only, irrespective of their credentials. No DELETE, real write enablement, runtime write binding or live SAP certification yet. See SAP-LAB.md.

## SAP Connector (read-only OData)

Configure named OData service roots in .env (example, replace with your authorized SAP test service):

```ini
NGEP_SAP_SERVICES_JSON='{"erp":{"origin":"https://sap.example.com","service_path":"/sap/opu/odata/sap/Z_MATERIAL_SRV","label":"SAP materials","version":"auto","sap_client":"100","username":"READ_ONLY_USER","password":"YOUR_PASSWORD","entities":["Materials"]}}'
```

Use HTTPS with valid certificates for credentials. Alternatively specify token for bearer authentication (not both). The optional entities list restricts which entity sets can be inspected/read; omit only if the whole service is approved. No credentials are returned to the browser. The SAP service must already be activated and reachable from NGEP. Open SAP Connector, discover metadata, select an entity, inspect property types and keys, preview records or create a draft browser app. Add SAP records components to existing apps using the designer. Publish after review. NGEP requests only metadata and bounded GET reads, projects scalar properties and never follows upstream next links. OData V2/V4 supported for ordinary entity sets; max 50 rows, 50 scalar fields per read, 2 MiB metadata/512 KiB JSON response. No arbitrary OData queries, writes, actions, CSRF token handling, RFC, ABAP, SAP GUI, SSO or principal propagation. A read-only SAP service account and approved entity allowlist are recommended. Fixture tests use simulated SAP services; real SAP acceptance requires an authorized system.

### Migration from the original installation

All active environment keys, session cookie, drag/drop identifiers, image and volume identifiers now use NGEP. Existing installations must migrate rather than simply pull this version: the old volume key and environment prefix have changed. The canonical repository is https://github.com/youssefdaoud23/ngep.

For a pre-vault original DXP Studio installation (not a general NGEP upgrade or a customized installation with encrypted credentials), including when the checkout or its .env was deleted, clone the new repository in a new directory and run `python3 scripts/migrate_legacy.py`. The script identifies the legacy container using Compose labels, recovers the server settings from container metadata without printing secrets, copies the original database volume to the new Compose volume, and leaves the old container stopped and the original volume intact. It refuses to overwrite an existing .env or target volume. Run `docker compose up -d --build` after migration. Verify the health endpoint and existing applications before removing the old container/volume. If the old container is already absent, recover the original .env from backup or create a new one; do not delete the old volume. For fresh installations without data, use the normal Start instructions. Old users will need to sign in again.

### AI Provider Manager (0.8.1)

Administrators can open Administration → AI Providers to add, edit, enable, disable, remove and test named providers. Choose the provider type, model, endpoint if needed, and API key action. Existing credentials are never displayed or returned. Saved settings take effect immediately; no Compose restart is needed. Tests send a fixed synthetic generation prompt after confirmation and may incur API charges. Environment-configured providers remain read-only; migrate manually to a new alias before removing their environment settings. Changing an endpoint with a retained API key is prohibited.

Managed provider records are encrypted with AES-256-GCM using the pinned cryptography dependency. The automatically created 0600 master key is kept in the separate named volume ngep-vault at /vault/master.key. The database binds ciphertext to alias/revision/enabled state. Missing or wrong key fails startup instead of silently losing credentials. Back up BOTH the data and vault volumes separately and protect both; restoring only the database cannot recover managed keys. Do not delete the vault volume. Credential replacement is supported; offline master-key rotation is supported; external KMS remains future work. Host/root or a running process with access to both volumes can decrypt the data. Existing HTTP LAN deployment does not encrypt keys in transit; use trusted access or SSH tunneling until TLS support.

### Integration credentials (0.8.2)

Administration → Integration credentials also supports encrypted bearer tokens for approved HTTPS REST origins, SAP basic/bearer authentication and n8n bearer authentication. Managed REST aliases appear in API Designer and are enforced against the exact approved origin. Existing environment REST tokens remain supported (legacy tokens are not origin-bound). For SAP and n8n, configure a named service/target in the existing JSON environment catalog with `"credential_alias":"your-alias"` instead of direct credentials; then add the matching secret in the UI. The binding includes the configured endpoint (and SAP client); changing that endpoint invalidates the binding. Create a different alias instead of reusing it. Missing/disabled SAP credentials block reads; missing/disabled n8n credentials block delivery jobs, which can be retried after restoring the original credential. Rotation of a secret does not require a restart. Environment-supplied secrets remain unchanged; no automatic secret migration. No deletion of integration credential aliases (disable or rotate them to preserve bindings). Host backups require both persistent volumes.

### Direct TLS and offline key rotation (0.8.3)

Optional direct HTTPS: place a trusted certificate chain (cert.pem) and private key (key.pem) in a protected host directory readable by container UID 10001. Set NGEP_TLS_DIR in .env and start with `docker compose -f compose.yaml -f compose.tls.yaml up -d --build`. Use the same files for subsequent Compose commands (or set COMPOSE_FILE in .env). HTTPS uses the same port, automatically enables secure cookies, and requires TLS 1.2+. Browser clients must trust the certificate and its hostname/IP. The local container health check only skips verification for its loopback health probe. The private-LAN source filter remains enabled. Do not expose the service publicly. No automatic certificate issuance.

Master-key rotation is an explicit offline operation; back up the matching database and key first:

```sh
docker compose stop studio
docker compose run --rm --no-deps --entrypoint python studio /app/vault.py rotate --confirm
docker compose up -d
```

Use the TLS Compose override consistently if enabled. The instance lock prevents concurrent server/rotation access. Rotation re-encrypts both provider and integration records in a SQLite transaction, then atomically promotes a staged key; restart can recover the correct staged key using the committed database fingerprint. If rotation fails, preserve both key files and the database. Old database backups require the corresponding old key. Back up both volumes again after rotation. The command does not change external provider keys.

### Optional enterprise SSO (0.8.4)

Direct HTTPS is required. Configure a confidential OIDC client with authorization-code flow, PKCE S256 and RS256 ID tokens. Register the exact NGEP callback URL ending in /api/oidc/callback. Supply the issuer and explicit provider endpoints in NGEP_OIDC_JSON (example values; never commit secrets):

```ini
NGEP_OIDC_JSON='{"issuer":"https://id.example.com/realm","authorization_url":"https://id.example.com/auth","token_url":"https://id.example.com/token","jwks_url":"https://id.example.com/jwks","client_id":"ngep","client_secret":"REPLACE","redirect_uri":"https://ngep.example.com:8099/api/oidc/callback","label":"Company SSO"}'
```

Optional token_auth_method is client_secret_post (default) or client_secret_basic. Endpoints are operator-configured, HTTPS, no redirects. Only single-audience RS256 tokens are supported in this initial implementation. After restarting, an administrator must link the exact IdP subject (sub, not email) to an existing managed NGEP account. No automatic user provisioning or IdP role mapping; disabled accounts remain disabled. The bootstrap administrator cannot use SSO. Local password sign-in remains available for recovery. SSO tokens are not persisted; the local session still has an eight-hour maximum and IdP logout/revocation does not automatically revoke NGEP sessions. Remove the link or disable the account to revoke local access. Real IdP acceptance is pending; fixtures cover token validation, state/nonce/PKCE and account binding.

## Identity and administration (0.8)

The original environment-configured administrator remains the protected recovery account. Open Administration to add managed users with local passwords (12–256 characters), manage role and enabled state, assign published apps, or reset passwords. Managed passwords are salted PBKDF2-SHA256 hashes (600,000 iterations). Changes revoke existing sessions on the next request; managed users may change their own password. The recovery account cannot be altered through the UI. No self-demotion or deletion.

Roles:
- Administrator: all workspace capabilities, user management and audit.
- Developer: trusted workspace-wide design, publishing, records, API, SAP, AI and automation access; no user administration/audit.
- Runtime user: assigned published apps only, submission and scoped data-widget requests. No access to raw database, integrations, draft endpoints or submission history.

Assignments include future published versions and all rows/fields actually exposed by app widgets; review app contents and automation effects before granting access. No record/field-level permissions, per-developer project isolation or tenants yet. Sessions remain in memory, eight hours maximum. In-flight requests may finish after account revocation. Audit records request outcome, authenticated actor, role, time and peer; never bodies or headers. It is local, append-only through the application but not tamper-proof, and audit writes are best-effort after requests, not transactional proof of every action. Back up and monitor growth. Keep the platform on a trusted LAN; real IdP acceptance, production-grade rate-limit hardening and independent security review are still needed.

## Update and backup

```sh
git pull --ff-only
docker compose up -d --build
docker compose ps
```

SQLite persists in the named volume ngep-data (normally ngep_ngep-data). Managed credentials also require the separate ngep-vault volume. Never use docker compose down -v unless you intend to erase all data. Before upgrades, follow the verified paired backup and restore procedure in [OPERATIONS.md](OPERATIONS.md); a database-only copy cannot recover managed credentials. PostgreSQL requires its own coordinated backup with the vault and backend identity marker. Keep .env and certificates protected separately. Do not overwrite live volumes with an untested restore.

## Tests

```sh
python3 -m pip install -r requirements.txt -r requirements-mcp.txt
python3 -m unittest discover -s tests -v
```

See ARCHITECTURE.md, ROADMAP.md, CHANGELOG.md and AGENTS.md. SAP connector supports configured read-only OData services; real-system acceptance is pending. No n8n installation is required to use the designer.
