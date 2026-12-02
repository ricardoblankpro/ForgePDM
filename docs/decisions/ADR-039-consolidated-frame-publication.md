# ADR-039 — Consolidated frame publication

Accepted 2026-12-01. Extends ADR-036 without replacing member P-items.

Use a pure client planner and batch read-only preflight to preserve exact member
pins automatically. Present member/membership changes in one review, always
available through explicit Synchronize. Geometry and material evidence determine
reuse; presentation fields and placement do not change a manufactured part.

Version-2 intents authorize missing checkout acquisition within the existing
publication transaction. Snapshot/description/lease fences are revalidated there.
Receipts identify retained member leases, including carry-forward across unchanged
uploads; later Check In releases only proven enrolled tokens. A failure rolls
back acquisitions with metadata. No database schema migration is required.

Keep version-1 models, normalization and fingerprints unchanged for old receipts
and interrupted bundles. Capability discovery gates new requests; schema remains
23. Independent materials, explicit EBOM synchronization and drawing validation
remain authoritative. See the [user workflow](../user/freecad.md#frameforge-frames-and-fabricated-members).
