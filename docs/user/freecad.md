# FreeCAD workflow

[Install the Workbench, log in and set a workspace](install.md) before starting.
An **item** has a permanent number such as `P000001`. A **revision** is a
version of the design, such as A or B. Each upload saves a **snapshot** of
that revision. A **checkout** gives one person temporary editing rights.

For controlled projects, use **ForgePDM → Engineering Changes** to plan
[requests, orders and release](changes.md). **Create Next Revision** asks
for the authorized order. Complete final review and **Release ECO** in the web workspace.

## Toolbar shortcuts

Click the main icon for the usual action. Open its arrow for related actions.
Choosing a dropdown entry leaves the main action unchanged.

| Group | Main buttons | Arrow shortcuts |
|---|---|---|
| Session | **Log In** becomes **Account** when connected. Hover for the user and server. | Set Workspace, Log Out |
| Documents | **Open from ForgePDM…**, **Check Out** | Check Out offers cancellation for the current revision or the assembly. |
| Publication | **Register…** for a new document, **Upload** to keep editing, **Check In** to finish | On an assembly, use the respective arrows for **Upload All…** or **Check In All…**. Review the affected components before continuing. |
| Engineering | **Update from Server…**, **Manage Component…**, **BOM / Mass…**, **Assign Material…** or **Set Description…** | Update offers status refresh, recompute and saved component updates. BOM groups drawing tables, balloon checks and PDF commands. |

