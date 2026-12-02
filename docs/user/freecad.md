# FreeCAD workflow

Use the ForgePDM Workbench to operate on managed documents. The server owns PDM
identity, permissions, revision pins and lifecycle. Display labels are not IDs.

## Browse and choose a workspace

**Open from ForgePDM…** opens a persistent dockable/floating browser. Search by
item number or description and filter P/A/S items. Select the intended revision
and exact native snapshot before opening. Current revision/newest uploaded native
snapshot are initial defaults, not substitutions for explicit historical choices.

- **All Items** searches the authorized catalog.
- **Recent Items** retains up to 30 exact successfully opened snapshots.
- **Favorites** retains up to 100 local item bookmarks and resolves current access.
- **My Checkouts** shows your server leases, including expired leases.

Shortcuts are scoped to the FreeCAD profile, server and account. Clear Recent
affects local history only. Unavailable records are omitted without deleting
bookmarks. Missing native CAD prevents opening that snapshot. Hiding/reopening
the browser preserves its controls; changing accounts clears protected content.

The browser remembers its dock position across normal FreeCAD restarts, including
tabs alongside **Model** and **Tasks**. Without a saved position it joins the native
Model/Tasks panel area. You can still drag it elsewhere or float it. After restarting,
log in and choose **Open from ForgePDM…** to show it in its restored position;
login and catalog contents are not restored automatically.

Use **Session → Set Workspace…** to configure a local root per server/account.
Managed working copies live under `working/<uuid>/model.FCStd`; retrieved
configurations live under `configurations/<uuid>`. The `.forgepdm` directory holds
verified caches, locks and ledgers. Keep the whole workspace together and do not
edit its ledgers manually. Configuration folders accumulate; cleanup is explicit.
Opening the same exact snapshot activates an existing document and preserves its
unsaved edits. A different snapshot opens separately.

## Tree descriptions

The native tree's **Description** column follows the description language selected
in the ForgePDM browser, as do subsequent assembly BOM reports and drawing-table
generation. Approved translations appear where available; otherwise the original
description is shown. **Original descriptions** always shows original text.

Embedded Fasteners and links to them show the description of their exact associated
S revision. They keep their containing document's checkout/status context. If a
Fastener has changed size or lacks a usable catalog association, the tree shows
its local parameters or label until the association is reviewed through the normal
Upload/Check In workflow. It never borrows the assembly description.

Hover over any populated **Description** cell to read its full text without widening
the column. These tree presentations do not modify labels, `Label2`, description
metadata, geometry, saved files or frozen drawing tables. An explicit unsaved source
description remains visible until saved/reconciled; it never acquires a translation
of different text. Language changes refresh the tree asynchronously.

## Snapshot previews

The browser shows an isometric preview of the selected **Uploaded CAD** snapshot.
Changing revision or upload changes the image; an older selection never borrows
the newest upload's preview. Missing or unavailable previews show a placeholder
and do not prevent opening CAD. Changing accounts clears protected images.

New Upload and Check In operations prepare a 384px isometric PNG after saving the
model. Generation preserves your camera, selection, visibility, animation setting
and saved file bytes. A dirty linked component prevents a potentially misleading
preview. Automatic capture currently limits each model/dependency file to 256 MiB
and uses an existing 3D view. A document without a usable 3D view gets a placeholder;
this increment does not render drawing sheets separately.

Preview failure does not undo a successful CAD upload/check-in. If a check-in
preview remains pending, retry **Check In** to recover the same saved image while
that operation remains current. Newer local edits are never included in that retry.
Normal Upload reports optional preview failure but has no separate repair command.
Previously uploaded files are not automatically opened, saved or backfilled.
Use backend 0.1.2 or later for the thumbnail API; CAD workflows remain compatible
when an older server cannot accept a preview.

## Create, edit and publish CAD

1. Save the FreeCAD document. **Create / Upload Current Document** registers a new
   P/A item in an editable project and prepares a managed working copy. An admin
   may create a projectless item. New items start at Working revision A with an
   eight-hour checkout owned by their creator.
2. Upload managed components before their parent. The parent captures exact
   revision/dataset/file/object references; save/upload component changes first.
