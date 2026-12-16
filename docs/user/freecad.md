# FreeCAD workflow

Use the ForgePDM Workbench to operate on managed documents. The server owns PDM
identity, permissions, revision pins and lifecycle. Display labels are not IDs.

## Choose the right action

| What you want to do | Action |
|---|---|
| Open a revision for everyday work | **Open from ForgePDM… → Open** |
| Edit an existing item | Open the revision, then choose **ForgePDM → Documents → Check Out** |
| Register new native CAD or publish edits while continuing work | **Create / Upload…** (called Upload in this guide); checkout is retained |
| Finish editing and release checkout | **Check In Current Revision** (Check In) |
| Publish changed dependencies with an assembly | **Upload All…** or **Check In All…** |
| Review saved child edits in a parent | Return to the assembly and recompute |
| Update engineering quantities | **BOM / Mass… → Update from CAD**, after CAD publication |
| Abandon unpublished work | From **ForgePDM → Documents**, choose **Cancel Check Out…** for the active revision or **Cancel Check Out All…** for the active assembly |

For a first item: log in, set the workspace, save your model, use Create / Upload,
then edit/save and Upload or Check In. For drawings, review the document's
[automatic PDF setting](drawings.md#publish-pdfs-automatically-with-cad).

## Browse and choose a workspace

**Open from ForgePDM…** opens a persistent dockable/floating browser. Search by
item number or description and filter P/A/S items. Select the intended revision,
then choose **Open** or **Insert into Assembly**. **Uploaded CAD** selects the
preview. Use the dock's close control to hide the browser.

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
Choose a fresh local folder when first using addon 0.38.0. Each revision has one
file at `working/<revision-uuid>/model.FCStd`. A workspace belongs to one server
and account and can be used by one FreeCAD process at a time. Older workspace
folders can be retained for recovery. Exact configurations live separately
under `configurations/`. Keep the whole workspace together when backing it up.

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

1. Save the FreeCAD document. **Create / Upload…** registers a new
   P/A item in an editable project and prepares a managed working copy. An admin
   may create a projectless item. New items start at Working revision A with an
   eight-hour checkout owned by their creator.
2. Upload managed components before their parent. The parent captures exact
   revision/dataset/file/object references; save/upload component changes first.
3. Use **Check Out** on an existing Working revision. ForgePDM checks the current
   upload and reuses the cached file when available. Renewing your own checkout
   keeps the same open document, its saved bytes and any unsaved edits.
4. Edit and save. **Upload** publishes a native snapshot and keeps the checkout.
   **Check In Current Revision** saves and atomically publishes the native file, dependency
   manifest and evidence, then releases the checkout. When [automatic drawing
   PDFs](drawings.md#publish-pdfs-automatically-with-cad) are enabled, CAD and all
   pages are stored together before checkout is released. Check In does not prompt
   for a change note. An omitted note preserves the revision note. For assemblies,
   see [BOM updates on publication](bom.md#automatic-updates-on-publication).
5. **Release Current Revision** makes a checked-in Working revision immutable. An assembly's
   direct components must already be Released.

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

**Open** resolves the latest upload of each recorded component revision and
retains your checked-out working files. A repeated occurrence points to the same
local component document. If your checkout exists and its local file is missing,
the browser offers explicit recovery from the latest upload. An unpublished edit
can only be recovered from the workspace where it was made or from a backup.

**Editing a component.** Open the component, check it out, edit it and return
to the assembly. FreeCAD recomputes links against that same document, so you can
see a geometry change before checking in the part. Saving writes locally.
Publishing the parent records exact component uploads.

**New uploads and revisions.** Switching tabs operates on local geometry.
Opening a working assembly or choosing **Update from Server…** checks for new
uploads of the revisions it already uses. A clean component refreshes at its
existing path. Conflicting saved or unsaved edits in that component or an open
parent stop the refresh. A new engineering revision, such as B after A, needs
explicit replacement through **Manage Component…**. Changed subassembly members
or invalid joint geometry may require **Reconcile Component Representation…** or
manual joint repair before publication.

**Upload All…** and **Check In All…** review the active assembly and its nested
CAD dependencies in child-first order. Review the proposed publications and any
checkouts to acquire. A required component checked out by another user blocks
publication. Upload All keeps your checkouts. Check In All also releases your
unchanged checkouts without creating extra uploads. A single-document Upload or
Check In offers the assembly-wide action when components need publication.
FrameForge member choices still use the frame publication review.

If a parent fails after a child succeeds, retry the same command. ForgePDM
resumes its journal with the frozen inputs and completed child uploads. Each
published assembly records exact dependency pins. Review the engineering BOM
separately through **BOM / Mass…**.

**Cancel Check Out…** restores a revision's latest uploaded geometry at its
working path and releases the reviewed lease. **Cancel Check Out All…** applies
this to your checkouts across the selected assembly. Review the affected
documents before confirming. Recovery copies live under `.forgepdm/recovery/`.
A revision needs an uploaded baseline for restoration. Earlier uploads remain
available. An assembly can still display newer working components after its own
edits are discarded.

## Insert components from the browser

Activate the destination assembly, then choose a P or A item and revision in the
ForgePDM browser and click **Insert into Assembly**. The destination
must be a managed Working copy with your live checkout. Parts with several root
objects prompt for the object to insert.

Subassemblies insert as rigid units including supported Fasteners objects outside
the source Assembly container. Source fasteners and their attachments stay where
they are. The selected occurrence starts at the destination origin; position it
or add native Assembly joints. Each click inserts one occurrence, undoable as one
transaction. Generated representation objects are implementation details; edit the
occurrence rather than its member links. Use addon 0.27.0 or later for version-1 representations. Files updated to version 2 require addon 0.28.0 or later.

Insertion links the selected revision from the destination working cache.
Later edits to that component are visible when the assembly recomputes. Save/upload the destination explicitly and
review its engineering BOM separately; the parent counts one subassembly occurrence,
while its fasteners remain in the subassembly BOM.

## Assembly support and tree display

Supported managed graphs include whole-object external `App::Link` references
and the bounded native `Assembly::AssemblyLink` adapter. Repeated occurrences and
native subassemblies retain their own pins. Standard joints are constraints and
do not count as BOM components. See [BOM review](bom.md#review-changes-from-cad)
for native linear link arrays. Other array types, arbitrary proxies, general
subelement links and direct cross-document expressions require separate adapters.
See [components](components.md) for the Fasteners association adapter.

### Share dimensions through a VarSet

Save a native VarSet in an existing managed part. Use **Make link** in each
dependent document to link to the whole VarSet, then refer to that local link
in expressions, such as `DesignInputs.FrameSpan - 120 mm`. ForgePDM pins the
VarSet owner's revision and uploaded CAD file. It omits the parameter link from
BOM quantities and occurrence numbering.

Keep dependencies one-way. For example, the plate can own the dimensions while
the tube and assembly read them. After editing the VarSet, use
[Recompute Assembly](#recompute-an-assembly) to see the updated geometry.
**Upload All…** and **Check In All…** recompute and publish in dependency order.
If publishing individually, upload the VarSet owner before its dependent parts.
ForgePDM requires a saved, published owner snapshot.

### Recompute an assembly

Choose **ForgePDM → Components → Recompute Assembly** from an open managed
assembly or any open document it uses. If several open assemblies use the active
part, ForgePDM asks which assembly to recompute. It uses your current edits and
recomputes dependencies before their parents, with each document active during
its own recompute. It returns to your original tab. The command works offline.
Save the changes when you want to keep them.

Use this command after changing a shared dimension in an assembly with FrameForge
members. It rebuilds the FrameForge features in their owning document, including
when a native recompute from another tab left incorrect geometry. **Upload All…**
and **Check In All…** also recompute before reviewing a new publication.

### Component labels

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

Use the dedicated [FrameForge guide](frameforge.md) for frame preparation, hollow
custom sections, A-master/P-member publication, identical-member grouping,
materials, drawings and recovery. Keep parametric modeling in the A master;
member P snapshots represent published finished geometry.

## Workbench preferences

Open **Edit → Preferences → ForgePDM**:

- **Connection & account:** server URL, remembered username and timeout apply at the next login. Sign in to edit this account/server's workspace folder and description language (Original, English or Portuguese). Workspace changes do not move existing files. Language is loaded at login without opening the browser; browser language selection edits the same saved choice. Reopen Preferences if the account changes while it is open.
- **BOM formatting:** select the starting report view (initially Indented), a saved drawing BOM preset (initially built-in Direct), and number formatting. These defaults apply to newly opened reports/new tables. Existing drawing tables keep their stored layout, number format and language. Missing/invalid preferred presets fall back visibly to built-in Direct; use Drawing BOM to save layouts.
- **Publication:** optionally enable automatic [BOM updates](bom.md#automatic-updates-on-publication) for newly registered assemblies. Automatic drawing PDFs default on for newly registered native documents. The document's **Automatic Drawing PDFs** command overrides this choice. Existing documents and revision copies retain their previous setting; checkout does not generate PDFs. PDF validation and atomic publication still apply.
- **3D previews:** enable or disable interactive previews for future Upload / Check In operations. See [web 3D inspection](web-3d.md); existing snapshots are not backfilled.

Preferences are local to this FreeCAD installation. Passwords and bearer tokens are never stored in them. Language selects descriptions, not interface translation; missing translations retain the original text. Saved drawing tables change language only through an explicit update.