**Refresh PDM Status** leaves working files alone. **Update from Server…**
reviews the available server content. A recent server status can disable
editing on a released or obsolete revision. If publication stopped, check the
Upload and Check In tooltips for the command to [resume](#recover-an-interrupted-publication).

Right-click the active managed document in the tree for document commands,
or a managed link in that assembly for component management. The full
ForgePDM menu remains available, including drawing commands for parts.

## Create, edit and publish CAD

1. **Save a model.** Create a part in FreeCAD and save it as an FCStd file.
2. **Register it.** Choose **Create / Upload…**, select **part** and choose
   a project you can edit. ForgePDM opens a managed working copy at revision A
   and gives you an eight-hour checkout. Administrators can omit the project.
3. **Publish edits.** Save locally as you work. Use **Create / Upload…** again
   to publish a snapshot and keep editing. Choose **Check In Current Revision**
   when finished. It saves, publishes and releases your checkout on success.
4. **Verify the result.** Close the saved model, choose **Open from ForgePDM…**,
   search for the item number and open revision A. To keep editing a Working
   revision, choose **ForgePDM → Documents → Check Out**.

### Release a design and start revision B

Choose **Release Current Revision** when the checked-in design is ready to
freeze. Released revisions are immutable. For assemblies, first release each
direct component and [review the BOM](bom.md#review-changes-from-cad).

To make a change, open the latest Released revision with no unsaved edits.
Choose **Create Next Revision**, enter a change note and edit the new Working
copy. The original revision remains available. To use part B in an assembly,
[adopt the new revision explicitly](#managed-editing-component-updates-and-cancellation).

## Choose the right action

| What you want to do | Action |
|---|---|
| Open a revision for everyday work | **Open from ForgePDM… → Open** |
| Copy a managed assembly to a new number | [Save As… in the web workspace](save-as.md), then **Open from ForgePDM…** |
| Edit an existing item | Open the revision, then choose **ForgePDM → Documents → Check Out** |
| Register new native CAD or publish edits while continuing work | **Create / Upload…** (called Upload in this guide); checkout is retained |
| Finish editing and release checkout | **Check In Current Revision** (Check In) |
| Publish changed dependencies with an assembly | **Upload All…** or **Check In All…** |
| Review saved child edits in a parent | Return to the assembly and recompute |
| Update engineering quantities | **BOM / Mass… → Update from CAD**, after CAD publication |
| Abandon unpublished work | From **ForgePDM → Documents**, choose **Cancel Check Out…** for the active revision or **Cancel Check Out All…** for the active assembly |

When [automatic PDFs](drawings.md#publish-pdfs-automatically-with-cad) are
enabled, the server commits the CAD and all drawing pages together. See
[automatic BOM updates](bom.md#automatic-updates-on-publication) for assemblies.

### Recover an interrupted publication

Retry the same command with the same
workspace. ForgePDM recovers the original operation and preserves newer edits.
If **Upload All…** stopped, run **Upload All…** again before **Check In All…**.
Use **Resume saved upload** for the original files. When only the assembly
remains and its upload has not been sent, **Review current files** archives
the unsent step, retains completed component uploads and starts a new review.
Use this after correcting a drawing or changing automatic PDF settings.
Once a publication request exists, recover it with the original command.
Check for an existing item and checkout before registering again. Preserve
[operation journals](../operations/server.md#recovery) with the workspace.

## Browse and choose a workspace

In **Open from ForgePDM…**, search by number or description. Filter by part
(P), assembly (A) or standard/purchased part (S). Choose a revision, then
**Open** or **Insert into Assembly**. Closing the dock hides the browser.

- **All Items** searches the authorized catalog.
- **Recent Items** retains up to 30 exact successfully opened snapshots.
- **Favorites** retains up to 100 local item bookmarks and resolves current access.
- **My Checkouts** shows your server leases, including expired leases.

Shortcuts belong to the profile, server and account. **Clear Recent** clears
local history. Inaccessible bookmarks stay hidden until access returns.

After restarting FreeCAD, log in and choose **Open from ForgePDM…** to
restore the browser. Its docking position is saved in the profile.

Use **Session → Set Workspace…** to choose a local folder per server and
account. Use one FreeCAD process per workspace. When upgrading from before
0.38.0, start with an empty folder and retain the old workspace for recovery.
Each revision has one working file at `working/<revision-uuid>/model.FCStd`.
Keep the entire workspace together, including `configurations/` and `.forgepdm/`.

## Tree descriptions

The **Description** column and new BOM reports use your selected
[description language](localization.md). Hover to read the full text.
Embedded Fasteners use their exact associated S revision. Check the association
if a changed or unrecognized fastener has no managed description.

## Snapshot previews

**Uploaded CAD** shows an isometric preview of one upload. **Open** uses the
selected revision. You can open CAD even if its preview is missing.

Upload and Check In capture a 384 px square image from the 3D view. Capture
can skip files over 256 MiB, missing views or links with unpublished edits.
If Check In reports a pending preview, retry Check In while the operation is
current. Upload has no separate preview retry. See [3D inspection](web-3d.md)
for interactive previews.

## Managed editing, component updates and cancellation

**Open** resolves the latest upload of each recorded component revision and
retains your checked-out working files. A repeated occurrence points to the same
local component document. If your checkout exists and its local file is missing,
the browser offers explicit recovery from the latest upload. An unpublished edit
can only be recovered from the workspace where it was made or from a backup.

If a reference changes during publication, keep the assembly and components
open. Save and publish changed components before retrying the parent.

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

1. Save a new assembly and register it with **Create / Upload… → assembly**,
   or check out an existing Working assembly.
2. With that assembly active, select a part (P) or assembly (A) and its revision
   in the browser. Click **Insert into Assembly**. If prompted, choose the
   root object to insert.
3. Position the occurrence, save and upload the assembly, then
   [update the BOM](bom.md#review-changes-from-cad).

Subassemblies insert as rigid units including supported Fasteners objects outside
the source Assembly container. Source fasteners and their attachments stay where
they are. The selected occurrence starts at the destination origin; position it
or add native Assembly joints. Each click inserts one occurrence, undoable as one
transaction. Generated representation objects are implementation details; edit the
occurrence rather than its member links.
Version 1 representations require addon 0.27.0 or later. Version 2 requires 0.28.0 or later.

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

Hover over **PDM status** for lifecycle, checkout owner, local expiry time and
the next action. Unsaved edits and saved changes awaiting publication appear
separately. Embedded Fasteners use the containing document’s editing status.

**Refresh PDM Status** requests a server check. When offline, local edits remain
visible but checkout and update availability are unconfirmed. Older servers
before 0.4.1 cannot report read-only access. See [status diagnostics](../development/api.md#native-tree-status-diagnostics).

## FrameForge frames and fabricated members

Use the dedicated [FrameForge guide](frameforge.md) for frame preparation, hollow
custom sections, A-master/P-member publication, identical-member grouping,
materials, drawings and recovery. Keep parametric modeling in the A master;
member P snapshots represent published finished geometry.

## Workbench preferences

Open **Edit → Preferences → ForgePDM**.

| Section | What to set |
|---|---|
| Connection & account | URL, username and timeout for the next login. Sign in to change workspace and description language. Changing folders leaves existing files in place. |
| BOM formatting | Initial report view (Indented), drawing preset (Direct) and number format. Existing tables keep their settings. Missing presets fall back to Direct. |
| Publication | Defaults for new documents. Automatic drawing PDFs start on and automatic assembly BOM updates start off. Revision copies inherit their own settings. |
| 3D previews | Enable or disable [interactive previews](web-3d.md) for future publications. |
