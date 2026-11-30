# ADR-038 — Exact-source web model previews

Status: Accepted. Date: 2026-11-30.

## Decision

Generate a bounded, self-contained GLB in the FreeCAD client from copies of saved
physical occurrence geometry. Attach it as an immutable derivative of the exact
published native file, with a versioned occurrence manifest. The backend remains
independent of CAD kernels. Repeated occurrences retain separate nodes; identical
translated meshes share geometry. The format uses metres/Y-up and preserves CAD
assembly paths independently of engineering BOM positions.

Render using a locally bundled, pinned MIT-licensed Three.js module and original
ForgePDM controls. The web workspace remains buildless at runtime. Browser-side
CAD import, external conversion services, measurement, editing and backfill are
outside this increment. See the [workflow](../user/web-3d.md).

## Integrity and authorization

Schema 23 adds a derivative association to existing immutable file storage. Both
source hashes and preview hashes are verified. Attachment follows thumbnail
uploader/admin management authorization; retrieval additionally checks managed
source dependency access. A restricted GLB subset excludes external resources,
textures, extensions, animations and arbitrary node transforms. Preview attachment
is idempotent and cannot replace an existing derivative with different evidence.
Geometry is uploader-provided visual evidence, not server-certified BREP geometry.

Export/attachment failures do not undo CAD publication. Recovery uses frozen
credential-free sidecars. Generation defaults on and can be disabled for future
publications. No old engineering snapshots are migrated or backfilled.

## Compatibility

Clients discover capability support. Old clients and servers retain CAD operations;
older snapshots retain thumbnails. Existing backup enumeration includes derivative
file records and bytes. Native preview data never changes CAD, BOM, lifecycle or
checkout identity. Vendor notices retain their upstream license; ForgePDM licensing
boundaries are unchanged.
