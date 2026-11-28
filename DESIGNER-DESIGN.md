# NGEP professional design workspace

## Direction
Use mature low-code IDE conventions: a component library, hierarchical outline, central visual canvas and contextual inspector. Public reference: https://docs.neptune-software.com/neptune-dxp-open-edition/24.14/cockpit-overview/app-designer-user-interface-at-a-glance.html . This is an independent implementation; do not copy vendor branding, code, assets or exact visual treatment.

## 0.29 scope (accepted; PR 12 / CI 46186031456)
- Compact application identity, save/publication state, commands and draft status footer.
- Independently scrollable three-pane desktop workspace; accessible controls; narrow layouts flow instead of clipping.
- Searchable original component icon palette and expandable outline; existing nested drag/drop, keyboard move, templates and undo/redo.
- React typed common property controls (label, required, help, placeholder, content and metric value); advanced existing controls for mappings, API/SAP, actions and analytics. Keep canonical draft/history and validated publishing unchanged.
- Separate collapsible page/application settings; desktop/tablet/phone constrained design widths; dedicated live preview screen.
- Shared light/dark tokens. Browser smoke includes actual React edits, device switching, outline filtering/collapse, draft lifecycle and optional synthetic light/dark screenshot capture from the inventory demo. Automated screenshot upload was not authorized by the GitHub credential; the existing CI workflow remains unchanged. Screenshots were not captured in the accepted run.

## Next UI iterations
- Persist panel sizing and design preferences; keyboard/focus refinement; avoid remounting the workspace on structural operations where possible.
- Complete typed React inspectors for advanced binding, analytics, actions and application settings.
- Reusable user-owned component blocks with explicit cloning/remapping and versioned definitions, not arbitrary code; validate dependencies and prevent silent loss.
- More capable visual runtime components, data grids, accessibility and usability testing. Keep real Neptune migration behavior and external integrations separately certified.


## 0.30 reusable blocks and adjustable panels (accepted; PR 13 / CI 46187627157)

Private account-owned reusable component snapshots, versioned independently of app publication. Extract only the supported local input/display/layout subtree after canonical validation. Reject all contextual dependencies, including incoming/outgoing rules and mappings, API parameter sources and action/integration nodes. Insertion is an independent fresh-ID copy at current page root; normal draft limits, undo/redo, save and publish still apply. No live linking or cross-account sharing. Desktop width presets are persisted locally, and additional typed width/tone/size controls are React-driven. Advanced binding/analytics/actions remain separate work.

### Actual designer screenshots

Captured with headless Chromium from a fresh loopback-only NGEP fixture using the built-in synthetic Purchase request sample, final v0.30 code. No production/customer data. The browser, fixture database and caches were disposable.

- [Light mode](docs/screenshots/designer-v030-light.jpg)
- [Dark mode](docs/screenshots/designer-v030-dark.jpg)
- [Phone-width design mode](docs/screenshots/designer-v030-phone.jpg)

The designer's reusable block shortcut is visible above the component palette; text color inherits the theme rather than the app accent. These are actual screenshots, not mockups. Device width mode is a constrained design surface, not browser/device emulation.
