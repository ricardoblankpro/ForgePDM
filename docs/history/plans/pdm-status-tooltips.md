# PDM status tooltip design

Approved on 2026-11-29 and implemented on 2026-11-30 in addon 0.30.0.
This record preserves the approved examples; current behavior is owned by the
[FreeCAD workflow](../../user/freecad.md#assembly-support-and-tree-display).
The tooltip should explain the item's current state and the next useful action
without exposing UUIDs, dataset/file pins or raw server timestamps.

## Presentation

Use item number and revision, the displayed description, lifecycle, checkout,
relevant local/server differences, a contextual next action and the last successful
server check in the user's local timezone. Keep wording short and omit irrelevant
rows. Distinguish updates within one revision from adopting a different revision.
Adapt actions to document versus component context and actual access/checkout
state. Preserve the existing requirement that commands recheck authorization.

Technical identifiers remain available for diagnostics; the location of those
diagnostics can be chosen during implementation. This design does not approve
new automatic uploads, checkout acquisition or component replacement.

## Approved hover examples

Descriptions, people and times below are illustrative. Render real values from
the selected occurrence/revision and the user's local timezone.

### Local changes without checkout

```text
A000003 · Revision A
GRAMPO FIXADOR GUARDA-CORPO

Lifecycle: Working
Checkout: Not checked out
Changes: Not uploaded

Next: Check Out / Renew, then Upload or Check In.

Last checked: Today, 15:07
```

### Own checkout with unsaved edits

```text
A000003 · Revision A
GRAMPO FIXADOR GUARDA-CORPO

Lifecycle: Working
Checkout: Yours · expires today at 17:30
Changes: Unsaved edits

Next: Save your changes.
Upload keeps your checkout; Check In finishes editing.

Last checked: Today, 15:07
```

### Saved changes awaiting publication

```text
A000003 · Revision A
GRAMPO FIXADOR GUARDA-CORPO

Lifecycle: Working
Checkout: Yours · expires today at 17:30
Changes: Saved locally, not uploaded

Next: Upload to share your changes,
or Check In to finish editing.

Last checked: Today, 15:07
```

### Another user's checkout

```text
A000003 · Revision A
GRAMPO FIXADOR GUARDA-CORPO

Lifecycle: Working
Checkout: Ana Silva · expires today at 17:30
Your copy: No local changes

You can view this revision.
Editing requires the checkout to become available.

Last checked: Today, 15:07
```

### Newer upload of the same revision

```text
A000003 · Revision A
GRAMPO FIXADOR GUARDA-CORPO

Lifecycle: Working
Checkout: Not checked out
Your copy: No local changes
Server: Newer upload of revision A available

Next: Review Update Selected Components from Server.
Your assembly keeps its current version until you update it.

Last checked: Today, 15:07
```

### Newer revision

```text
A000003 · Revision A
GRAMPO FIXADOR GUARDA-CORPO

Lifecycle: Released
Your assembly uses: Revision A
Latest revision: B

Next: Use Manage Component to review revision B.
Revision A remains in your assembly until you replace it.

Last checked: Today, 15:07
```

### Current copy without changes

```text
A000003 · Revision A
GRAMPO FIXADOR GUARDA-CORPO

Lifecycle: Working
Checkout: Not checked out
Your copy: Matches the latest upload
Changes: None

Next: Open for Editing to make changes.

Last checked: Today, 15:07
```

### Unavailable server status

```text
A000003 · Revision A
GRAMPO FIXADOR GUARDA-CORPO

Server status could not be refreshed.
Checkout and update availability are unconfirmed.

Next: Refresh ForgePDM Status when connected.

Last successful check: Yesterday, 16:42
```

## Implementation requirements

- Keep native command IDs, exact revision/snapshot pins, status badges and
  permission/checkout rules compatible. This increment concerns presentation.
- Capture unsaved document edits separately from saved bytes that differ from
  the last uploaded snapshot. The pre-implementation combined `dirty` value in
  [pdm_status.py](../../../clients/freecad/freecad/forgepdm/pdm_status.py) cannot
  establish both states by itself. Both conditions may hold simultaneously.
- Preserve useful combinations: local changes plus a newer server upload, expired
  own checkout, Released revisions without a successor, local component generations,
  missing uploads, read-only access and unknown local snapshot identity.
- Stale remote data must not imply that a checkout is currently available or that
  a copy is current. Local facts can remain visible when independently known.
- Keep technical details out of ordinary hover text, and escape descriptions and
  display names when producing rich text.
- Verify state combinations, contextual action wording, local date/time formatting,
  offline/stale behavior and full-description display in Qt/native acceptance.

Current behavior is documented in the
[FreeCAD workflow](../../user/freecad.md#assembly-support-and-tree-display).
