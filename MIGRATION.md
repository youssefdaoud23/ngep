# Migration Studio preview

This is an independently implemented analyzer, not a Neptune proprietary export parser or an OpenUI5 runtime. It operates on a standalone, authorized UI5 XML view with sap.ui.core.mvc.View as its root and sap.m controls. The source is sent only to the NGEP server for in-memory analysis, not stored as an original file, sent to a provider or executed. The audit log records only the route and status. A generated draft stores the converted schema, including literal text, so do not upload confidential source into an unapproved system.

Supported initial subset: sap.m.Input (Text, Number, Email, Url), TextArea, CheckBox, DatePicker, Text, Title, Label, VBox, Page, App and their narrowly supported content/items/pages structure. Only explicitly supported literal properties are accepted; initial populated values, custom controllers, events, data bindings, unsupported control properties, custom controls and unresolved associations block conversion. Label associations can merge into native field labels, with an explicit mapping report. VBox sections, pagination, field labels and form submission semantics are approximations. IDs are preserved if valid and unique, otherwise remapped deterministically. Source size, XML structure and schema bounds are enforced. DTDs, external entities and processing instructions are rejected.

Use Migration Studio to select a source, name the candidate, Analyze source, inspect mapping and blockers, and explicitly Create reviewed native draft if available. No existing app is modified; no tables or integrations are created or connected. Download compatibility report excludes the candidate schema. The source SHA-256 verifies the analyzed bytes on reanalysis, not authenticity. No automatically certified parity.

Neptune's official documentation describes edition-specific export differences, including SAPUI5/OpenUI5, AJAX and REST definitions. Its own migration wizard uses source-system access and flags elements for engineering review. Relevant documentation:
- https://docs.neptune-software.com/neptune-sap-edition/25.0/cockpit-overview/app-designer-p8-p9-copy.html
- https://docs.neptune-software.com/naia-build/app-migration/overview.html
- https://docs.neptune-software.com/neptune-dxp-open-edition/24.15/cockpit-overview/export-apps.html
- https://ui5.sap.com/1.38.65/docs/guide/91f292806f4d1014b6dd926db0e91070.html

For real Neptune packages, first obtain an authorized sanitized export and its edition/version. Inspect the structure without executing anything; implement a format adapter against fixtures, then add original-versus-migrated behavior checks. Do not publish proprietary or customer material to the public repository. No SAP sandbox required for this initial analyzer. Real backend compatibility and exact parity are not established.

## OpenUI5 comparison (0.20)

Choose Compare OpenUI5 and NGEP previews after blocker-free analysis. A pinned official Apache-2.0 OpenUI5 mobile runtime (1.148.10) renders the allowlisted literal source controls in an opaque sandboxed frame; the native pane renders the converted schema. Select pages to compare. No original XML, arbitrary JavaScript, binding expressions, custom controllers or service credentials enter the frame. Preview model uses deterministic preview IDs and restores supported label associations. The preview is read/write only in local UI state, never submits or calls an integration. No real Neptune runtime or visual/behavioral certification is claimed. The Docker build retrieves the pinned release from https://github.com/UI5/openui5/releases/tag/1.148.10 and verifies the official SHA-256 digest before extraction; assets are hosted locally, not on a CDN. Source-only installations without the built assets disable the feature.