3. Use **Check Out / Renew** on an existing Working revision to obtain or renew
   your lease and prepare an editable working copy. Retrieved snapshots remain
   read-only until a supported working-copy operation prepares another file.
   A clean existing working copy keeps its saved bytes when checkout is renewed,
   preserving its uploaded source pin for drawing publication. Actual edits or
   changed tree labels are saved and require another upload before publication.
   Successful checkout/renewal is reported in the Report view without a popup.
   If a retrieved snapshot has unsaved edits, checkout is still acquired and the
   current document is preserved; preparing a separate working copy is deferred
   and reported there as well.
4. Edit and save. **Upload** publishes a native snapshot and keeps the checkout.
   **Check In** saves and atomically publishes the native file, dependency
   manifest and evidence, then releases the checkout. When [automatic drawing
   PDFs](drawings.md#publish-pdfs-automatically-with-cad) are enabled, CAD and all
   pages are stored together before checkout is released. Check In does not prompt
   for a change note; an omitted note preserves the revision note.
5. **Release** makes a checked-in Working revision immutable. An assembly's
   direct components must already be Released. Upload/check-in does not
   synchronize the engineering BOM; use [BOM review](bom.md) separately.

A failed response may leave a durable operation journal. Retry the command to
recover the original result before starting a new intent. Newer unsaved changes
are preserved and are not silently included in an old retry. Keep journals with
workspace backups; see [recovery](../operations/server.md#recovery).

ForgePDM saves refresh external link paths to their currently loaded components,
including working copies moved to another folder. Exact component identities and
placements are retained. If an upload reports that a CAD reference changed, keep
the assembly and its components open and retry with addon 0.24.4 or later. The
saved snapshot must still pass reference validation; unresolved components or
genuine target changes require inspection. A failed upload can leave an existing
item or checkout, so continue with that item rather than creating a duplicate.

## Managed editing, component updates and cancellation

**Open for Editing** opens a separate managed working document and acquires or
renews your checkout. The original saved configuration and other assemblies keep
their references. Checkout retains the source snapshot baseline, so no preliminary
parent upload is needed before component updates. The editing action offers newer
uploads of the same component revisions; you can keep the saved configuration.
**Open** continues to retrieve the selected saved configuration without checkout.

Edit a child and save it locally. In the parent, select its occurrence and choose
**Manage Component… → Update saved local changes of the same revision**. Choose
the saved working copy if several exist. The child needs your live checkout.
The occurrence chooser selects all matching direct occurrences of that item/revision
by default; deselect any you want to retain before confirming the review. The child
need not be uploaded first. Unsaved source changes are excluded: save them before review.
Adoption freezes a separate local generation, so further child editing does not
change the parent until another update. These generations survive restart.

Use **Update Selected Components from Server…** to adopt a newer uploaded snapshot
of the same revision. The assembly must be saved locally and checked out. This
update preserves the previous component document and any unsaved edits in it;
it does not upload, discard or incorporate those edits into the selected server
snapshot. You do not need to revert a drawing display change in the old component
to update its assembly occurrences. Saved dependency bytes and exact pins are
still verified, and BOM synchronization keeps its stricter unsaved-component check.
**Create Next Revision** creates a separate revision;
**Manage Component…** also offers explicit newer-revision adoption and item
replacement. Different-item replacement retains explicit object mapping.

Deleted or added source fasteners are structure changes. New representations
record member identities independently of live links. If an older assembly reports
missing members, use **Reconcile Component Representation…**. It verifies the
saved uploaded source and recorded occurrence identity, then rebuilds the members
without recreating the occurrences. Missing source identity, ambiguous legacy
records or unresolved joints stop recovery. A joint attached to deleted geometry
must be repaired or removed explicitly; unrelated joints and placements remain.

**Upload Assembly Graph…** and **Check In Assembly Graph…** review the active
assembly and its dependencies. Changed editable documents are saved child-first;
missing checkouts require explicit acquisition. Upload retains checkouts; Check In
releases each published document's checkout. Frozen local generations are published
before their parents and receive real server pins. Existing editing documents are
retained, including newer changes made after publication was prepared. Preview
capture remains optional. Review engineering BOM synchronization separately.

A graph operation freezes its original saved inputs before publishing. Retry the
same graph command after an interruption to recover its original operation.
Completed children remain published if a later document fails; this is not one
server transaction across the whole assembly. Resolve multiple distinct saved
configurations of the same revision before coordinated publication.

**Check Out / Renew** reuses an open working copy of the same revision and exact
snapshot in the same workspace. Renewing does not save unsaved edits. When open
copies have different snapshots, or several working copies exist, choose the copy
explicitly; existing component pins remain unchanged. The native tree distinguishes
**Snapshot** and **Working copy** in the PDM status column. Identical inactive
copies that cannot yet be identified remain ambiguous until one is activated.
**Open for Editing…** also offers a review of newer external component snapshots.
That optional review does not require FrameForge members to be synchronized first;
upload and engineering BOM synchronization retain their strict geometry checks.

**Cancel Check Out…**, available from the document menu and browser, abandons
unpublished local changes and releases your exact checkout. From a snapshot, the
command resolves its open working copy using the same rules. Select the working
copy explicitly when several exist. The review names affected open parents and retains
recovery copies of saved and unsaved documents under the workspace's
`.forgepdm/recovery/`. Affected parents return to the reviewed uploaded snapshot;
unrelated edits remain. Incompatible joints or missing parent edit rights stop
restoration. Interrupted publication must be recovered first. For a revision with
no uploaded snapshot, cancellation preserves its local recovery copy and leaves
the server item/revision intact.

Cancellation never removes uploaded history. Changes already uploaded remain
published; reverting them is a separate engineering action. Keep recovery bundles
and graph-operation snapshots with workspace backups; automatic pruning is not
provided. See [server recovery](../operations/server.md#recovery).

## Insert components from the browser

Activate the destination assembly, then choose a P or A item, revision and uploaded
snapshot in the ForgePDM browser and click **Insert into Assembly**. The destination
must be a managed Working copy with your live checkout. Parts with several root
objects prompt for the object to insert.

Subassemblies insert as rigid units including supported Fasteners objects outside
the source Assembly container. Source fasteners and their attachments stay where
they are. The selected occurrence starts at the destination origin; position it
or add native Assembly joints. Each click inserts one occurrence, undoable as one
transaction. Generated representation objects are implementation details; edit the
occurrence rather than its member links. Use addon 0.27.0 or later for version-1 representations. Files updated to version 2 require addon 0.28.0 or later.

Insertion uses the chosen uploaded snapshot, including its pinned dependencies.
Unsaved source edits are not inserted. Save/upload the destination explicitly and
review its engineering BOM separately; the parent counts one subassembly occurrence,
while its fasteners remain in the subassembly BOM.

## Assembly support and tree display

Supported managed graphs include whole-object external `App::Link` references
and the bounded native `Assembly::AssemblyLink` adapter. Repeated occurrences and
native subassemblies retain their own pins. Standard joints are constraints and
do not count as BOM components. Arrays, arbitrary proxies, general subelement
links and cross-document expressions require separate adapters. Fasteners has a
specific association adapter; see [components](components.md).

Tree labels use `ITEM-REVISION|OCCURRENCE`, such as `P000001-B|2`. Occurrence
numbers are scoped to the immediate parent and exact component revision, survive
reordering and are not reused after deletion. They are not quantities or BOM
positions. **Refresh ForgePDM Tree Labels** requires an owned Working checkout.
The tree also projects description and PDM status. Hover over the **PDM status**
column to see the full displayed description, lifecycle, checkout owner and local
expiry time, local changes, available server updates and a contextual next step.
Unsaved edits and saved changes awaiting upload are shown independently. A newer
upload of the same revision is distinct from adopting a successor revision;
document and component actions are worded accordingly. Embedded Fasteners retain
their containing document's editing status, identified explicitly in the hover.

**Refresh PDM Status** checks the server on demand; background checks run while
the status display is enabled. Last-check and checkout times use your local
timezone. Offline/stale status leaves checkout and update availability unconfirmed,
while independently known local edits remain visible. Hover never saves, acquires
checkout, publishes or replaces a component. Commands still recheck authorization.
Read-only access is identified using backend 0.4.1 or later; older servers leave
editing access unconfirmed. Description-column tooltips retain their existing
full-text display. Technical snapshot details are available through the
[explicit diagnostic helper](../development/api.md#native-tree-status-diagnostics).

Raw FreeCAD File → Open can
use a filename as the document heading; managed opening reapplies PDM identity.

## FrameForge frames and fabricated members

Requires FrameForge **0.2.1**, addon **0.36.0**, and backend **0.8.0** or later
for automatic identical-member numbering.
Install FrameForge separately. The native frame is the editable **A-item master**;
finished manufactured members are **P-item geometric snapshots**. Keep skeletons,
custom sections, trims and cutting dependencies in the master. Editing a retrieved
P snapshot does not update its frame.

**ForgePDM → Maintenance → Review FrameForge Members…** lists finished occurrences,
PID, section, nominal/finished length, cuts, material text and estimated mass
without modifying or saving the model. Hidden members count; intermediate modeling
features and directly consumed native skeleton/cutout sketches do not. Unsupported versions, missing proxies, broken chains and direct
external subelement dependencies stop the operation for review.

Choose the project when first registering the A master. Later uploads/check-ins
reuse its server-side project membership without asking again, including when new
members are added. If the master is shared across projects, new parts inherit its
earliest active project in which you can create items; projectless masters require
administrator access. Existing mapped parts retain their own project assignments.

Create or check out a managed A master, then use **Synchronize FrameForge Members**,
**Upload**, or **Check In**. Unchanged members reuse their exact published snapshots automatically. Routine Upload/Check In opens a consolidated review only for member or membership changes and decisions; **Synchronize FrameForge Members** always opens it. Review each changed part mapping and description. Choose a new
P-item, a mapped Working revision, an explicit successor of a Released revision,
or an exact previously published member snapshot. Existing P revisions can also
be selected. Reuse requires identical finished geometry, fabrication and material;
it retains the selected snapshot without acquiring a member checkout. Changed
existing revisions require owned live checkouts. The review authorizes acquiring available member checkouts inside the publication transaction; individual checkout prompts are removed. Another user’s checkout blocks an update and is displayed with its owner/expiry. New unnumbered members with equivalent finished solids automatically share one
proposed P-item. Each review row shows its quantity, member occurrences and match
reason. Select a grouped row and choose **Keep separate** to give its independent
features separate identities; that override persists in the saved master. Repeated
links remain occurrences of their source feature. Change material choices on the
separated rows when only some occurrences need a different material.

Grouping compares the final solids after machining, section specification, exact
M revision and captured physical properties. Unassigned members may group together;
assigned and unassigned members cannot. Rotation and translation are allowed;
reflection and scaling are excluded. Topology, bidirectional solid comparison and
boundary checks use a fixed **0.000001 mm** geometric tolerance. Reported fabrication
lengths may differ by at most **0.001 mm**, after solid equivalence is established.
Length, mass and display rounding never prove equivalence. Unsupported or uncertain
comparisons keep members separate.

New members may join an identical published P-item in this frame after materials
are resolved. Several matching published P-items require choosing the target or
Keep separate. Existing P-numbers never merge automatically; P000018/P000020 keep
their existing identities. There is no cross-frame automatic catalog search.
Material changes recalculate proposals before submission; changed group membership
opens the review again. Cancellation before submission assigns no new identities.

The review initially hides unchanged rows; enable **Show unchanged** to include them.
Hover over the Change column for before/after fabrication evidence. Select rows to
apply a compatible action or material choice in bulk; a bulk catalog-material
choice prompts once for the group. Display precision never changes geometry checks.
Placement-only edits reuse member snapshots; quantity changes and removals require
review. Removed P-items remain in history. A newer server snapshot or description
requires explicit mapping review before updating it.

Version-2 and version-3 publications record retained member checkout tokens in their server
receipt. A later Check In releases those enrolled leases even when the members
are reused unchanged. Unrelated checkouts are preserved; a renewed/replaced retained
lease requires reconciliation rather than silently releasing it. Legacy version-1
publications have no such enrollment evidence, so unrelated/legacy leases are never
inferred from ownership alone. New version-3 publications require backend 0.8.0; old
frozen operations retain their original recovery contract. Definitively rejected
version-2/version-3 publications with no server receipt archive their frozen intent for
evidence and allow a fresh review on retry; ambiguous failures keep frozen replay.

Persistent identities survive label/PID changes and supported trim/cutout chains.
Automatic groups that diverge propose separate subsets. Members still equivalent
to the pinned published part retain its P-number; differing subsets become new
P-items. If every subset changed, choose which retains the existing identity.
Manually grouped legacy members and copied identities retain explicit reconciliation:
select the affected finished occurrences and synchronize to assign independent
identities. Exact occurrence fabrication evidence and representative-to-occurrence
rigid transforms are retained in version-2 manifests; exact geometry hashes and
historical publications are preserved. Removed members disappear from the next frame manifest;
previous parts and publications remain available. Review the EBOM removal separately.

Select an exact M catalog material explicitly; generic FrameForge material text
never infers a grade. Assigned P descriptions follow the existing material rule.
**Keep mapped material** preserves its captured description/density; selecting the
material again explicitly refreshes them. Finished mass uses final solid volume
and captured density. FrameForge ApproxWeight remains a separate estimate. Shared
BOM reports and optional drawing columns expose section, size, finished length,
cuts and cutout evidence.

Source, changed/new members, derivation evidence and configured drawing PDFs
publish in one server transaction. Upload retains changed checkouts; Check In
releases them after successful publication. Interrupted operations resume their
frozen intent before new edits are considered. Current local changes survive
recovery; keep the workspace and its recovery bundles backed up.

**Synchronize Engineering BOM** remains an explicit reviewed step after publication.
Member quantities and exact snapshots come from the published frame manifest.
Old snapshots restore their own mappings. Frames insert into native assemblies as
complete rigid units including repeated members; component updates use selected
snapshot pins and preserve occurrence placement. Publish a changed frame master
before synchronizing a containing assembly graph.

Frame member tree rows show `P-number–revision|occurrence` and their managed
description, including members inside Assembly/group containers and inserted rigid
frames. Display follows the selected description language when a matching reviewed
translation is available. After publication these are tree-only projections; they
do not dirty or save the frame. An authorized tree-label refresh before a later
publication persists the standard occurrence labels. FrameForge object names, PID,
geometry and modeling references retain their meaning.

The PDM status column shows each member's managed revision and status, and directs
geometry editing to the master. A member checkout alone does not permit editing
the master. FrameForge PID stays separate from EBOM Position. Existing FrameForge
balloons retain their owner until **Link BOM Balloon** explicitly converts them;
ForgePDM balloons then use the frozen BOM Position.

Automatic PDFs retain the existing frozen-table/balloon validation. When mapping
changes part/revision identities used by an existing drawing table, first disable
Automatic Drawing PDFs and publish the members; review the EBOM and update the
drawing table, then enable PDFs and publish again. Stock purchasing, nesting and
cut optimization remain outside this integration. Native acceptance currently
covers Linux FreeCAD 1.1.4 and FrameForge 0.2.1.

## Workbench preferences

Open **Edit → Preferences → ForgePDM**:

- **Connection & account:** server URL, remembered username and timeout apply at the next login. Sign in to edit this account/server's workspace folder and description language (Original, English or Portuguese). Workspace changes do not move existing files. Language is loaded at login without opening the browser; browser language selection edits the same saved choice. Reopen Preferences if the account changes while it is open.
- **BOM formatting:** select the starting report view (initially Indented), a saved drawing BOM preset (initially built-in Direct), and number formatting. These defaults apply to newly opened reports/new tables. Existing drawing tables keep their stored layout, number format and language. Missing/invalid preferred presets fall back visibly to built-in Direct; use Drawing BOM to save layouts.
- **Publication:** automatic drawing PDFs default on for newly registered native documents. The document's **Automatic Drawing PDFs** command overrides this choice. Existing documents and revision copies retain their previous setting; checkout does not generate PDFs. PDF validation and atomic publication still apply.
- **3D previews:** retain the existing optional web-preview generation setting.

Preferences are local to this FreeCAD installation. Passwords and bearer tokens are never stored in them. Language selects descriptions, not interface translation; missing translations retain the original text. Saved drawing tables change language only through an explicit update.
