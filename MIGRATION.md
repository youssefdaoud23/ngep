# Migration Studio preview

This is an independently implemented analyzer, not a Neptune proprietary export parser or an OpenUI5 runtime. It operates on a standalone, authorized UI5 XML view with sap.ui.core.mvc.View as its root and sap.m controls. The source is sent only to the NGEP server for in-memory analysis, not stored as an original file, sent to a provider or executed. The audit log records only the route and status. A generated draft stores the converted schema, including literal text, so do not upload confidential source into an unapproved system.

Supported initial subset: sap.m.Input (Text, Number, Email, Url), TextArea, CheckBox, DatePicker, Text, Title, Label, VBox, Page, App and their narrowly supported content/items/pages structure. Only explicitly supported literal properties are accepted; initial populated values, custom controllers, events, data bindings, unsupported control properties, custom controls and unresolved associations block conversion. Label associations can merge into native field labels, with an explicit mapping report. VBox sections, pagination, field labels and form submission semantics are approximations. IDs are preserved if valid and unique, otherwise remapped deterministically. Source size, XML structure and schema bounds are enforced. DTDs, external entities and processing instructions are rejected.

Use Migration Studio to select a source, name the candidate, Analyze source, inspect mapping and blockers, and explicitly Create reviewed native draft if available. No existing app is modified; no tables or integrations are created or connected. Download compatibility report excludes the candidate schema. The source SHA-256 verifies the analyzed bytes on reanalysis, not authenticity. Since 0.23.1, creation also requires the review SHA-256 covering the exact candidate, mappings, issues and preview model. Changing the candidate name or conversion logic requires analysis again. This is a fingerprint, not a signature. No automatically certified parity.

Neptune's official documentation describes edition-specific export differences, including SAPUI5/OpenUI5, AJAX and REST definitions. Its own migration wizard uses source-system access and flags elements for engineering review. Relevant documentation:
- https://docs.neptune-software.com/neptune-sap-edition/25.0/cockpit-overview/app-designer-p8-p9-copy.html
- https://docs.neptune-software.com/naia-build/app-migration/overview.html
- https://docs.neptune-software.com/neptune-dxp-open-edition/24.15/cockpit-overview/export-apps.html
- https://ui5.sap.com/1.38.65/docs/guide/91f292806f4d1014b6dd926db0e91070.html

For real Neptune packages, first obtain an authorized sanitized export and its edition/version. Inspect the structure without executing anything; implement a format adapter against fixtures, then add original-versus-migrated behavior checks. Do not publish proprietary or customer material to the public repository. No SAP sandbox required for this initial analyzer. Real backend compatibility and exact parity are not established.

## OpenUI5 comparison (0.20)

Choose Compare OpenUI5 and NGEP previews after blocker-free analysis. A pinned official Apache-2.0 OpenUI5 mobile runtime (1.148.10) renders the allowlisted literal source controls in an opaque sandboxed frame; the native pane renders the converted schema. Select pages to compare. No original XML, arbitrary JavaScript, binding expressions, custom controllers or service credentials enter the frame. Preview model uses deterministic preview IDs and restores supported label associations. The preview is read/write only in local UI state, never submits or calls an integration. No real Neptune runtime or visual/behavioral certification is claimed. The Docker build retrieves the pinned release from https://github.com/UI5/openui5/releases/tag/1.148.10 and verifies the official SHA-256 digest before extraction; assets are hosted locally, not on a CDN. Source-only installations without the built assets disable the feature.


## Generic source bundle inventory (0.21)

Select **UI5 source ZIP** in Migration Studio and click Analyze source. A generic archive can contain views, fragments, controllers, scripts, manifest JSON, translations and stylesheets. This is an inventory of file types and independently analyzable XML views, not an identified Neptune package schema. Manifest counts cover models, data sources, libraries and routes; JavaScript counts are lexical hints only (comments, string literals and aliases can cause false positives/negatives). Other formats are inventoried but not interpreted. The report includes paths, SHA-256 hashes and findings, not file bodies, model values or service URLs. Paths and XML diagnostics can themselves be sensitive; review reports before sharing.

