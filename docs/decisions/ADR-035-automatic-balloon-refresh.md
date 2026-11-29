# ADR-035 — Refresh resolvable automatic balloons after geometry changes

Status: accepted, 2026-11-29, following the owner's request to reserve manual
relinking for cases that cannot be determined automatically from the arrow.
Extends the refresh policy in [ADR-030](ADR-030-automatic-balloon-attachments.md)
and [ADR-031](ADR-031-stable-balloon-geometry-evidence.md).

## Decision

Existing automatic balloon links are retried after component geometry or view
changes in an authorized editable working document, after an explicit Drawing BOM
update, and before saving a new Upload / Check In source. Assembly graph commands
also retry before their initial source save and on their reviewed publication
copies before freezing the per-document CAD/PDF intent.

One arrow contact and one matching frozen Direct BOM entry are required for an
unattended refresh. The existing geometric contact tolerance, supported view
types, revision mapping, BOM Positions and exact component pins are unchanged.
An unambiguous result uses the existing guarded linking transaction and current
version-3 evidence. A previously unresolved automatic link can recover when its
arrow becomes unambiguous. This is authorized reevaluation against current
geometry, not a claim that an old fingerprint proves geometric equivalence.

Background refresh and publication preparation do not open component/table
choosers. Ambiguous, missing or unsupported targets remain unresolved for **Check
BOM Balloons / Link BOM Balloon**. Native placement/arrow-movement workflows and
the explicit linking command retain their existing interactive choices.

Manual format-1 bindings, literal balloons, deliberately replaced Text
expressions, unreadable binding metadata and unknown fingerprint profiles are not adopted.
The service rechecks Working lifecycle, edit access, live owned checkout,
document/session/geometry/table state and CAD edit mode before writing. Ordinary
user operations cannot edit publication copies; only the graph's reviewed
pre-publication context enables that path.

## Observer and publication boundaries

Review preparation was extended on 2026-11-29 after the open drawing exposed
missing entry points: three uniquely resolvable links were still flagged because
no new geometry event followed checkout. **Check BOM Balloons** and its **Recheck**
button now run authorized automatic repair before rendering the remaining issue
list. Verified edit-lease acquisition queues existing links as well. Cached
eligibility only schedules work; the linking workflow still performs fresh server
permission/checkout and local geometry/session checks. Offline/read-only review
does not repair links, and raw diagnostics remain read-only. Stored ambiguity
reasons take precedence over obsolete attachment-change diagnostics.

Geometry notifications queue work only for known editable managed working
documents, excluding restoration and publication staging. Work waits for native
transactions, edits, mouse gestures, modal windows and background calculations to
finish. Our binding transactions suspend observation to avoid recursive updates.
Undo/redo/abort clear queued work without immediately relinking.

Opening a drawing, diagnostic inspection and PDF validation stay read-only.
Publication preparation updates the editable source before saving/freezing it;
the PDF exporter still rejects invalid bindings in the frozen snapshot. Recovery
resolves an already-frozen publication intent before any rendering or refresh,
preserving its original CAD/PDF bundle and newer user edits. Pending graph steps
without a per-document publication intent can still refresh their staged source.

No server BOM synchronization, native geometry edits, automatic upload/check-in,
backend/schema migration or binding-format change is introduced. Existing format
1–3 readers and table formats 1–7 remain compatible.

## Verification

Unit tests cover unattended unique matches, ambiguity, manual/unknown binding
preservation, permission/checkout/session/geometry races and staging boundaries.
The isolated native harness extends ordinary/isometric picking, arrow movement,
undo/redo and persistence checks with component-change notifications, unattended
refresh, manual-link preservation, ambiguity/recovery and the graph preparation
context. Native evidence is scoped to its dated runtime and fixtures.
