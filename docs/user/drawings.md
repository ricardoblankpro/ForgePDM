# TechDraw tables and PDF publication

Start with the [engineering BOM](bom.md). Check its quantities and positions,
then update the drawing table, check balloons and publish the PDF. **A saved
table stays frozen until you update it**, even when automatic BOM updates are on.

- [Create or update a table](#insert-or-update-a-bom-table)
- [Attach balloons](#automatic-balloons-from-connected-geometry) or [repair links](#find-balloons-that-need-repair)
- [Publish all pages with CAD](#publish-pdfs-automatically-with-cad) or [choose pages manually](#manual-publication)

## Insert or update a BOM table

1. Open the managed Working assembly and choose **Check Out**.
2. Create a TechDraw page with a template. Keep the page outside the assembly
   or part used as a view source to prevent circular references.
3. Choose **ForgePDM → BOM and publishing → Drawing BOM…**. Select the page
   and a new or existing table. Under **BOM view**, choose Direct, Indented or
   Flattened. Use Direct for linked balloons.
4. Preview and accept the layout. Save and publish when ready. Rows come from
   the stored report. To include local edits, publish the CAD and review the
   [engineering BOM](bom.md#review-changes-from-cad) first.

Exit CAD edit mode before updating. If the report, permissions or checkout
change, resolve the conflict and reopen the editor.

### Layout and sorting

| Setting | How it works |
|---|---|
| Title | Up to 300 characters. Use `{item_number}` and `{revision_label}` to follow updates. Leave blank to hide. |
| Size | Each table must fit one page, up to 12 columns and 500 rows. X/Y locate its centre in page millimetres. Adjust widths, alignment, position and font size to fit. Allow space for indentation. |
| Columns | Defaults are position, item, revision, Qty / root and Description / Material. Add quantity per parent, material, type, lifecycle, mass in kg or g, or custom text. |
| Frame members | Managed P descriptions use assigned material text or a manual description. Section, size, finished length and cuts are separate columns. [Review changed part numbers](frameforge.md#bom-drawings-and-assemblies) before updating. |
| Notes | **Preview / edit custom text** edits custom cells. Generated cells are read-only. |
| Presets | Save up to 30 local layouts with view, title, sort and settings. Notes belong to the drawing. Select a default in [Workbench preferences](freecad.md#workbench-preferences). |

The built-in Direct layout sorts by ascending **Item number**. Other sort keys
include BOM position, Description / Material, Quantity / root, Unit mass and
Mass / root. Choose ascending, descending or **Stored BOM order**. Legacy layouts
without sort settings keep stored order.

Text sorting ignores case and accents and places P2 before P10. Numeric sorting
uses full precision and puts unknown values last. Ties retain stored order.
Indented views sort siblings together. Sorting preserves positions and notes.
Resolve empty subassemblies before flattening. Missing mass alone is allowed.

### Numeric display

Under **Edit → Preferences → ForgePDM → BOM formatting**, choose 0–6 decimal
places and whether to show trailing zeros. New tables default to three places
with trailing zeros hidden. For example, 1081.7 displays as 1081.70 with two
places and zeros enabled.

Rounding applies to lengths, quantities, converted masses and numeric cut angles.
It preserves source precision, identifiers, annotations and estimated or unknown
mass markers. Existing tables keep their format. Choose **Use Workbench
formatting** or set a table-specific format, preview and accept.

### What an update preserves

Select the table and reopen **Drawing BOM…**. Updates preserve placement, scale
and rotation. Direct notes follow revision and stored position. Indented notes
follow the full ancestor and position path. Flattened notes follow the exact
component revision across renumbering. Views keep separate notes, including
orphaned entries for recovery.

The drawing embeds a native SVG and its report, layout, language, notes and
formatting. It displays offline without ForgePDM or local presets. Current
tables use format 8. Formats 1–7 remain readable. Older addons reject edits
they cannot preserve. See [saved formats](../development/api.md#drawing-table-formats)
and [description languages](localization.md).

## Automatic balloons from connected geometry

With a managed Working assembly checked out and a Direct Drawing BOM on the page,
create a balloon with the normal **TechDraw → Insert Balloon Annotation** tool.
After placement finishes, ForgePDM identifies the touched managed component and
fills in its existing **BOM Position**. Moving the arrow to another component
retargets the link. Moving only the bubble preserves it. Geometry or view changes
trigger a new check of automatic links. A unique arrow match and unique frozen BOM entry update without a dialog.

Ordinary orthographic/isometric and projection-group views are supported. The
arrow must touch geometry or be inside its projected solid region, within 0.25 mm
on paper. Overlapping/occluded components and split BOM entries require a chooser.
ForgePDM does not guess which component is intended. Each choice also shows the
frozen BOM description (or item name when absent), using the table's saved language. Multiple compatible tables
require a table choice unless the balloon already has a compatible target.

For FrameForge assemblies, only final fabricated members are eligible.
Consumed profiles, intermediate trims/cutouts and skeleton sketches are
excluded from picking and attachment evidence. Hidden final members and repeated
links still count. A separate unregistered physical part still requires review.
Old frame attachments that captured modeling inputs may need explicit relinking.
Inspection never rewrites their saved evidence or historical publications.

Unmanaged geometry or a component absent from the frozen BOM cannot be assigned.
Update the table if needed. Existing automatic links are retried after the update.
Ambiguous or failed automatic refreshes show **?** and require **Check BOM Balloons…**
or **Link BOM Balloon… → Automatic from arrow** to resolve the remaining choices.
Unattended refresh does not open a chooser or guess among overlapping parts.
Without a valid session, permission and owned live checkout, automatic CAD
changes are withheld. Log in and retry explicitly.

Undo the automatic linking transaction separately from the native placement/drag.
Undo/redo does not immediately rerun detection. Reopening a drawing does not adopt
old balloons. Upload / Check In and the assembly graph commands retry existing
automatic links before saving a new publication source, including when the observer
was unavailable. Explicit manual links and literal balloons remain unchanged.
New automatic attachments use table format 7 (or retain numeric-format table
format 8) and retain frozen geometry and view
evidence. Unresolved attachments still block ForgePDM PDF rendering.
Save/upload explicitly. Section, detail, broken and perspective views use manual
linking below. CAD-derived engineering BOM changes remain separately reviewed.

ForgePDM uses stable geometry evidence so insignificant numeric and
kernel bookkeeping differences after save/retrieval do not invalidate new links.
Real geometry, placement, view, arrow or revision changes are checked against the
current arrow and frozen BOM. Supported older automatic links can receive current
evidence through an authorized, unambiguous retry. Unknown profiles require explicit
review. Inspection, opening a drawing and PDF validation never reset a link's baseline.
Already-frozen upload/check-in recovery retains its original source and PDFs. Older
addons reject edits to format-7/8 tables; upgrade before editing these drawings.

## Find balloons that need repair

Choose **ForgePDM → BOM and publishing → Check BOM Balloons…** with a drawing
open. A **BOM balloon problems** panel lists the adopted balloons that fail the
same checks used before PDF publication. With an authorized editable working copy,
the command first repairs existing automatic links that have a unique arrow/BOM
match. **Recheck** also runs that repair before refreshing the list. Only the
remaining unresolved cases need your attention. Ambiguous overlaps explain that
you must choose the intended component. This preparation changes local balloon
bindings without saving or uploading the document. Numbered red rings mark their bubbles
on the active page; the red numbers match the panel rows, not BOM Positions.

Click a row to select and locate that balloon. The panel explains changes such
as a different view scale, moved arrow, changed component geometry or missing
table. **Link selected…** opens the existing linking workflow for that exact
balloon. A login and an owned Working-copy checkout are still required to repair
links. Offline and read-only drawings retain inspection without repair. Raw
diagnostics and PDF validation remain read-only. Invalid frozen links are not hidden.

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
to one entry. Repeated components at different positions are separate entries.
The link survives sorting, language changes, save/reopen and offline display.
Sorting never assigns new sequential drawing numbers. Existing literal balloons
stay unlinked until explicitly adopted.

An explicit Drawing BOM update changes its linked balloon text in the same undo
transaction. Missing, renumbered or replaced revisions and changed duplicate-entry
sets display **?** and an **Unresolved** property. The editor previews affected
balloons and the update warns you. Use **Link BOM Balloon…** again to explicitly
select the correct current entry. Returning an old entry does not automatically
repair an unresolved link. A deleted table leaves an orphan link. Relink it to a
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
resources. Template fields are frozen into self-contained copies. A missing
original template path does not justify substituting newer engineering data.
External resources and unsupported SVG references are rejected rather than
silently reconstructed from arbitrary paths. Use managed retrieval to restore
an exact drawing configuration.

For native TechDraw welding symbols, the
`SymbolIncluded` SVGs must be present and self-contained in the saved FCStd file.
ForgePDM validates those embedded bytes rather than requiring the original
`SymbolFile` paths on another machine. Welding text, leaders and symbol settings
remain native FreeCAD data. Managed retrieval creates rendering copies beside the
reconstructed FCStd file from those exact embedded bytes; it never substitutes
an original SVG that has changed since upload. Missing or unsupported embedded symbols block upload;
unrelated external file properties remain unsupported.

## Publish PDFs automatically with CAD

New documents inherit **Edit → Preferences → ForgePDM → Publication → Publish
drawing PDFs by default for newly registered documents** (initially on). Revision
copies retain their setting. Older documents without the option default to off.

1. Check out the Working document. Choose **ForgePDM → BOM and publishing →
   Automatic Drawing PDFs…**.
2. Toggle **Publish all TechDraw pages with Upload / Check In** and save.
3. Upload or Check In. ForgePDM renders every page from the saved snapshot
   and its exact component pins without another prompt. Documents without pages
   publish normally. Automatic PDFs require backend 0.4.0 or later.

CAD and PDFs commit together. Upload keeps the checkout. Check In releases it
only on success. Fix drawing calculations or invalid balloon links before retrying
a failed export. [Automatic BOM updates](bom.md#automatic-updates-on-publication)
are a separate setting and never refresh a frozen drawing table.

Assembly-wide commands apply each published document's setting in child-first
order. Completed children remain published if a later step fails. Unchanged
children receive no new PDFs.

## Publish PDFs

### Manual publication

Save and upload the source snapshot. With your Working checkout, choose
**Publish Drawing PDFs…**, select pages and verify the exact uploaded source.
FreeCAD renders from isolated copies, preserving your open documents, selection,
checkout and engineering BOM.

### Publication limits and recovery

Both modes produce one PDF per page, 1–32 pages, up to 25 MiB per PDF and
100 MiB total. FreeCAD renders the files. The server records their source pins.
If drawing calculations remain pending, resolve them before saving and retry.

After a timeout, retry **the same command** before starting another operation.
Keep the workspace journals. Recovery uses the original frozen bundle, leaving
newer edits local for a subsequent publication.

The web **Drawings** tab lists publications for the selected revision, offers
preview and download and flags newer CAD uploads. Earlier PDFs retain their
original contents. Review table freshness yourself before publication.

For direct native TechDraw export on FreeCAD 26.3, see the
[drawing-tab workaround](troubleshooting.md#freecad-263-drawing-export).
