# ADR-043 — Assembly Save As

Accepted 2026-12-30 for the first direct-component workflow.

## Decision

Use an explicit two-step command on a selected assembly revision. An editor
previews the current published native snapshot, stored direct BOM and proposed
A/P numbers. A deterministic digest covers the actor, source, selections,
copy metadata, manifests, BOM and proposed numbers. The server recomputes
the plan under a SQLite write transaction. An unrelated allocation may
invalidate the preview. No reservation or lease survives a cancelled preview.

Allocate each selected part revision once and apply that map to all matching
direct CAD occurrences and BOM positions. Keep subassemblies and shared parts
pinned. Preserve BOM quantities independently of CAD occurrence counts.
The new file and dataset IDs reference verified immutable bytes. Managed
Open restores the new document identities and link paths using the manifest
and the [working cache](ADR-042-working-cache.md). Raw FCStd downloads retain
the original embedded paths and metadata. As with any Open, reused Working
components can advance within their recorded revision.

Create items, check in the new Working revisions, audit provenance and record
the actor-scoped retry result together. Schema 25 adds only the replay table.
The browser journals pending requests before submission. An identical retry
after a successful commit returns the same result subject to access checks.
This avoids creating an owner checkout without a desktop workspace.

## Consequences

The server needs no FreeCAD runtime. Verifying blobs during confirmation
can lengthen the write transaction. Native uploads, numbering and revision
creation retain their existing workflows. The first version stops at direct
managed leaf parts. Recursive duplication, frame member regeneration, and
republication of drawings or derived previews require separate workflows.
See the [user guide](../user/save-as.md) for eligibility and exclusions.
