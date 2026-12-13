# ADR-041: Unified checkout and native publication baselines

- Date: 2026-12-07
- Status: Accepted

Addon 0.38.0 supersedes the working-copy defaults in this decision. See [ADR-042](ADR-042-working-cache.md).

## Context

Separate Check Out / Renew and Open for Editing actions exposed overlapping
behavior and could leave a checked-out user editing a retrieved snapshot. Frame
upload and component insertion then failed with an internal tree-label message.
A revision checkout by itself does not establish which native upload is the
editing baseline.

## Decision

Expose one Check Out action that acquires/renews the revision lease and activates
a managed working copy. Retain both command IDs for compatibility. Renewal does
not save edits or adopt component uploads. Modified snapshots require an explicit
source choice and retain recovery copies with rebased external paths. Existing
working-copy conflicts require selection, never automatic overwrite or merging.

If the same revision has a newer native upload, offer synchronization to that
exact server snapshot or cancellation. Do not carry stale local edits into that
item. A successor revision is a separate engineering choice. Create Copy and its
numbering semantics remain deferred.

New publication requests include an expected native dataset/file baseline,
validated transactionally after replay lookup. Initial publication expects no
native snapshot. New clients require the advertised backend capability. Omitted
fields preserve legacy request/replay behavior; this is an additive compatibility
contract, not retroactive protection for old clients.

## Consequences

Insert and Upload can offer the shared checkout transition before continuing.
Frame publication recovery retains its original frozen inputs. There is no schema
migration. Teamcenter informs the separation of ownership and revision identity;
this local pilot retains immutable uploaded snapshots within a Working revision
and does not introduce enterprise branching or automatic engineering-item copies.

See [the user workflow](../user/freecad.md) and
[validation](../validation/unified-checkout-2026-12-07.json).
