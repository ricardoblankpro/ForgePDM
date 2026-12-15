# FrameForge frames and custom sections

FrameForge creates the geometry; ForgePDM manages its identity and publication.
Install FrameForge separately. Automatic identical-member numbering requires
FrameForge **0.2.1**, ForgePDM addon **0.36.0+** and backend **0.8.0+**.
See [installation and tested runtimes](install.md#support-and-distribution).

| Document/object | Role |
|---|---|
| A-item frame master | Editable skeletons, section definitions, members, trims and cutting dependencies |
| P-item member snapshot | Published final solid for manufacturing, pinned to one exact source publication |

Edit the master to change a member. Editing a retrieved P snapshot does not
update its frame. FrameForge PID, ForgePDM item number and engineering BOM Position
are separate identifiers.

## Prepare the frame

1. Draw the skeleton paths and create the sections using FrameForge's profile tools.
   Keep the section definitions, skeletons and members in the same frame container
   so their native links remain in scope. See [hollow custom sections](#hollow-custom-sections)
   when the section contains more than one closed loop.
2. Finish any trims, miters or cutouts. Exit native CAD edit mode, recompute and
   save through the normal FreeCAD/ForgePDM save workflow.
3. Use **ForgePDM → Maintenance → Review FrameForge Members…**. It lists finished
   occurrences, section, nominal/finished length, cuts, material text and estimated
   mass without changing or saving the document.
4. Check the final members and lengths before publication. Hidden finished members
   count; consumed profiles, intermediate trims/cutouts, skeleton/cutout sketches
   and native section faces are authoring inputs. Addon **0.37.1+** also follows
   face sources and sketch attachment chains, so their consumed helper sketches
   do not enter the BOM. Ordinary native sketches are always excluded from BOM
   lines, even without a FrameForge consumer. Unsupported solids, custom helper proxies, broken
   chains, unsupported versions and external dependencies require review.

The pilot's [local FrameForge issue-137 length fix](../validation/frameforge-length-patch-2026-11-30.json)
can be replaced by a FrameForge update. Recompute and check round-section lengths
after changing that addon. Previously published fabrication evidence is retained.

## Hollow custom sections

For FrameForge **0.2.1**, a simple closed wire can be used directly. A sketch with
an outer and inner contour is a compound of wires; the custom-profile tool does
not accept that compound directly. Create a **planar face with a hole** first.
Use one connected section. An L/C channel still needs a closed outline around
the material; an open polyline defines a path, not a solid cross-section.

For example, a round tube with outside diameter 40 mm and 2 mm wall has two
concentric circles: diameters 40 mm and 36 mm. Fully constrain them in a section
sketch, preferably around its origin on XY. The skeleton is a separate sketch:
it defines the beam paths, not the cross-section.

In FreeCAD 26.3, the following Python-console example creates a native parametric
face. Select exactly one section sketch in the tree before running it:

```python
doc = App.ActiveDocument
sketch = Gui.Selection.getSelection()[0]
face = doc.addObject("Part::Face", "CustomSectionFace")
face.Sources = [sketch]
face.FaceMakerClass = "Part::FaceMakerBullseye"
face.Placement = sketch.Placement.inverse()
doc.recompute()
```

`Sources` keeps the face linked to the sketch. The face maker retains inner holes;
the inverse placement puts the face into local XY for FrameForge's extrusion.
Place the face in the same frame container as its source sketch and skeleton.
If the sketch's attachment plane or placement changes later, recheck the face's
orientation: this example sets its inverse placement when the face is created.

Then use the FrameForge task panel:

1. Clear the selection and choose **Create Custom Profile** (`Shift+C`).
2. Click **Select Profile**, then select the new **CustomSectionFace** in the tree.
3. Clear the selection again and select the skeleton edges in the 3D view; use
   Ctrl for several. The panel's **Edges** field must list those paths.
4. Set the desired material/optional weight and price, then accept. Without path
   edges, supply a positive **Length** to create a standalone member.
5. Hide the source sketch/face if they obscure the members. Editing section
   dimensions updates the face and member geometry; save explicitly when ready.

Creating the section does not assign a ForgePDM M material. Native FrameForge
material text and the [managed material assignment](materials.md) are independent.

## Publish the master and members

Create or check out a managed A master. Choose its project during first registration.
Then use **Create / Upload…**, **Check In Current Revision**, or **Maintenance →
Synchronize FrameForge Members…**.

Routine Upload/Check In opens a consolidated review only for changed members,
membership changes or decisions. Synchronize FrameForge Members always opens it.
Unchanged members reuse their exact published snapshots. In the review:

1. Check each changed row's proposed P-item/revision and description. Choose a new
   P-item, an editable mapped revision, an explicit successor of a Released revision,
   or an exact previously published member snapshot.
2. Select an exact M catalog revision when assigning a material. **Keep mapped
   material** retains its captured description/density; explicitly selecting the
   material again refreshes that snapshot. Generic FrameForge text never infers a grade.
3. Check grouped quantities and use **Keep separate** where independent identities
   are needed. Changing materials recalculates the grouping proposals.
4. Hover over the **Change** column for before/after fabrication evidence. Enable
   **Show unchanged** to inspect reused rows. Compatible actions/materials can be
   applied to selected rows in bulk.
5. Confirm publication. Source, changed/new member data, derivation evidence and
   configured drawing PDFs commit in one server transaction. Upload keeps the
   checkouts; Check In releases the enrolled checkouts after success.

Exact snapshot reuse needs identical finished geometry, fabrication and material;
it creates no replacement member dataset and needs no member checkout. Updating
an existing revision needs an owned live checkout. The review can authorize
acquiring available member checkouts atomically; another user's lease blocks an
update and shows its owner/expiry. Check In releases only the retained leases
enrolled by the frame publication. Renewed/replaced leases require reconciliation;
unrelated and legacy leases are not inferred from ownership alone.

New P-items inherit the master's earliest active project in which you can create
items. A projectless master requires administrator access. Later uploads do not
ask for the project again; existing mapped parts retain their assignments.

## Identical members and later changes

New unnumbered members with equivalent finished solids share a proposed P-item
and quantity by default. The comparison includes machining, section, exact M
revision and captured physical properties. Rotation/translation are allowed;
reflection/scaling are excluded. Length, mass or rounded display values alone
never prove equivalence. Uncertain/unsupported comparisons remain separate.
The [API contract](../development/api.md#atomic-frameforge-publication) records the
geometric tolerance and occurrence-level evidence.

**Keep separate** persists for independent source features. Repeated links remain
occurrences of their source feature. Assigned and unassigned members do not group
together. New members may reuse an identical published P-item in this frame after
materials are resolved; several matching published parts require target selection.
Existing P-numbers never merge automatically, and there is no automatic cross-frame
catalog search. Cancelling before submission assigns no new identities.

When an automatic group diverges, review the proposed subsets. Members unchanged
from the pinned part retain its number; different subsets become new P-items.
If every subset changed, choose which retains the original identity. Legacy manual
groups or copied identities need explicit reconciliation: select the affected
finished occurrences and synchronize to assign independent identities.

Placement-only changes reuse snapshots. Quantity changes/removals need review;
removed parts remain in history. A newer server snapshot/description needs an
explicit mapping choice. Object names and FrameForge PID are not identity keys.
Each occurrence retains its own fabrication and alignment evidence, even when
several occurrences share one representative P-item.

## BOM, drawings and assemblies

The engineering BOM uses published member quantities and exact pins. Frame
publication updates the BOM when [Automatic BOM](bom.md#automatic-updates-on-publication)
is enabled for the frame revision. For a manual BOM, use **BOM / Mass… → Update
from CAD** after publishing. Finished mass uses final solid volume and captured
density. FrameForge ApproxWeight remains a separate estimate.

Member tree rows show the managed P-number/revision/occurrence and description.
These projections do not save or dirty published frames. A member checkout alone
does not permit editing the A master. Generic FrameForge balloons retain their
owner until **Link BOM Balloon…** explicitly converts them to frozen BOM Positions.

When mapping changes identities already used by a drawing table:

1. Disable **Automatic Drawing PDFs…** and publish the members.
2. Review the engineering BOM, then explicitly update the drawing table/balloons.
3. Re-enable PDFs and publish the corrected drawing source.

Tables/PDFs retain their frozen evidence until those explicit updates. See
[drawings](drawings.md) for linking and publication rules.

Frames insert into assemblies as complete rigid units, including repeated members.
Selected snapshot pins and occurrence placements remain explicit. Publish a changed
frame master before synchronizing a containing assembly graph. Old snapshots restore
their own mappings. See [managed component editing](freecad.md#managed-editing-component-updates-and-cancellation).

## Interrupted publication and limits

Retry the same command to recover its frozen intent before considering newer edits.
Ambiguous failures retain replay evidence; definitively rejected unpublished intent
can be archived for a fresh review. Keep workspace/recovery bundles with backups.
The [API contract](../development/api.md#atomic-frameforge-publication) owns versioned
intents, manifests, checkout enrollment and legacy recovery compatibility.

This integration does not provide stock purchasing, nesting or cutting optimization.
