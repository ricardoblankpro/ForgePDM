# ADR-045 — Engineering change control

Accepted 2026-12-30 for backend 0.12.0 and schema 26.

## Decision

Keep engineering changes separate from revision lifecycle. A request records
a problem and its disposition. An order groups authorized work and review
rounds. A notice freezes release evidence. Direct orders and orders linked
to requests use the same release transaction. This follows the distinction
between affected and resulting objects in established PDM systems. ForgePDM
uses three predefined approval paths and one engineering release boundary.
General workflow authoring and manufacturing execution remain outside scope.

The strictest applicable project policy governs shared items. Existing
projects retain ordinary revision behavior. Controlled orders retain their
review requirement after a policy downgrade. Actors need project access
and permission to read the underlying revisions. The authorization step
checks owner access across controlled targets. MCP has read access only.

## Integrity and tradeoffs

An immediate SQLite write transaction checks versions and per-actor operation
IDs. Revision creation binds the result inside its creation transaction.
Submit captures exact revision IDs, file evidence, direct structures, impact
paths, contributors and decisions. Approval and release recalculate evidence
and check file integrity. Material changes require another review round.
The normal lifecycle checks execute inside the same transaction, children
first. Failure rolls back lifecycle events, request completion and notice.
A PDF is rendered on demand from frozen data, outside the commit.

Impact follows stored relationships, including exact CAD pins and recognized
parameter properties. It cannot discover unrecorded expressions or model
geometry. Traversal stops at restricted parents, 32 levels or 2,000 paths.
Incomplete traversal prevents submission. Checking stored files during a
write transaction favors correctness over writer throughput. Measure large
orders before increasing deployment scale.

[Workflow](../user/changes.md) · [API](../development/api.md#engineering-changes)
