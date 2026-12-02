# ADR-036: FrameForge master and derived members

Status: implemented in addon 0.32.0, backend 0.5.0, schema 22 (2026-11-30).
Automatic grouping extends the original explicit grouping rule in
[ADR-040](ADR-040-identical-frame-members.md).

## Decision

FrameForge 0.2.1 owns parametric frame authoring. ForgePDM stores the editable frame
as an A revision and publishes final fabricated members as P geometric snapshots.
Modeling dependencies and intermediate trim/cutout features remain in the master;
derived snapshots never propagate edits back to it. Membership follows supported
chains independently of viewport visibility. Persistent member/occurrence UUIDs
are separate from labels, FrameForge PID and EBOM Position. Independent members
share a part only after explicit geometry/fabrication comparison and user grouping.

Schema 22 adds publication receipts, versioned member manifests, immutable member
evidence and exact source/member derivation relationships. The frame manifest is
separate from external CAD references. Historical retrieval restores its mapping.
An actor-scoped operation UUID and frozen client bundle recover interrupted or
lost-response publications without creating duplicate parts. Changed/new members,
master CAD, evidence and optional PDFs commit through one outer metadata
transaction with existing checkout/lifecycle checks. Scoped service composition
reuses the existing check-in rules without altering shared service state. Staged
immutable bytes can remain unreferenced after rollback, as with ordinary check-in.

M selection is explicit. Finished mass uses final source volume and pinned density
with a distinct evidence basis; FrameForge ApproxWeight is retained as an estimate.
Existing material/description snapshot rules remain authoritative. Native ShapeMaterial
validation for ordinary parts is unchanged. CAD upload never silently updates EBOM.
FrameForge balloons remain owned by FrameForge until explicitly converted; converted
balloons use frozen EBOM Positions. Drawing publication retains existing validation.
See the [user workflow](../user/freecad.md#frameforge-frames-and-fabricated-members)
and [completed implementation plan](../history/frameforge-integration.md).

## Compatibility and tradeoffs

The adapter is optional and lazy. It independently implements the upstream property
interface; FrameForge code is neither copied nor bundled. Exact supported proxies,
version checks and dependency validation fail explicitly when unavailable. Unknown
proxies and direct external subelement dependencies retain existing rejection.
Command IDs, exact pins and prior workspace/recovery contracts remain supported.

Derived snapshots sacrifice standalone parametric editing to preserve shared frame
skeletons and cutting dependencies. Complete rigid frame insertion uses an adapter
tag understood by current clients; older clients reject unsupported representations.
Changed frames inside an assembly graph are synchronized first. Drawing tables whose
member identities change need a separate EBOM/table review before automatic PDFs.
Stock optimization, nesting and purchasing are excluded. Native acceptance is
bounded to the runtime recorded in the [validation evidence](../validation/frameforge-integration-2026-11-30.json).