Archives are inspected in memory, never extracted. Invalid/unsafe paths, duplicate case-colliding names, links/special files, encrypted or unsupported members, damaged data and oversized archives are rejected. Limits: 180 KiB compressed archive, 64 entries including directories, 512 KiB expanded total, 128 KiB per member, 48,000 bytes per XML view and 200 issue rows. No nested archive expansion, external fetch, execution, persistence, or candidate creation. The default inventory mode rejects creation even with confirmation; the separate literal-only conversion mode in 0.23 is described below. Standalone XML review and native draft creation continue to work unchanged.

The next compatibility gate is an authorized sanitized Neptune export with known edition/version and independently verified structure. ZIP inventory alone cannot establish format support or behavior parity.


## Literal multi-view ZIP conversion (0.23)

Use the explicit **Convert literal XML-only ZIP to a new draft** option and enter a new application name. Every non-directory member must be a supported standalone .view.xml file. Views are sorted by path; their internal page order is preserved. All page/control IDs and preview associations are deterministically scoped by file path. The report identifies each source file and mapped target ID. No manifest, controller, fragment, stylesheet, translation, binding or unknown dependency is silently dropped. The combined candidate must satisfy the existing 20-page, 100-native-component and 160-preview-control limits. The server reanalyzes the exact archive on confirmed creation, checks its SHA-256, and creates one unpublished draft. The original archive is not stored or executed. No automatic publication, SAP connection or actual Neptune compatibility claim.


## Reference platform and parity evidence (2026-11-28)

The operator's MacBook Pro contains the existing Neptune Open Edition reference image neptunesoftware/planet9:v23.10.10. Read-only inspection found no neptune_app container and no HTTP listener on its configured default port. The image and configuration were not changed. The official version-23 App Designer shell documentation identifies .planet9 as the export extension: https://docs.neptune-software.com/neptune-dxp-open-edition/23/cockpit-overview/app-designer-shell-bar.html . The extension alone does not identify the internal encoding or schema.

The first compatibility regression fixture exercises the two existing renderers for an empty, required, labeled text input, placeholder, literal paragraph, independent local edits, and disabled native preview submission. This tests the reconstructed allowlisted OpenUI5 model, not Neptune's actual runtime or arbitrary XML execution. The exact review fingerprint and server-side blocker tests prevent changing a reviewed candidate, ignoring invalid aggregations, losing separate checkbox text, or exceeding preview limits. Date formatting, validation semantics, navigation, controller execution, SAP/API effects, multi-device screenshots and actual .planet9 decoding remain unverified. Real equivalence requires a licensed running reference and operator-authorized sanitized exports with observed expected behavior. No source or customer data from the reference installation is copied into NGEP.


## Observed Neptune export envelope (0.24.1)

Two vendor-distributed tutorial exports from https://github.com/neptune-software-marketplace/neptunesoftware-dxp-abb-odata-workorders-offline were inspected as temporary read-only references. Both contain Base64-encoded UTF-8 JSON with a single app object and an objects array. The inventory returned 104 and 105 objects, 135 and 137 attributes, 14 model entries each and zero duplicate IDs, missing parents or cycles. These findings are evidence for the observed envelope, not every Neptune version. Only independent synthetic fixtures are committed.

The 180 KiB upload and 500-object limits, strict JSON ingress, structural counts and explicit hierarchy/dependency diagnostics apply to the observed envelope. The report includes UI5 namespace class identifiers, not original names, object IDs, scripts or model/attribute values. Integer parent markers 0 and 99999 were observed. All exports remain read-only and cannot be converted or executed. Other formats, literal control conversion, navigation, scripts, bindings and runtime parity remain separate milestones.
