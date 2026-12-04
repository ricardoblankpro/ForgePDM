# TechDraw tables and PDF publication

Drawings belong to managed CAD snapshots. A table update changes local CAD;
PDF publication can be a separate operation against an uploaded source, or run
automatically with CAD Upload / Check In when enabled for that document.

## Insert or update a BOM table

1. Open the assembly's managed Working copy and use **Check Out / Renew**.
2. Create a TechDraw page/template, then choose **ForgePDM → BOM and publishing
   → Drawing BOM…**.
3. Select the page and a new/existing table. Choose Direct, Indented or Flattened
   from **BOM view**. Rows use the [stored report](bom.md), not unsaved CAD edits.
4. Configure the table, preview, then accept. Save/upload/check in explicitly
   when ready. This command does not synchronize the server BOM.

The title is editable up to 300 characters. Optional `{item_number}` and
`{revision_label}` placeholders follow the report on explicit Update. Leave the
title blank to hide it. No footer is generated. Existing saved tables keep
previous contents until explicitly updated.

The built-in Direct layout starts with **Sort by → Item number**, ascending.
A preferred saved layout supplies its own view/sort/settings for new tables;
choose it in [Workbench preferences](freecad.md#workbench-preferences). Choose
BOM position, Description / Material, Quantity / root, Unit mass or Mass / root,
and ascending/descending order. Quantities and masses sort numerically; unknown
values stay last. Text sorting ignores case/accents and compares embedded numbers
naturally (P2 before P10). Equal values retain their stored BOM order.

Indented tables sort siblings while keeping children with their parent. Sorting
does not renumber BOM positions or change quantities, source evidence or notes.
Choose **Stored BOM order** to keep the report's original ordering. Older tables
and layouts without a sort setting retain that order until explicitly changed.

Configure columns, headings, column order, widths, alignment and font size. Default
columns are position, item, revision, Qty / root and Description / Material.
Optional columns include quantity per parent, material, type, lifecycle,
unit/extended mass and custom text. Frame members use the same managed P-revision
description as ordinary parts: assigned material text or the reviewed manual
description. Section, size, finished length and cuts are separate optional frame
columns. When frame publication changes mapped part numbers, review **BOM / Mass →
Update from CAD** before updating the drawing table. A frozen table continues to
show its older part numbers/descriptions until those explicit updates are accepted.
Mass can use kg/g; unknown and estimated values keep their markers. The font
family is currently fixed.

Activate the ForgePDM Workbench, then open **Edit → Preferences → ForgePDM →
BOM formatting** to choose **Decimal places** (0–6) and **Show trailing zeros**.
The default is three decimal places with trailing zeros hidden: frame lengths
1081.7, 1500.0000000000005 and 1121.2000000000005 display as 1081.7, 1500 and
1121.2. Two decimal places with trailing zeros enabled display 1081.70, 1500.00
and 1121.20. The page includes a live example.

This shared format covers supported numeric columns: lengths, quantities, mass
(after unit conversion) and plain numeric cut angles. Positions, item numbers,
revisions, custom text and annotated angle text remain unchanged. Rounding affects
display only; source precision, numeric sorting and BOM quantities remain intact.

New tables use the Workbench preference. Existing tables retain their saved format
when reopened, shared or exported. To adopt the current preference, select the
table, open **Drawing BOM**, choose **Use Workbench formatting**, preview and accept
the update. The dialog also allows a table-specific decimal/trailing-zero choice.
That choice is frozen in the drawing; changing preferences does not silently
rewrite existing engineering tables.

**Preview / edit custom text** makes custom cells editable; generated cells remain
read-only. Up to 12 columns, 500 rows and 30 local named layouts are supported.
Layouts retain view/title/sort/settings but no row notes. Each drawing embeds its own
layout/report/notes, so another workstation does not need the local preset.

One table must fit one page. X/Y specify its centre in page millimetres. Correct
fit errors by changing widths/font/position. Indented item columns need enough
width for their depth. Flattened generation is blocked by unresolved empty
subassemblies; missing part mass alone does not block it. Sheet splitting,
arbitrary CAD-property columns and stale-publication gates are deferred. Direct
table balloon links are available as described below.

Select a generated table and reopen Drawing BOM to update it. Updates retain
placement, scale/rotation and matching annotations. Direct notes follow exact
revision + stored position; indented notes follow the complete ancestor/position
path; flattened notes follow the exact component revision across renumbering.
Notes do not leak between views. Orphaned entries remain saved for recovery.

The table is a native embedded SVG symbol with frozen report, layout, language,
notes and number formatting. Reopening, recomputing and retrieval do not fetch
new server values. Current new tables use format 8; formats 1–7 remain readable.
Older addons can display the SVG but reject edits they cannot preserve. See
[saved formats](../development/api.md#drawing-table-formats) and
[description languages](localization.md). Embedded SVGs remain viewable offline
without ForgePDM. Active CAD edit mode, changed permissions/lease or stale report
evidence rejects insertion/update.

## Automatic balloons from connected geometry

With a managed Working assembly checked out and a Direct Drawing BOM on the page,
create a balloon with the normal **TechDraw → Insert Balloon Annotation** tool.
After placement finishes, ForgePDM identifies the touched managed component and
fills in its existing **BOM Position**. Moving the arrow to another component
retargets the link; moving only the bubble preserves it. With addon 0.29.4 or later,
changes to component geometry or view configuration also retry existing automatic
links. A unique arrow match and unique frozen BOM entry update without a dialog.

Ordinary orthographic/isometric and projection-group views are supported. The
arrow must touch geometry or be inside its projected solid region, within 0.25 mm
on paper. Overlapping/occluded components and split BOM entries require a chooser;
ForgePDM does not guess which component is intended. Each choice also shows the
frozen BOM description (or item name when absent), using the table's saved language. Multiple compatible tables
require a table choice unless the balloon already has a compatible target.


For FrameForge assembly sources, addon 0.36.1 and later pick only final fabricated
members. Consumed profiles, intermediate trims/cutouts and skeleton sketches are
excluded from picking and attachment evidence. Hidden final members and repeated
links still count; a separate unregistered physical part still requires review.
Old frame attachments that captured modeling inputs may need explicit relinking;
inspection never rewrites their saved evidence or historical publications.
Keep the TechDraw page outside any model assembly/part used as a view source:
putting the page inside its own source creates a circular dependency. After fixing
a failed placement, select the existing balloon and use **Link BOM Balloon… →
Automatic from arrow** to retry; save/upload only when ready.

Unmanaged geometry or a component absent from the frozen BOM cannot be assigned.
Update the table if needed; existing automatic links are retried after the update.
Ambiguous or failed automatic refreshes show **?** and require **Check BOM Balloons…**
or **Link BOM Balloon… → Automatic from arrow** to resolve the remaining choices.
Unattended refresh does not open a chooser or guess among overlapping parts.
Without a valid session, permission and owned live checkout, automatic CAD
changes are withheld; log in and retry explicitly.

Undo the automatic linking transaction separately from the native placement/drag.
Undo/redo does not immediately rerun detection. Reopening a drawing does not adopt
old balloons. Upload / Check In and the assembly graph commands retry existing
automatic links before saving a new publication source, including when the observer
was unavailable. Explicit manual links and literal balloons remain unchanged.
New automatic attachments use table format 7 (or retain numeric-format table
format 8) and retain frozen geometry and view
evidence; unresolved attachments still block ForgePDM PDF rendering.
Save/upload explicitly. Section, detail, broken and perspective views use manual
linking below. CAD-derived engineering BOM changes remain separately reviewed.

Addon 0.26.0 and later use stable geometry evidence so insignificant numeric and
kernel bookkeeping differences after save/retrieval do not invalidate new links.
Real geometry, placement, view, arrow or revision changes are checked against the
current arrow and frozen BOM. Supported older automatic links can receive current
evidence through an authorized, unambiguous retry; unknown profiles require explicit
review. Inspection, opening a drawing and PDF validation never reset a link's baseline.
Already-frozen upload/check-in recovery retains its original source and PDFs. Older
addons reject edits to format-7/8 tables; upgrade before editing these drawings.

## Find balloons that need repair

Choose **ForgePDM → BOM and publishing → Check BOM Balloons…** with a drawing
open. A **BOM balloon problems** panel lists the adopted balloons that fail the
same checks used before PDF publication. With an authorized editable working copy,
the command first repairs existing automatic links that have a unique arrow/BOM
match. **Recheck** also runs that repair before refreshing the list. Only the
remaining unresolved cases need your attention; ambiguous overlaps explain that
you must choose the intended component. This preparation changes local balloon
bindings without saving or uploading the document. Numbered red rings mark their bubbles
on the active page; the red numbers match the panel rows, not BOM Positions.

Click a row to select and locate that balloon. The panel explains changes such
as a different view scale, moved arrow, changed component geometry or missing
table. **Link selected…** opens the existing linking workflow for that exact
balloon. A login and an owned Working-copy checkout are still required to repair
links. Offline and read-only drawings retain inspection without repair. Raw
diagnostics and PDF validation remain read-only; invalid frozen links are not hidden.

The list refreshes after edits and relinking. Obtaining a verified editable checkout
also queues existing automatic links, including drawings opened before checkout.
Use the page selector for another page. Close the panel to remove the temporary
markers. Markers follow page pan/zoom, do not change saved colors, text or bindings,
and are excluded from PDFs. Unlinked literal balloons are not flagged or adopted.

## Link a balloon to a BOM entry

1. Check out the assembly's managed Working copy. Create and position a native
   TechDraw balloon using the TechDraw workbench.
2. Select that balloon and choose **ForgePDM → BOM and publishing → Link BOM
   Balloon…**, then **Manual entry** when prompted. You can also choose a balloon within the dialog.
3. Choose the page, balloon and a **Direct** ForgePDM table on that page. Select
   the intended entry using its BOM Position, item number, revision and description.
4. Accept to replace the balloon text/expression with the frozen **BOM Position**.
   Save and upload explicitly when ready.

Leader placement, arrow and bubble style are retained. Several balloons can link
to one entry; repeated components at different positions are separate entries.
The link survives sorting, language changes, save/reopen and offline display.
Sorting never assigns new sequential drawing numbers. Existing literal balloons
stay unlinked until explicitly adopted.

An explicit Drawing BOM update changes its linked balloon text in the same undo
transaction. Missing, renumbered or replaced revisions and changed duplicate-entry
sets display **?** and an **Unresolved** property. The editor previews affected
balloons and the update warns you. Use **Link BOM Balloon…** again to explicitly
select the correct current entry. Returning an old entry does not automatically
repair an unresolved link. A deleted table leaves an orphan link; relink it to a
valid table or delete the unwanted balloon.

ForgePDM blocks new PDF rendering when an adopted balloon on a selected page has
an invalid/orphan link or inconsistent expression/text in the uploaded snapshot.
Correct the links and save/upload before retrying publication. Regular TechDraw
exports remain native. Previously published PDFs and recovery of already-frozen
publication bundles are unchanged.

Both workflows support Direct tables. Indented and Flattened balloon links,
automatic bubble placement and physical leader reattachment are deferred. Native metadata provides entry continuity, not individual
physical-instance tracking between identical components.

## Embedded pages and templates

Managed native snapshots retain supported TechDraw pages and their embedded
resources. Template fields are frozen into self-contained copies; a missing
original template path does not justify substituting newer engineering data.
External resources and unsupported SVG references are rejected rather than
silently reconstructed from arbitrary paths. Use managed retrieval to restore
an exact drawing configuration.

Native TechDraw welding symbols are supported with addon 0.29.3 or later. Their
`SymbolIncluded` SVGs must be present and self-contained in the saved FCStd file;
ForgePDM validates those embedded bytes rather than requiring the original
`SymbolFile` paths on another machine. Welding text, leaders and symbol settings
remain native FreeCAD data. Managed retrieval creates rendering copies beside the
reconstructed FCStd file from those exact embedded bytes; it never substitutes
an original SVG that has changed since upload. Missing or unsupported embedded symbols block upload;
unrelated external file properties remain unsupported.

## Publish PDFs automatically with CAD

New native CAD registrations inherit **Edit → Preferences → ForgePDM → Publication →
Publish drawing PDFs by default for newly registered documents** (initially on).
Existing documents without the saved option remain off, and revision copies retain
their prior choice. Changing this global preference never retrofits existing models;
checkout alone does not generate PDFs.

On a managed Working document with your checkout, choose **ForgePDM → BOM and
publishing → Automatic Drawing PDFs…** and enable **Publish all TechDraw pages
with Upload / Check In**. This option is saved in the document and is off when
absent. Save the document to retain a changed option; Upload and Check In save it
as part of their normal workflow. No further PDF confirmation is shown on each
operation. Disable it through the same command to return to CAD-only publication.

All TechDraw pages are rendered from a frozen copy of the saved native snapshot
and its exact uploaded component pins. Upload stores CAD and PDFs together and
retains checkout. Check In stores the complete set and releases checkout only
when that transaction succeeds. Documents without pages continue normally.
Existing manual publication remains available. Automatic publication requires
backend 0.4.0 or later; unsupported servers produce an error instead of silently
omitting PDFs.

Drawing calculations and linked-balloon validation must succeed before the CAD
snapshot is published. Correct a drawing/export error and retry while retaining
your checkout. If a response is lost after transfer, retry the **same command**:
its durable journal recovers the original frozen CAD/PDF set without duplicates,
even if newer local edits exist. Those edits remain local and need a subsequent
operation. Resolve a pending Upload through Upload and a pending Check In through
Check In before switching commands. Keep journals with workspace backups.

Assembly graph commands apply the option to each document actually published,
using child-first exact pins. Completed children remain published if a later step
fails, following the existing graph workflow. Unchanged children are not backfilled.
The existing limits apply: one PDF per page, 1–32 pages, 25 MiB per PDF and 100 MiB
of PDFs per operation. Automatic publication does not update frozen BOM tables
or synchronize the engineering BOM.

## Publish PDFs

### Manual publication

Save and upload the intended source snapshot first. With an owned Working
checkout, choose **Publish Drawing PDFs…**, select pages and review the exact
uploaded source. Export happens from verified isolated copies. Original
engineering documents, selection and checkout are preserved; publication does
not automatically check in or synchronize the BOM.

ForgePDM saves wait for drawing calculations and recompute dimensions changed by
their completion before freezing the upload. If calculations remain pending,
the save/upload stops with an error; resolve the drawing updates and retry.
Background mass refresh leaves unchanged materials and geometry clean.

The web **Drawings** tab lists publications for the selected revision, supports
PDF preview/download and warns when a newer native snapshot exists. Later
uploads do not rewrite previous PDFs. Released revisions keep their original
publications; a new revision has a separate list. Explicitly update the intended
BOM table before publishing: no automatic stale-table gate is implemented.

For direct native TechDraw export on FreeCAD 26.3, see the
[drawing-tab workaround](troubleshooting.md#freecad-263-drawing-export).

After a timeout, retry publication to recover the original frozen bundle rather
than rendering newer local edits into an old operation. Keep journals with
workspace backups. A publication supports 1–32 pages, at most 25 MiB per PDF and
100 MiB total. Combined PDFs and server rendering remain deferred. Source
associations attest to the client's verified rendering input, not a server-side
regeneration of CAD geometry.
