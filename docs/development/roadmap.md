# Roadmap

The [current handoff](../../DEVELOPMENT_STATUS.md) owns delivery versions and
recent verification. Earlier phase numbering and implementation plans are
[historical records](../history/README.md), not a second active roadmap.

## Delivered

- Backend identity, projects/library permissions, permanent codes and revision history.
- Immutable file storage and exact CAD dependency manifests/workspaces.
- Fenced checkout/check-in, lifecycle, recoverable revision creation and diagnostics.
- Standard/purchased parts, Fasteners association, descriptions and mass evidence.
- FrameForge A masters and P-member derivatives, atomic publication, identical-member
  grouping with Keep separate, explicit splitting/reuse and preserved historical pins.
- Reviewed en/pt-BR item descriptions, original fallback, multilingual search and frozen localized BOMs.
- Persistent FreeCAD browser, contextual PDM status hover, local shortcuts and scoped web administration.
- Shared Direct/Indented/Flattened reports and customizable TechDraw tables/PDFs.
- Remembered automatic CAD/PDF publication and Workbench defaults for new documents,
  report views, drawing presets, numeric formatting and account-scoped preferences.
- Automatic native balloon attachment resolution and explicit links to frozen Direct BOM Positions with reconciliation and PDF validation.
- Online SQLite/blob backups, isolated verified restore, Linux scheduling and stale-run status.
- Shared isometric previews for exact new CAD snapshots in FreeCAD and web browsers.
- Exact-source web 3D inspection of new FreeCAD publications, with component selection and visibility controls.
- Canonical documentation, portable validation harnesses, release artifact tooling
  and owner-approved licensing/contact boundaries.

## Other remaining work

| Area | Remaining scope |
|---|---|
| Contributor/release preparation | Stable Addon Manager distribution source, fresh-profile/clean-start acceptance and broader platform evidence |
| Operations | Off-device backup policy, retention/alerts, disaster-cutover acceptance, production security, wider multiuser/failure acceptance and controlled garbage collection |
| Drawings | Sheet splitting, Indented/Flattened balloon links, automatic placement and specialized-view recognition, CAD-property columns and publication freshness gates |
| FreeCAD 26.3 | Harden native PDF page preparation around the recorded direct-export crash; broaden drawing/platform acceptance |
| Browsing | Explicit preview backfill, per-row lazy loading and broader rendering/platform acceptance |
| Integrations | Broader supplier coverage and explicitly mapped ERPNext synchronization |

Stock/cutting optimization, workflow designers, effectivity/variants, general
multi-CAD support and PostgreSQL production deployment remain separate increments.
No order is agreed for these other features. Code refactors, such as splitting large command
or route modules, should be isolated from behavior changes and preserve all
compatibility/data contracts.
