# ADR-042 — Revision-addressed FreeCAD working cache

Accepted for addon 0.38.0. This supersedes the separate working-copy and local
generation defaults in ADR-033 and ADR-041. ADR-007 still governs new revisions.

A normal workspace has one working file per revision. Its ledger records the
last uploaded dataset/file and a separate local baseline hash because FreeCAD
rewrites external paths and restores native metadata. The server and account own
the cache identity. An OS lock limits a workspace to one live client process.

The Teamcenter managed-cache concept informs reuse and checkout renewal.
ForgePDM resolves each recorded revision independently at Open. Direct FreeCAD
links share local geometry. Exact historical configurations and frozen inputs to
publication use separate files. Structural changes to generated representations
require native member and joint validation.

Bulk operations reuse the existing backend APIs. The reviewed dependency graph
publishes child-first, and its journal retains completed steps after partial
failure. Frame masters, fabricated members and configured drawing PDFs retain
their transaction boundaries. Check In All releases unchanged owned checkouts
with the reviewed checkout ID and version. Cancellation restores local geometry
before requesting release of that exact lease.

The workspace format keeps legacy ledger readers and publication recovery.
Existing installations start a fresh working cache. No server data conversion
is required. See the [FreeCAD workflow](../user/freecad.md).
