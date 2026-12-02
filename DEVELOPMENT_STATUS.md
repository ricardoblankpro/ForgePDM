# Development status

This is the current handoff. Start with [README](README.md) and
[Contributing](CONTRIBUTING.md). Earlier chronology and dated test counts live in
[history](docs/history/development-log.md); current rules live in the linked guides.

## Delivery

- Addon: **0.37.0**
- Backend package: **0.8.0**
- Database schema: **23**

Versions are independent. The backend/server is AGPL-3.0-or-later and the
Workbench LGPL-2.1-or-later; approved licensing/contact boundaries remain unchanged.
An installable Addon Manager distribution source/publication is still separate.

## Current behavior

- FastAPI/SQLite metadata, separate immutable SHA-256 bytes, bearer sessions,
  project/shared-library permissions, permanent P/A/S/M codes and audit history.
- Exact revisions and managed FreeCAD dependency manifests/workspaces; exclusive
  fenced checkout/check-in, lifecycle and recoverable native revision creation.
- Reviewed en/pt-BR description localization with source history, original fallback,
  Unicode search, local fastener proposals and separate translation approval. Legacy
  originals remain `und` until confirmed. See [languages](docs/user/localization.md).
  Fasteners pt-BR proposals now cover all 99 mapped standards (4 types/23 families),
  62 controlled materials and 37 finishes through a separately versioned local
  vocabulary. Family names do not infer nylon, tip shape or serrations; unknown
  material/finish text is preserved with draft warnings. See
  [terminology and remaining limits](docs/development/references/fastener-pt-BR.md).
- The web translation tab compares original and target descriptions, keeps the editing
  language separate from catalog display, shows saved/unsaved/review/approval states,
  and offers specification/material assistance only when available. Original language
  settings and history are secondary controls. Unsaved session buffers survive
  navigation and conflicts; approvals update the header/catalog immediately.
- One canonical description/translation editor per revision: assigned material or manual P text, manual A, fixed structured S or manual generic S, and revisioned M text. Legacy item text remains available as history. See [ADR-027](docs/decisions/ADR-027-single-revision-description.md).
- Shared S/M catalog, Fasteners association, descriptions, physical material
  snapshots, P/S mass evidence and revision-pinned assembly mass.
- Native tree descriptions follow the browser/BOM language, including exact associated
  Fasteners S revisions. Full-text hover tooltips and local geometry/label fallback
  preserve assembly checkout ownership and unsaved description edits.
- Persistent FreeCAD browser with Recent/Favorites/My Checkouts; web browsing,
  description controls and account/project administration.
- Direct/Indented/Flattened BOM reports shared across clients. CAD-to-BOM changes
  remain explicit reviewed direct replacements; quantities/exact pins are retained.
- Frozen customizable TechDraw BOMs, format-1 direct/format-2 non-direct/format-3 localized/format-4 sorted/format-5 linked/format-6 automatic/format-7 stable-geometry/format-8 numeric-format tables,
  and manual or configured automatic PDF publication pinned to exact native source
  bytes. New drawing
  tables default to item-number sorting; configurable ascending/descending order
  preserves nested subtrees, positions, row notes and frozen source evidence.
- Native TechDraw balloons automatically resolve connected managed component geometry
  for ordinary/projection-group views, with explicit manual fallback, and link to frozen Direct BOM entries using existing
  BOM Positions. Table/balloon updates are atomic; unique arrow matches refresh
  automatically after geometry changes and before new publication sources are saved.
  Ambiguous/missing targets require user review and block new ForgePDM PDF rendering.
  Leader placement/style are preserved.
  See [drawing workflow](docs/user/drawings.md#link-a-balloon-to-a-bom-entry) and
  [ADR-029](docs/decisions/ADR-029-linked-drawing-balloons.md).
- Shared 384px isometric previews for new native uploads/check-ins. Each image is
  an immutable derivative of one exact source file; selected-snapshot images appear
  in FreeCAD and web. Capture preserves view/document state, rejects unsaved linked
  geometry and never backfills existing files automatically. Optional image failure
  does not undo CAD success. See [previews](docs/user/freecad.md#snapshot-previews)
  and [ADR-025](docs/decisions/ADR-025-immutable-isometric-thumbnails.md).
- Online SQLite/blob backups, full hash/FK/schema verification, new-directory
  restore, isolated drills and hourly/daily Linux user timers. Status exposes
  missing/failed/interrupted/stale runs. Known older schema backups remain readable.

## Workbench preferences — 2026-12-02

Addon **0.37.0** adds Connection & account and Publication preference pages,
and extends BOM formatting with default report view and drawing preset selection.
Connection changes apply at the next login. Workspace/language remain scoped by
server and authenticated account; account switches reject stale preference saves.
Language loads before session notifications and refreshes idle display consumers.
New report dialogs default to Indented; new drawing tables use the selected saved
preset, falling back visibly to built-in Direct when unavailable. Existing tables
retain their layout/language until explicitly updated.

Automatic PDF publication defaults on only when registering a new native CAD item.
Existing documents, retrieval and revision copies retain their prior choice; global
changes never retrofit the document property. Backend 0.8.0/schema 23 are unchanged.
Validation: **824 addon tests** pass (ten optional Qt modules skipped), **45 real Qt**
tests and five repository documentation tests pass. Native FreeCAD 1.1.4 checks
exercise preference/account isolation, PDF choice preservation across saved/revision
copies, real PDF export, and actual new-item Upload registration with PDF defaults
both enabled and disabled. Disposable-server publication regression also covers
Upload/Check In, frozen lost-response recovery, PDF failure rollback and assembly
graph publication. See [evidence](docs/validation/workbench-preferences-2026-12-02.json).
Both installed profiles match the validated addon archive. The running GUI reports
0.37.0 and exposes Connection & account, BOM formatting and Publication pages. The
current unsaved drawing, native geometry, placements, labels, frozen table/balloon
metadata, original file bytes and authenticated session were verified unchanged.
Backups of the unsaved/saved document and prior addon profiles are retained under
`var/backups/before-workbench-preferences-2026-12-02`. No production CAD publication,
relink, save, check-in, workspace migration or preference reset was performed.

## Frame balloon picking — 2026-12-02

Addon **0.36.1** excludes consumed FrameForge profiles, intermediate trims/cutouts
and authoring sketches from automatic balloon picking and attachment evidence.
Previously, an arrow touching a published finished member also hit its hidden
modeling inputs and was rejected as unregistered geometry. The picker now uses the
same final-member scope as BOM/preview capture. Hidden finished members and repeated
links remain candidates; genuine unregistered physical obstructions still block
linking. Backend **0.8.0**, schema **23**, pins and historical publications are unchanged.

Validation: **819 addon tests** pass (nine optional Qt modules skipped), with
**nine isolated native checks** covering actual trim/cutout chains, consumed
skeletons, hidden final members, repeated links, ordinary/isometric projection
views, geometric attachment validation, PDF export and retained unmanaged-obstruction
rejection. Five repository documentation tests, links/anchors, lint/format and
addon manifest/archive checks pass.

Addon 0.36.1 is installed in both profiles and loaded in the running GUI. A read-only
check on the reported drawing now resolves the existing arrow to P000024, Direct
BOM Position 1. Its unsaved drawing, saved file bytes, geometry, labels, placements,
object states, frozen table, balloon bindings and authenticated session are retained.
The current unsaved document and prior addon profiles are backed up under
`var/backups/before-frame-balloon-picking-2026-12-02`. No production relink, save,
upload or check-in was performed. Old frame attachments that captured authoring
inputs may need an explicit relink; their saved baseline is never rewritten by
inspection. See [evidence](docs/validation/frame-balloon-picking-2026-12-02.json) and
the [drawing workflow](docs/user/drawings.md#automatic-balloons-from-connected-geometry).

## Identical finished frame members — 2026-12-01

Addon **0.36.0** and backend **0.8.0** add automatic grouping before P-numbering.
New equivalent finished solids share one reviewed P-item/quantity; Keep separate
persists, material choices recalculate proposals, and several matching published
parts require target selection. Existing P-numbers never merge automatically;
P000018/P000020 remain separate. Automatic reuse searches only the current frame.

The native client verifies proper rigid congruence with topology, principal/analytic
axes, symmetric alternatives, bidirectional Booleans and boundary checks at
0.000001 mm. Fabrication lengths within 0.001 mm are compatible only after geometry
verification. Section, exact M revision and captured physical properties must match.
Exact serialized hashes, per-occurrence fabrication and part-to-occurrence transforms
remain distinct evidence. Diverging automatic groups split; unchanged subsets retain
their published identities. If all subsets changed, choose the identity keeper.
Legacy manual groups retain explicit reconciliation.

Capability-gated intents 3/manifests 2 use the existing atomic publication and checkout
transaction. The backend remains CAD-free; intents 1/2, manifests 1, fingerprints and
frozen recovery remain supported. Schema **23** is unchanged. EBOM synchronization and
drawing refresh remain explicit. See [workflow](docs/user/freecad.md#frameforge-frames-and-fabricated-members)
and [ADR-040](docs/decisions/ADR-040-identical-frame-members.md).

Validation: **640 backend**, **817 addon** tests pass (nine optional Qt modules
skipped), **eight real Qt** mapping tests and **23 Node** tests pass. Isolated native
FreeCAD/FrameForge HTTP acceptance covers grouped numbering, material regrouping,
Keep separate, multiple targets, cancellation, splitting, lost-response replay,
quantity/mass, revision copies, historical retrieval, rigid insertion, balloons and
PDF publication. Native negatives reject reflection-only matches, changed machining,
a 0.000005 mm intentional length change, invalid solids and failed Booleans. The
1000-solid candidate filter completes in approximately **1.8 seconds**, leaving one
alignment candidate. Unsupported/uncertain comparisons remain separate; symmetric
frame searches and large Qt reviews can be slower.

Both installed profiles match the validated archive; backend 0.8.0/schema 23 and the
running GUI addon 0.36.0 expose the grouping capability. A read-only installed check
confirms P000018/P000020 equivalence while retaining both existing identities. Seven
open documents retain exact bytes, object states, labels and modified flags. All
**50 original tables** and **501 unique blob hashes** are unchanged; SQLite integrity
and foreign keys pass. Original profiles, document copies and a verified matched
server backup are retained under `var/backups/before-frame-member-grouping-2026-12-01`.
No production CAD publication, P-item consolidation, EBOM update or drawing refresh
was performed. See [dated evidence](docs/validation/frame-member-grouping-2026-12-01.json).

## Frame publication UX — 2026-12-01

Addon **0.35.0**, backend **0.7.0**, schema **23** preserve the existing frame
master/member P-item integration. A pure planner and batch preflight reuse exact
unchanged member snapshots automatically. Routine Upload/Check In reviews only
member/membership changes or attention states; explicit Synchronize always opens
the consolidated review. Changed-row/status filters, bulk compatible actions and
material choices, expandable evidence, formatted lengths and action-specific
buttons replace per-member checkout prompts.

Version-2 publication acquires missing member checkouts inside the existing
transaction and rolls them back on failure. Receipts enroll retained leases;
unchanged Check In releases those exact tokens without new member datasets.
Renewed/replaced retained leases require reconciliation. Legacy version-1 models,
fingerprints and replay remain unchanged; legacy/unrelated leases are not inferred
from ownership alone. No schema migration, catalog reorganization or automatic
EBOM update is included. See [workflow](docs/user/freecad.md#frameforge-frames-and-fabricated-members)
and [ADR-039](docs/decisions/ADR-039-consolidated-frame-publication.md).

Validation: **622 backend**, **804 addon** tests pass (nine optional Qt modules
skipped), plus **six real Qt** tests. An isolated FreeCAD 1.1.4/FrameForge native
HTTP fixture verifies initial review, single-member updates, unchanged Upload and
Check In preserving member pins/releasing enrolled leases, and lost-response
version-2 recovery. Fixture callbacks provide review answers; production data is
not published. A 1000-row Qt review constructs in approximately seven seconds;
large-table construction remains a performance limit. See [evidence](docs/validation/frame-publication-ux-2026-12-01.json).

Both installed profiles match the final archive; the running GUI reports 0.35.0
and reads the backend atomic-member-checkout capability. All seven open documents
retain exact file hashes, object states, labels and modified flags; the authenticated
session and active document are preserved.

A verified server backup, prior addon profiles and copies of the seven clean open
documents are retained under `var/backups/before-frame-publication-ux-2026-12-01`.

## Checkout working-copy resolution — 2026-12-01

Addon **0.34.1** resolves the snapshot/working-copy confusion in checkout and
cancellation. Checkout reuses an exact matching open working copy in the same
workspace; multiple copies or different source pins require explicit selection.
Renewal preserves unsaved edits. Native tree status resolves equal document
labels using FreeCAD's active-document marker and retained row identities, with
**Snapshot**/**Working copy** prefixes. Unresolved identical inactive copies remain
ambiguous until activated; row order is never used as identity.

Open for Editing's optional external-component update review no longer saves the
document or requires synchronized FrameForge fabrication evidence. Internal frame
members are excluded from that review. Strict geometry and exact-pin checks remain
on engineering BOM synchronization/publication. Backend **0.6.0**, schema **23**
and existing command IDs are unchanged. See [workflow](docs/user/freecad.md).

Validation: **798 addon tests** pass, nine optional Qt modules skipped. Four
isolated native FreeCAD 1.1.4 checks use real disposable CAD/workspace files and
an in-memory checkout transport: copy reuse, unsaved edit/undo preservation,
duplicate tree identity, cancellation routing and stale-frame edit opening with
strict BOM rejection retained. No production checkout, cancellation, upload or
BOM change is part of validation. See [evidence](docs/validation/checkout-copies-2026-12-01.json).

Both installed profiles match the final archive; the running GUI reports 0.34.1
and existing Checkout/Open for Editing/Cancel Checkout callbacks resolve the new
actions. The live A000003 tree now distinguishes its snapshot and working copy,
restoring both descriptions without ambiguous rows. Five documentation tests,
link/anchor, lint/format and archive checks pass. Prior addon profiles and saved/
unsaved test-document copies are under `var/backups/before-checkout-copies-2026-12-01`.

## Web 3D inspection — 2026-11-30

Addon **0.34.0**, backend **0.6.0**, schema **23** add immutable GLB previews for
new native publications and a Three.js web viewer. Orbit/pan/zoom, standard views,
component tree/picking, hide/isolate/show-all and fullscreen use an exact selected
source snapshot. FrameForge and Fasteners identities remain separate occurrences;
no EBOM position inference. Source and dependency permissions are rechecked on
read. Preview uploads are bounded and restricted to self-contained triangles;
source/GLB hashes and recovery sidecars protect snapshot identity.

Generation defaults on, with a native preference; failures leave CAD publication
successful. Historical snapshots retain thumbnails and are not backfilled. No
server CAD runtime is introduced. See [workflow](docs/user/web-3d.md) and
[ADR-038](docs/decisions/ADR-038-web-model-previews.md). Validation and local
installation are complete. **616 backend**, **791 addon** (nine optional Qt modules
skipped), **12 real Qt** and **23 Node** tests pass. Native checks cover repeated and
nested occurrences, FrameForge final-member filtering, nine Fasteners occurrences
and standalone member coordinate systems. Chrome 156 and Firefox 159 pass viewer
inspection/logout flows; a 500,000-triangle fixture navigates at approximately 60 fps
with Intel Xe/Mesa hardware acceleration. Software WebGL is slower.

Both installed profiles match the final archive; the running GUI reports 0.34.0
and authenticates against the live preview capability. Backend 0.6.0/schema 23 is
running; all 48 pre-existing data tables were preserved. Five open documents,
geometry/constraints, saved bytes, unsaved edits, undo/selection/views, session and
Assembly edit were verified unchanged. Original profiles, working-source copies and
verified schema-22 database/blob backups are under
`var/backups/before-web-model-viewer-2026-11-30`. No production CAD upload, BOM
update or backfill was performed. See [delivery evidence](docs/validation/web-model-preview-2026-11-30.json).

## FrameForge issue-137 local patch — 2026-11-30

At the user's request, applied the exact patch attached to upstream issue #137
in the active FreeCAD v1-1 FrameForge **0.2.1** installation, modifying only
`freecad/frameforge/_utils.py`. The legacy generic profile has FrameForge **0.1.7**
and lacks this helper; it is untouched. ForgePDM remains **0.33.0**, backend
**0.5.2** / schema **22**. No third-party implementation is bundled into ForgePDM.
The full prior FrameForge tree, patch, hashes and saved source backups are under
`var/backups/before-frameforge-length-patch-2026-11-30`.

The patch samples curved edges with 0.01 mm deflection. **15 native length checks**
(seam phases, flat/coped ends and tilted axes) and **eight existing native geometry
checks** pass in an isolated signed-out process. The running GUI has the helper
reloaded and all three importing modules rebound, preserving feature proxy classes
and instances. Current calculations: P000018 **1121.199302 mm**, P000019
**1542.398675 mm**, P000020 **1121.200000 mm**. Sampling remains approximate; two
places render these as 1121.20 / 1542.40 / 1121.20.

Assembly edit mode remains active, so cached Length properties were deliberately
not rewritten or recomputed. Finish that edit and force feature recomputation to
refresh them. Previously published member fabrication evidence and frozen BOMs
retain their prior values until explicit save/upload and reviewed refresh. No CAD
save, upload or server mutation occurred; open geometry, constraints, source bytes,
unsaved edits, undo/session/selection/views and Assembly edit were verified unchanged.
Workbench updates may overwrite this local patch. See [patch validation](docs/validation/frameforge-length-patch-2026-11-30.json).

## FrameForge round-tube length diagnosis — 2026-11-30

Read-only investigation identifies an upstream FrameForge 0.2.1 measurement bug:
`TrimmedProfile._update_structure_data` sets Length using `_utils.length_along_normal`,
which projects only shape vertices. Closed elliptic miter-edge seam vertices need
not be axial extrema. For A000005, analytic curve extrema and aligned native
`optimalBoundingBox(False, False)` agree: P000018/P000020 each span **1121.2 mm**,
while their stored Length values are 1081.7/1121.2. Both skeleton lines are equal
1100 mm. P000019 also spans **1542.4 mm**, while Length reports 1500 mm.

Seven identical disposable solids reproduce the error using the installed function:
changing only the cylinder parameter seam changes the result from 1121.2 to
1081.7 mm; Boolean symmetric differences are zero. Flat-end and tilted-axis controls
pass. Known upstream [issue #137](https://github.com/lukh/frameforge/issues/137)
is open and proposes edge sampling; at diagnosis both the installed helper and
fetched main used vertices. The local patch above supersedes that installed
helper. ForgePDM 0.33.0 still reads the upstream Length property, so cached and
previously published fabrication/BOM lengths retain the old evidence until explicit
recomputation/publication and drawing refresh. Do not silently rewrite frozen BOMs.
See [diagnostic evidence](docs/validation/frameforge-round-tube-length-2026-11-30.json).

## BOM numeric formatting — 2026-11-30

Addon **0.33.0** adds **Edit → Preferences → ForgePDM → BOM formatting** after
Workbench activation: 0–6 decimal places and optional trailing zeros, with live
examples. Default three places/hidden zeros cleans floating-point frame lengths.
Lengths, quantities, converted mass and plain numeric angles share this format;
identifiers, positions and custom text do not. Original numeric evidence and sorting
remain unchanged. New tables copy the preference; each format-8 table freezes its
choice. Existing formats 1–7 retain their rendering until explicit update. Drawing
BOM offers **Use Workbench formatting** and per-table overrides. Balloon bindings
preserve format 8; no backend/schema change. See [ADR-037](docs/decisions/ADR-037-frozen-bom-number-format.md).

Validation: **786 addon tests passed**, nine optional Qt modules skipped; **11 real
Qt dialog tests passed**. Eight isolated native checks cover preferences, numeric
fields, frozen data/settings, balloons, save/reopen and PDF export. The rasterized
PDF visibly contains 1081.70, 1500.00 and 1121.20. See [evidence](docs/validation/bom-number-format-2026-11-30.json).
Installed archive files match in both local profiles; the running GUI reports
0.33.0 and the native preference page is registered. A read-only preview of A000005
shows 1081.7, 1500 and 1121.2 with the default settings. Its table remains format 4:
Assembly edit mode is active, so no automatic table update was applied. Finish the
edit and use Drawing BOM → Use Workbench formatting to update explicitly. All four
open documents, saved bytes, unsaved edits, geometry, session, selection, view and
undo state were verified unchanged. Local profile/source backups are under
`var/backups/before-bom-number-format-2026-11-30`. No server writes, CAD save,
upload or publication occurred. The 0.33.0 delivery includes the preceding native
frame-skeleton BOM fix and its validation evidence.

## Frame BOM description consistency — 2026-11-30

The reported drawing used older P000012–P000014 entries with unassigned generated
profile descriptions. The current published frame uses P000018–P000020 with
canonical assigned-material text. With explicit user approval, A000005's stored
BOM and its existing drawing table now reference the current three members,
quantity 1 at positions 1–3. All descriptions match the ordinary P-item material
rule. Table layout/notes/placement/scale/rotation and other open documents are
preserved; no balloon issues remain. The drawing retains its unsaved edits and
has not been saved, uploaded or published by this correction.

Addon **0.32.3** fixes a refresh blocker: native skeleton/cutout sketches consumed
by supported FrameForge features are excluded from Assembly BOM members. Unrelated
sketches and custom sketch proxies retain existing rejection. No description,
material, exact-pin or frozen-table policy changes; backend **0.5.2** / schema **22**
are unchanged. **774 addon tests** (nine optional Qt modules skipped), eight native
geometry checks, lint/format, manifest/archive and documentation checks pass.
See [evidence](docs/validation/frame-bom-description-2026-11-30.json).

At the earlier frame-fix validation, both profiles and the running GUI used
0.32.3; the numeric-format delivery above supersedes that installation. Four open documents retained
geometry, sketch constraints, pins/bindings, saved bytes, selection and views through
read-only verification; the subsequent approved table update adds only its normal
local undo step. Session remains authenticated. The pre-update database/blob backup,
prior addon profiles and previous table SVG/report/placement are preserved under
`var/backups/before-frame-bom-description-2026-11-30`. Future member changes still
require reviewed EBOM synchronization and explicit Drawing BOM refresh.

## Fasteners 0.6.03 compatibility — 2026-11-30

Addon **0.32.2** / backend **0.5.2** support the new chamfer angle, pitch/start count,
pin surface and tolerance parameters. The global Fasteners attribute list no longer
blocks ordinary unchanged screws/nuts/washers. Unknown future fields are rejected
only on affected objects, identifying their names. Added fields participate in
catalog identity and native evidence; fit-letter case remains significant (`h6`
versus `H6`). Legacy normalized identities/associations are retained. New fields
require advertised backend support. Generator provenance reads namespaced manifests.
Schema **22** is unchanged; no catalog migration/reassociation is automatic.

**603 backend tests**, **771 addon tests** (nine optional Qt modules skipped) and
**nine native/HTTP checks** pass. Native FreeCAD 1.1.4 / Fasteners 0.6.03 generates
eight kinds, publishes nine occurrences, verifies all five fields, distinguishes
changed geometry from cosmetic thread display, preserves repeated quantity two
and retrieves exact associations/parameters. Lint/format, documentation links and
manifest/archive checks pass. See [evidence](docs/validation/fasteners-0603-2026-11-30.json)
and [current usage](docs/user/components.md#fasteners).

Both profiles and the running GUI use 0.32.2; backend 0.5.2 preserves all 49
database tables across restart. One open modified drawing document retains saved
bytes, geometry/sketch constraints, links/placements/bindings, dirty flags, undo,
selection, view type, tree layout and authenticated session. No engineering save,
checkout, upload/check-in, reassociation or BOM sync occurred. Verified database/blob
and previous-profile backups are under `var/backups/before-fasteners-0603-2026-11-30`.
Existing objects that gain relevant fields require explicit association review;
unknown type classification/translations retain their manual review flow.

## FrameForge project and tree fixes — 2026-11-30

Addon **0.32.1** / backend **0.5.1** reuse the registered master's project for new
members; Upload, Check In and member synchronization no longer show a project
chooser. Initial registration still selects the project. Existing mapped parts
retain their assignments. Shared masters use their earliest active editable project;
legacy explicit project payloads remain validated. Schema **22** is unchanged.

Grouped/represented members display standard `P-number-revision|occurrence` tree
labels and managed/localized descriptions. Immediate tree projection preserves
native names, PID, source bytes and dirty state; the existing authorized label
refresh persists occurrence metadata before later publication. Native Assembly
BOM validation recognizes only frame-adapter-validated members. Controlled saves
use canonical frame occurrence IDs, retaining legacy representation compatibility
and repeated-member links during snapshot updates.

**595 backend tests**, **761 addon tests** (nine optional Qt modules skipped),
**10 real Qt status/mapping tests** and **17 isolated native/HTTP checks** pass,
including grouped members, no project prompt, lost-response recovery, exact-source
PDFs, check-in release and rigid snapshot retarget. Lint/format, documentation and
manifest/archive checks pass. See [dated evidence](docs/validation/frameforge-project-tree-2026-11-30.json).

Both addon profiles and the running GUI use 0.32.1; backend 0.5.1 preserves all
49 database tables across restart. The three managed members in the open frame now
show part numbers and descriptions. Saved bytes, final geometry, links/placements,
bindings, dirty state, undo/redo, selection, camera, tree layout and login are
preserved. Sketch geometry/constraints/placement were independently compared with
the saved backup after a raw BREP serialization difference (1e-9 mm vertex tolerance).
No production engineering save, checkout, upload/check-in or BOM synchronization
occurred. Verified database/blob and prior profile backups are under
`var/backups/before-frameforge-project-tree-2026-11-30`.

## FrameForge integration — completed, 2026-11-30

Addon **0.32.0**, backend **0.5.0** and schema **22** implement the accepted
integration: editable A masters, reviewed P member snapshots, persistent identities,
explicit grouping, exact historical member manifests/derivations and atomic
source/member/PDF publication with frozen lost-response recovery. Material grades
are selected explicitly; finished volume/density mass remains separate from
FrameForge estimates. Existing P/M description rules, exact pins, checkout/lifecycle
fences and explicit EBOM review remain authoritative.

Managed members participate in EBOM quantities, optional fabrication columns, rigid
frame insertion/snapshot updates, native status and balloon geometry. FrameForge
PID balloons stay untouched until explicit conversion to frozen EBOM Positions.
Copied identities and diverging groups require explicit reconciliation. No existing
engineering file is migrated automatically. See the [workflow](docs/user/freecad.md#frameforge-frames-and-fabricated-members),
[completed plan](docs/history/frameforge-integration.md) and
[ADR-036](docs/decisions/ADR-036-frameforge-master-and-derived-members.md).

Validation: **757 addon tests** (nine optional Qt modules skipped), **four real Qt
mapping/review tests**, **592 backend tests** and **23 pure-web tests**. The packaged
addon passes **15 native/HTTP checks** including committed-response loss/recovery,
and **seven native geometry checks** for offsets, custom sections, skeletons,
miters, chained trim/cutouts and hidden members. Native runtime: Linux FreeCAD
1.1.4/FrameForge 0.2.1. See [evidence](docs/validation/frameforge-integration-2026-11-30.json).

The reconfigured MCP connection works. A verified schema-21 database/blob backup
and successful schema-22 rehearsal are under
`var/backups/before-frameforge-integration-2026-11-30`. The migration adds four
frame tables and preserves all original engineering/session data tables. Both addon profiles match the 0.32.0 archive; the running GUI is reloaded and
its authenticated frame capability/status reads succeed. The backend reports 0.5.0.
One open document retains its saved bytes, object geometry/links/placements/bindings,
dirty state, undo/redo, selection and camera, and the session remains authenticated.
Status columns were restored after a display refresh retry; prior custom column
widths were not verified. No production checkout, engineering save, upload/check-in
or BOM synchronization occurred. Lint/format, five repository documentation tests,
manifest/archive checks and documentation links pass.

Limits: direct external subelement modeling references are rejected; publish changed
frames before containing assembly graphs. If member identities change in an existing
drawing table, first publish without automatic PDFs, review EBOM/table, then enable
PDFs and republish. Stock purchasing, nesting and cut optimization remain excluded.

## Contextual PDM status hover — 2026-11-30

Addon **0.30.0** implements the approved contextual tooltip exclusively in the
**PDM status** column. Hover shows the full displayed description, lifecycle,
checkout owner/local expiry, independent unsaved/saved-unuploaded changes,
same-revision uploads versus successor revisions, contextual next actions and the
last server check in the user's timezone. Stale/offline status leaves checkout
and update availability unconfirmed. Ordinary hover omits technical IDs and raw
errors; explicit Python-console diagnostics remain available. Other columns,
badges, exact saved pins and command authorization rules are preserved.

Backend **0.4.1** adds `can_edit` to authorized status rows; this reports membership
access independently of lifecycle/checkout and does not grant editing. Older
servers leave editing access unconfirmed. Schema **21** is unchanged.

**738 addon tests pass** (eight optional Qt modules skipped), plus **4 real Qt
hover tests**, **8 isolated native checks** on FreeCAD 1.1.4 / Qt 6.8.3 and **580
backend tests**. Native acceptance uses packaged client code, real CAD/tree
widgets and a read-only status transport fixture in a separate process/profile.
It verifies full escaped multiline descriptions, independent local state,
document/component actions, revision versus upload updates, read-only/offline
handling and native document/file preservation. Lint/format, manifest/archive,
documentation links and four repository documentation tests pass. See
[validation evidence](docs/validation/status-hover-2026-11-30.json).

Both local addon profiles match 0.30.0 and the running GUI has fresh contextual
hover status. The backend runs 0.4.1; all **45 database tables** compare unchanged
across its graceful restart, preserving sessions and engineering records. Three
open documents retain saved bytes, object/link/placement/balloon states, dirty
flags, undo counts, selection and active document; the authenticated session and
tree column layout are preserved. No production checkout, save, upload/check-in
or component replacement was performed. Verified database/blob backup and prior
addon profiles are under `var/backups/before-status-hover-2026-11-30`.

## Non-blocking checkout notices — 2026-11-30

Addon **0.29.7** reports successful Check Out / Renew in FreeCAD's Report view
without a modal dialog. When unsaved retrieved-snapshot edits defer working-copy
preparation, the acquired checkout is retained and reported without raising a
workflow error or adding the generic uncertain-server-change warning. The
document, saved bytes and working-copy safeguards are preserved. Genuine checkout
failures still use the existing error/recovery handling. Backend **0.4.0** and
schema **21** are unchanged.

**705 addon tests pass** (seven optional Qt modules skipped), including checkout
byte preservation and modified-configuration handling. Lint/format, manifest,
archive, documentation links and four repository documentation tests pass. Both
local addon profiles match the archive. The running GUI has loaded 0.29.7 and
retained command callbacks resolve the updated implementation; all three open
documents, saved hashes, object states, dirty flags and the authenticated session
are preserved. No production checkout/upload/check-in was performed. Prior addon
profiles are backed up under `var/backups/before-checkout-notices-2026-11-30`.
This increment's workflow coverage uses mocked FreeCAD/checkout transport; live
verification covers installation and reload preservation. See
[validation evidence](docs/validation/checkout-notices-2026-11-30.json).

## Balloon problem review prepares automatic links — 2026-11-29

Addon **0.29.6** closes the missing review/checkout entry points from 0.29.4:
**Check BOM Balloons** and **Recheck** first retry existing automatic links in an
eligible editable working copy, and verified edit-lease acquisition queues them
without needing another arrow/geometry edit. Fresh server permission, lifecycle,
checkout and local state guards remain in the linking workflow. Only unresolved
cases remain flagged; an attempted overlap now explains the required part choice
instead of repeating obsolete geometry evidence. Manual links, read-only/offline
review, raw diagnostics and frozen PDF validation remain supported.

**704 addon tests pass** (seven optional Qt modules skipped), plus **11 real Qt
review tests** and **19 isolated native checks** using the packaged addon with
Linux FreeCAD 1.1.4 / Qt 6.8.3. Native coverage invokes the actual review command
and Recheck button with ordinary/projection-group unique matches, overlap, manual
links, saved-byte preservation and the explicit remaining choice. Native transport
is a permission/checkout/workspace/worker fixture, with no production publication.
Backend **0.4.0**, schema **21** and binding/table formats are unchanged. See
[validation evidence](docs/validation/balloon-review-refresh-2026-11-29.json).

Both local addon profiles match the 0.29.6 archive and the running GUI is updated,
including the existing panel's Recheck action. Three unique automatic links in the
open drawing are repaired; only Balloon009 and Balloon010 remain ambiguous and
require a part choice. Four open documents, saved bytes, manual/previously valid
bindings, geometry/styles, links/placements and the session are preserved. The
assembly remains unsaved; no production upload/check-in occurred. Prior profiles,
saved CAD and unsaved document copies are backed up under
`var/backups/before-balloon-review-refresh-2026-11-29`.
Lint/format, manifest/archive, documentation links and four repository documentation
tests pass.

## Snapshot updates preserve modified old sources — 2026-11-29

Addon **0.29.5** separates same-revision component snapshot identity capture from
BOM synchronization's unsaved-component guard. **Update Selected Components from
Server / Manage Component → Update snapshot of the same revision** can adopt the
reviewed uploaded snapshot while preserving the old component document and its
unsaved state. The parent must still be saved, editable and checked out; selected
occurrences, exact saved pins and all structural/review-race checks remain verified.
Ordinary BOM capture, other replacement modes and source-file integrity rules are
unchanged. No old-source save/upload, edit discard or revision substitution occurs.

**700 addon tests pass** (seven optional Qt modules skipped). **28 native/HTTP
checks** run with the packaged addon in a separate FreeCAD 1.1.4 process/profile
against a disposable server with two users/workspaces. An old part retains actual
unsaved geometry while one occurrence adopts the newer server upload, the other
keeps the old source, and then the second is updated. The test verifies parent
checkout, cancellation, positions, occurrence identities, joint preservation,
unchanged old source bytes/dataset count, strict BOM rejection and final explicit
check-in manifest pins. Backend **0.4.0** and schema **21** are unchanged. See
[validation evidence](docs/validation/snapshot-update-source-preservation-2026-11-29.json).

The update is installed in both profiles and loaded in FreeCAD. Read-only capture
of the user's active assembly now succeeds in snapshot-update mode while ordinary
BOM capture still reports its unsaved old component. Five open documents retain
saved bytes, link/placement/binding/object states and dirty flags; the active
document and authenticated session are preserved. No production component adoption,
upload/check-in or BOM synchronization was performed. Prior profiles and saved CAD
copies are under `var/backups/before-snapshot-update-source-preservation-2026-11-29`.
Lint/format, docs and addon manifest/archive checks pass.

## Automatic balloon refresh — 2026-11-29

Addon **0.29.4** retries existing automatic balloon links after component/view
changes, explicit Drawing BOM updates and before saving new Upload / Check In
and assembly graph sources. A unique arrow contact and frozen Direct BOM entry
relink without a chooser. Ambiguous/missing targets remain unresolved for user
review; manual/literal links and unknown profiles are preserved. Lifecycle,
edit access, live owned checkout and geometry/session/table races remain checked.
See [ADR-035](docs/decisions/ADR-035-automatic-balloon-refresh.md).

Restoration, diagnostics and frozen PDF validation stay read-only. Graph staging
refresh is limited to the reviewed source before its per-document intent is
frozen; already-frozen publication recovery retains its original CAD/PDF bundle.
Native observer writes suppress recursive refresh; undo/redo/abort clear queued work.
Backend **0.4.0**, schema **21**, binding versions and table formats are unchanged.

**693 addon tests pass** (seven optional Qt modules skipped). Sixteen isolated
native checks use the packaged addon in a separate FreeCAD 1.1.4 / Qt 6.8.3
process/profile. They cover component-change notification, unique unattended
refresh, manual-link preservation, ambiguous failure/recovery, graph preparation,
native creation/arrow movement, undo/redo, save/reopen and PDF export. The native
permission/checkout/workspace/worker transport is a fixture; production graph
publication is not exercised. The update is installed in both profiles and its
observer/publication hooks are active. Three open documents retain saved bytes,
object states, balloon bindings/text and dirty flags, and the active document and
session are preserved. No production upload/check-in or pending graph resume was
performed. Prior profiles and saved CAD copies are retained under
`var/backups/before-automatic-balloon-refresh-2026-11-29`. Lint/format, docs and
manifest/archive checks pass. See [validation evidence](docs/validation/automatic-balloon-refresh-2026-11-29.json).

## Embedded welding symbols — 2026-11-29

Addon **0.29.3** is installed in both local profiles and loaded in FreeCAD.
Native `TechDraw::DrawTileWeld.SymbolFile` paths are accepted only after validating
their saved `SymbolIncluded` SVGs. Missing/unsafe/oversized/external-resource SVGs
and unrelated file properties still fail. Shared template validation and saved
CAD pins remain supported. Backend **0.4.0** and schema **21** are unchanged.

FreeCAD 1.1.4 embeds weld SVGs but renders their original paths. Managed
configuration loading now restores rendering from validated embedded bytes into
hash-named sibling cache files before recompute/save. It never substitutes newer
original symbols or modifies source snapshots/user editing documents. See
[drawing support](docs/user/drawings.md#embedded-pages-and-templates).

**667 addon tests pass** (seven optional Qt modules skipped), including archive
and rendering-cache integrity regressions. Twelve isolated native checks use a
separate FreeCAD 1.1.4 / Qt 6.8.3 process/profile and packaged addon: both tiles,
leader, size text and all-around marker survive missing original SVGs, managed
reconstruction, clean save, editing and PDF export. The geometry/weld region of
before/after PDF rasterizations is pixel-identical; 166 title-area pixels differ.
Both weld tiles in the user's saved assembly pass the installed validator. Four
open documents retain saved bytes, objects/properties, dirty states, active
document and session. No production upload/check-in was performed. Lint/format,
docs and addon manifest/archive checks pass. Prior profiles and saved CAD copies
are under `var/backups/before-embedded-weld-symbols-2026-11-29`. See
[validation evidence](docs/validation/embedded-weld-symbols-2026-11-29.json).

## Login password focus — 2026-11-29

Addon **0.29.2** is installed in both local profiles and loaded in FreeCAD.
The Connect to ForgePDM dialog now opens with keyboard focus in Password.
A native modal-dialog check confirms password focus and unchanged cancellation,
session identity and document list. Lint, format, docs, manifest and archive checks
pass. Prior profiles are retained under
`var/backups/before-login-password-focus-2026-11-29`. Backend/schema are unchanged.

## Browser dock restoration — 2026-11-29

Addon **0.29.1** is installed in both local profiles and loaded in FreeCAD.
The browser now calls Qt's `restoreDockWidget` before `addDockWidget`: adding
first consumed the saved placeholder and discarded its Model/Tasks tab group.
Without a saved position the browser joins Model, legacy Combo View or Tasks;
saved floating/custom positions remain supported. Login and **Open from ForgePDM…**
are still required after restart. Backend **0.4.0** and schema **21** are unchanged.

**636 addon tests** pass (seven optional Qt modules skipped), plus **12 browser
Qt tests**. Seven installed native layout checks reproduce the old failure,
restore a late-created browser's saved tab group, retain a floating layout and
cover native-panel fallbacks. Native acceptance recreates temporary QMainWindows
inside FreeCAD 1.1.4 / Qt 6.8.3; the primary process was not restarted. Its layout,
browser instance, authenticated session and document list are preserved. Lint,
format, docs, manifest and archive checks pass. Prior addon installations are
retained under `var/backups/before-browser-dock-restore-2026-11-29`. See
[validation evidence](docs/validation/browser-dock-restore-2026-11-29.json).

## Automatic drawing publication — 2026-11-28

Addon **0.29.0** is installed in both local profiles and loaded in FreeCAD;
backend **0.4.0** runs locally with unchanged schema **21**. The new **Automatic
Drawing PDFs…** document option is off when absent and remembers whether all
TechDraw pages should accompany Upload / Check In. It applies to normal operations
and each document actually published by assembly graph commands. Documents without
pages keep CAD-only behavior; manual publication remains available. See the
[workflow](docs/user/drawings.md#publish-pdfs-automatically-with-cad) and
[ADR-034](docs/decisions/ADR-034-automatic-drawing-publication.md).

The client renders a frozen local configuration with exact uploaded dependency
pins, then journals the native/PDF bundle. The backend stages all bytes and commits
CAD/manifest, PDFs, exact source links, audit and operation result in one fenced
transaction. Upload retains checkout; Check In releases it only on success. PDF
failures prevent native publication, and lost responses recover the original bundle
without re-rendering or discarding newer edits. Graph recovery resolves per-document
intent before reopening/rendering its source. A fresh-profile camera wrapper is
initialized explicitly for native previews. Old APIs, fingerprints, journals and
manual publication remain compatible; enabled automation requires backend 0.4.0.
Combined intents use format-2 journals to block older-client recovery, and the
server rejects CAD-only/incomplete-page transfers for an enabled drawing document.

**580 backend tests, 636 addon tests** (seven optional Qt modules skipped), and
**23 web tests** pass. **18 isolated native/HTTP checks** use a separate temporary
FreeCAD profile/process, packaged addon, disposable server and fixture CAD. They
cover the real option dialog, persisted Boolean, two-page Upload/Check In,
retained/released checkout, preview availability, frozen-source replay preserving
unsaved edits, renderer failure, disabled-option behavior, external component pins
and graph Upload/Check In. Lint/format, docs, manifests and archives pass. Native
acceptance remains limited to Linux FreeCAD 1.1.4 / Qt 6.8.3.

A verified online database/blob backup, workspace and prior profiles are retained
under `var/backups/before-automatic-drawing-publication-2026-11-28`. The primary
FreeCAD session/documents and engineering data are preserved; no user drawing was
automatically enabled or published during acceptance. See
[validation evidence](docs/validation/automatic-drawing-publication-2026-11-28.json).

## Drawing save, checkout and PDF source fixes — 2026-11-28

Addon **0.28.2** is installed in both local profiles and loaded in FreeCAD.
Drawing saves now repeat recompute/TechDraw settlement until pending dimension
changes are consumed, bounded to five passes and one 30-second calculation budget.
Unsettled drawings fail before save/upload. The same guard applies to writable
Save As and retrieved configurations. Native material density reads now use
detached property values: FreeCAD's mutable `getPhysicalValue()` was marking the
owning solid as changed during background mass refresh. Density limits, native
material assignment checks and exact PDF-source hash validation remain enforced.

The earlier **0.28.1** change retains clean bytes on Check Out / Renew. Its native
acceptance used direct saved-byte upload, so it missed the ordinary save/thumbnail
path and idle mass-refresh mutation reproduced by the user's next attempt.
The dated initial evidence is retained with that limited scope.

All **621 addon tests pass** (seven optional Qt modules skipped); lint/format,
documentation and archive checks pass. Native validation uses the actual retained
**Check In → Check Out → Upload** callbacks on P000007 and real HTTP transfers,
with zero preview/local-edit warnings. The final 384px preview is downloaded and
verified against its source hash. PDF publication preflight and actual export
from the exact server snapshot pass. Repeated mass refresh and idle observers
leave P000007 clean/current with its owned checkout retained. All three other
open documents keep their file bytes, paths and dirty states. No PDF was published.
Backend/schema are unchanged. Workspace, live unsaved documents and prior profiles
are retained under `var/backups/before-p000007-upload-settle-fix-2026-11-28`;
the earlier backup remains available. See
[complete workflow evidence](docs/validation/drawing-upload-settlement-2026-11-28.json)
and [initial checkout evidence](docs/validation/checkout-pdf-source-fix-2026-11-28.json).

## Managed editing delivery — 2026-11-24

Source delivery adds isolated checkout with retained provenance, same-revision
saved-local-generation adoption, representation v2 with member identities,
explicit orphan-member reconciliation, Open for Editing update offers,
recoverable fenced Cancel Check Out, and child-first assembly graph publication.
Graph upload uses a new replayable native-save endpoint that retains checkout;
existing native check-in continues to release it. Schema 21 records cancellation
operations. See [ADR-033](docs/decisions/ADR-033-managed-editing-sessions.md).

Local saved generations are immutable configurations, never server dataset IDs.
Publication freezes its original graph before transfer; completed children remain
published if a later step fails. Newer editing state is retained. Multiple distinct
configurations of one revision in a publication graph currently require explicit
resolution; flexible assemblies remain outside this delivery. Legacy empty
working records cannot manufacture provenance; reopen a verified configuration
or explicitly publish the current graph. BOM synchronization remains reviewed.

Addon **0.28.0** is installed in both local profiles and loaded in the authenticated
FreeCAD session; backend **0.3.4** runs locally with schema **21**. The pre-upgrade
database/blob backup and prior addon installations are retained under
`var/backups/before-managed-session-install-2026-11-25`. Migration preserved all
41 existing business tables; final comparison differs only in schema, audit,
authentication and the user's new checkout. SQLite integrity and foreign keys pass.

Final checks on 2026-11-25: **562 backend tests, 608 addon tests (seven optional
Qt modules skipped), 33 real Qt tests and 12 isolated native/HTTP checks pass**.
The native workflow covers local structural updates, parent restoration on cancel,
recheckout, child-first check-in and exact uploaded retrieval. Earlier native
geometry/joint and copied-Fasteners evidence remains in the dated 2026-11-24 report.
Lint/format, documentation, manifest and archive checks pass. Native acceptance
remains limited to Linux FreeCAD 1.1.4; flexible assemblies and source drawing/PDF
changes are outside this increment's acceptance.

After revalidating Working/edit/owned-live-checkout guards, both A000003 occurrences
in the user's current A000004 working copy were updated to the latest same-revision
uploaded snapshot. Each representation now has four members instead of five;
native joint paths and placements are unchanged. Original source-file bytes and
open documents/session are preserved. The repaired parent remains checked out and
unsaved for inspection; no production upload, check-in or BOM synchronization was
performed. A complete workspace and live-document backup is retained under
`var/backups/before-managed-assembly-repair-2026-11-25`. See
[completion evidence](docs/validation/managed-sessions-installed-2026-11-25.json).

## Validation and local installation

2026-11-20 complete component insertion: addon **0.27.0** is installed in both
profiles and loaded in FreeCAD; the browser insertion callback is verified. It adds the browser's
**Insert into Assembly** action for exact uploaded P/A snapshots. A destination-owned
native link representation includes the source Assembly and external Fasteners as
one rigid occurrence, without moving source objects. Parent BOM/tree/balloon identity
resolves to the source assembly; member links retain exact CAD dependencies. Compatible
component replacement preserves member names and joint paths. Save/upload and BOM
review remain explicit. Backend **0.3.3** / schema **20** are unchanged. See
[workflow](docs/user/freecad.md#insert-components-from-the-browser) and
[ADR-032](docs/decisions/ADR-032-complete-rigid-component-insertion.md).

591 addon tests (seven optional Qt modules skipped), 39 real Qt tests and 19 isolated
native FreeCAD checks cover complete geometry/placements, repeated occurrences,
BOM identity, undo/redo, save/reopen, archive references, damaged representation
rejection, native grounded/fixed joints, replacement and rendered PDF output.
Native fixtures use a separate process/profile/X display and copied configuration;
no production upload/check-in/publication or engineering-document edits are performed.
Native FreeCAD logs include DAG/still-touched warnings around joint recomputation;
resolved joint paths and replacement rollback checks remain enforced. An isolated
fixture experiment deleting projected views crashed that test process; that sequence
was removed and the user's running FreeCAD was unaffected. Real HTTP transfer of a
new parent and flexible subassemblies remain outside this acceptance. Prior addon
profiles are retained in `var/backups/before-complete-component-insertion`.

2026-11-20 stable balloon evidence: addon **0.26.0** is installed in both profiles
and active in FreeCAD. New automatic bindings use version 3/profile
`occt-brep-q12-v1` and table format 7; formats 1–6 and the exact version-2 legacy
reader remain supported. Fingerprinting normalizes insignificant serialized real
values and kernel processing flags without changing native shapes. Geometry,
placement, topology, occurrence/revision membership, arrow/view and frozen BOM
identity checks remain. Unknown formats/profiles fail closed. Table updates and
manual linking preserve format 7. See [ADR-031](docs/decisions/ADR-031-stable-balloon-geometry-evidence.md).

577 addon tests (seven optional Qt modules skipped), 37 real Qt tests and 15 native
checks pass. Final native acceptance runs in a separate process, temporary profile
and X display, with no production login and only copied configuration files. It
uses the actual configuration/PDF loaders on this assembly's transformed parts
and Fasteners: all six component fingerprints survive BREP roundtrips, all seven
automatic links survive reconstruction/save/reopen and real arrow/placement/target
changes remain rejected. The generated PDF is visually checked. The PDF renderer
reported two nonfatal empty-closepath warnings from the native output; no visible
content loss was observed. Lint/format, documentation and packaging checks pass.

Under the user's explicit repair request and revalidated Working/edit/owned-live-
checkout guards, seven legacy automatic bindings in the working assembly were
rebaselined atomically to their verified existing targets. Non-geometry view/arrow
fields, component occurrence/revision sets, frozen entry identity and exact target
arrow hits were verified; there was no replacement guessing. All BOM Positions,
manual binding, table report/notes/SVG, text, leaders and styles are retained. The
saved working copy passes balloon and native-reference validation with zero issues;
component file bytes are unchanged. It still needs explicit Upload before Publish
Drawing PDFs. No server upload/check-in/publication was performed by this change.

FreeCAD exited during closure of owned native test copies in the initial shared-
session probe. Saved files, the live unsaved assembly and original addon profiles
had been backed up immediately beforehand. All three working documents were
reopened through recovery, and the user logged back in. Remaining native acceptance
was moved to the isolated process described above; the harness now rejects a normal
user profile, open documents, production login and non-temporary configurations.
Retain `var/backups/before-stable-balloon-fingerprints`, including the live snapshot,
recovery cache, original bindings and reconciliation evidence. See
[validation](docs/validation/stable-balloon-fingerprints-2026-11-20.json).

2026-11-20 automatic-balloon fingerprint investigation: the user's assembly's
seven format-2 automatic bindings fail in both the working document and an exact
source-pinned replay of the PDF configuration loader. All non-component evidence
(arrow/view/scale/orientation) and component revision IDs match. The local source
hash equals the workspace's recorded uploaded hash; there is no pending local PDF
publication journal. One manually linked balloon is unaffected.

The fingerprint hashes raw `exportBrepToString()` output for every component in a
view. Native probes demonstrate that serialization/reconstruction can change
insignificant numerical values and OCCT's transient Checked flag. Live versus
reconstructed component BREP strings differ, but all six match after diagnostic
normalization of that flag and numerical roundoff; observed vertex deltas are
below 7.2e-15 mm, and revision IDs/vertex counts match. An isolated evidence refresh
clears all seven errors and survives save/reopen. These findings expose unstable
representation-based evidence and view-wide invalidation; they do not prove an
arbitrary old hash is safe to replace. No validation relaxation, original balloon
relink, production save/upload or PDF publication was performed. Original saved
file bytes and recorded object properties are preserved.

This investigation led to the versioned correction recorded above. Its original
evidence and cautions about old one-way hashes remain valid; ordinary inspection
never upgrades bindings. See
[investigation evidence](docs/validation/balloon-fingerprint-investigation-2026-11-20.json).

2026-11-20 balloon problem highlighting: addon **0.25.0** is installed in both
profiles and active in FreeCAD. **Check BOM Balloons…** opens an offline, read-only
panel with numbered red bubble markers, exact-object selection, specific attachment
failure reasons and the existing guarded **Link selected…** workflow. The list
revalidates after edits/undo/relinking and supports explicit Recheck; closing it
removes its observer and markers. Correct frozen bindings are never adopted or
rewritten by inspection. Markers are viewport widgets, outside the native drawing
scene and PDF output. No backend/schema change. See
[user workflow](docs/user/drawings.md#find-balloons-that-need-repair).

543 addon tests (seven optional Qt modules skipped), 37 real Qt tests and eight
installed native checks pass. Native coverage includes ordinary/projection-group
positions, valid-balloon exclusion, selection, frozen/file preservation, repaired
entry removal and panel/document cleanup. Before/after native PDF rasterizations
are pixel-identical. The new command is registered in the current workbench; its
panel is open with eight markers on the recovered drawing. Lint, formatting,
documentation and packaging checks pass; no production upload/check-in/relink was
performed. See [validation](docs/validation/balloon-problem-highlights-2026-11-20.json).

During initial page-graphics inspection FreeCAD exited unexpectedly. The native
scene-item inspection/reopening sequence preceded the exit; its exact crash cause
was not established. The shipped implementation never inspects or wraps native
graphics items and tests viewport painting separately. The recovery cache and saved
assembly were backed up before restarting. FreeCAD reopened all three documents
through recovery; recovered unsaved state was retained, and the user subsequently
logged in again. Disk ZIP integrity checks pass, but no claim is made that edits
newer than the last recovery snapshot survived. Backups and local evidence are under
`var/backups/before-balloon-problem-highlights`; do not discard recovered edits.

2026-11-20 saved reference paths: addon **0.24.4** is installed in both profiles
and active in FreeCAD. Controlled saves inspect serialized component paths and
refresh only stale native link caches, including ordinary saves and writable Save
As. Correct paths and unresolved/genuinely different targets are not relinked;
strict transfer validation remains unchanged. 533 addon tests (six optional Qt
modules skipped), 16 installed native checks and the retained Upload/Check In
callbacks pass. Native coverage reproduces the FreeCAD 1.1.4 Save As defect for
App::Link and Assembly::AssemblyLink, repairs/reopens both and preserves internal
links, placements and component bytes. Documentation/lint/format/package checks
pass; no backend/schema change or production HTTP mutation was performed.

The user's backed-up assembly working copy now passes saved-reference and client
upload-preparation validation. Three open documents, the authenticated session,
component bytes, frozen table/balloon bindings and revision pins are preserved;
native recompute changed three placement coordinates only below 8e-31 mm. Three
balloons still fail PDF attachment validation (two have older view-scale evidence;
one has different geometry hashes). Their bindings were preserved, not automatically
reconciled. Relink them explicitly before PDF publication. No upload/check-in was
performed. Prior profiles, original working-copy bytes and detailed local evidence
are retained under `var/backups/before-saved-reference-path-fix`. See
[validation](docs/validation/saved-reference-paths-2026-11-20.json).

2026-11-20 concise balloon choices: addon **0.24.3** is installed in both profiles
and loaded in FreeCAD. The automatic component chooser omits the redundant CAD
occurrence label; item number, revision, BOM Position and description remain.
All 20 command workflow cases pass, including exact choice text and unchanged
selected-entry identity; lint/format, documentation and package checks pass.
The active prompt/workflow, all three open documents and authenticated session
were preserved during the live update. Already open prompts keep their original
contents; new prompts use the concise labels. Prior addon copies are retained
under `var/backups/before-concise-balloon-choices`. No backend/schema change.

2026-11-20 balloon choice descriptions: addon **0.24.2** is installed in both
profiles and active in FreeCAD. Overlapping-component choices now include the
frozen BOM description in its saved language, falling back to item name and then
“No description”. 519 addon tests (six optional Qt modules skipped), four repository
documentation tests and a native Qt chooser/selection check pass. Existing target
identities are retained; there are no server/schema or native document mutations.
All three open documents, unsaved edits, authenticated session and existing observer
are preserved. Prior addon copies are under `var/backups/before-balloon-choice-descriptions`.
See [validation](docs/validation/balloon-choice-descriptions-2026-11-20.json).

2026-11-20 projection-group balloon fix: addon **0.24.1** is installed in both
profiles and loaded in the current authenticated FreeCAD session. Grouped projected
sources now validate through their owning page's DrawProjGroup.Views; unrelated
pages/documents remain rejected. 516 addon tests (six optional Qt modules skipped),
four repository-documentation tests and six installed native checks pass, including
manual/automatic binding, table update, save/reopen, PDF preflight and rendering.
Both balloons in the user's actual drawing pass a read-only validation. All three
open documents retain file bytes, modified/touched/object states, labels and frozen
balloon/table metadata; the active document, selection and authenticated session are
preserved. No user document was saved or relinked. Backend/schema are unchanged;
all 44 database tables and 238 blob hashes match the verified backup. Prior addon
profiles and backup are under `var/backups/before-projection-balloon-fix`. See
[fix evidence](docs/validation/projection-group-balloon-fix-2026-11-20.json).

2026-11-20 automatic balloon attachments: addon **0.24.0** is installed in both
profiles and active in FreeCAD 1.1.4 / Qt 6.8.3 with its document observer enabled.
510 addon tests (six optional Qt modules skipped), 28 real Qt tests and four
repository-documentation tests pass. Eleven installed native checks cover picking,
actual TechDraw_Balloon creation, retargeting, undo/redo, bubble-only movement,
restoration exclusion, format-6 persistence/integrity and PDF rendering/preflight.
A native projection-group probe passes; the PDF is visually verified. Transport,
workspace and chooser answers are fixtures; no real-account HTTP publication or
production CAD mutation was performed. A redundant GUI save in acceptance was
removed because it opens the native dependent-files dialog; document API saves
and background-calculation settling retain persistence coverage.

Backend **0.3.3** / schema **20** are unchanged. The verified backup and prior
addon profiles are under `var/backups/before-automatic-balloons`. All 44 database
tables, 29 items, 33 revisions, 247 files and 238 blob hashes are unchanged. The
empty document/unauthenticated session state is restored. Automatic links follow
arrow movement and use existing Direct BOM Positions, version-2 attachment
metadata and table format 6. Overlaps require selection; specialized views retain
manual fallback. Existing restored balloons are never automatically adopted.
See [ADR-030](docs/decisions/ADR-030-automatic-balloon-attachments.md) and
[installed evidence](docs/validation/automatic-balloons-2026-11-20.json).

2026-11-19 linked drawing balloons: addon **0.23.0** is installed in both profiles
and loaded from the installed path in FreeCAD 1.1.4 / Qt 6.8.3. Backend **0.3.3**
and schema **20** are unchanged. 490 addon tests (six optional Qt modules skipped),
28 real Qt tests, four repository-documentation tests and 12 native checks pass.
Native acceptance covers explicit adoption, native expression text, retained leader/
style, multiple tables/balloons, atomic failure and undo/redo, managed FCStd integrity,
offline save/reopen, reconciliation/orphans and PDF output/export gating. The PDF
is visually checked. Export-gate acceptance uses a fixture configuration opener;
no HTTP publication or production drawing mutation was performed. Lint, formatting,
documentation and packaging checks pass. The new menu command and its actual
registered callback dispatch are verified without advancing the workflow.

A verified backup and prior addon installations are retained under
`var/backups/before-linked-balloons`. All 44 database tables, 29 items, 33 revisions,
247 file records and 238 blob hashes are unchanged. The original empty document
and unauthenticated session state and active workbench are preserved. Linked tables
use format 5; older addons reject their edits. Existing drawings/balloons are never
automatically adopted or rewritten. Direct links use the existing BOM Position;
renumber/replacement/changed duplicate sets require explicit relinking. See
[installed/native evidence](docs/validation/linked-balloons-2026-11-19.json).

2026-11-18 drawing BOM sorting: addon **0.22.2** is installed in both profiles
and active in FreeCAD 1.1.4 / Qt 6.8.3. Backend **0.3.3** and schema **20** are
unchanged. 456 addon tests (five optional Qt modules skipped), 25 real Qt tests,
and nine native TechDraw/UI/save-reopen/PDF checks pass. The exported PDF is
visually checked for sorted rows and matching notes. Lint, formatting, documentation
and packaging checks pass. A verified backup and prior addon copies are retained
under `var/backups/before-drawing-bom-sort`. All database tables, 29 items,
33 revisions, 245 file records and 237 blob hashes are unchanged. Three open
documents retain their file bytes, paths, modified/touched flags, object labels,
Fasteners associations and frozen table data; active document and authenticated
session are preserved. Existing tables are not automatically rewritten; older
layouts default to stored order and explicitly sorted updates use format 4. See
[sorting evidence](docs/validation/drawing-bom-sort-2026-11-18.json) and
[ADR-028](docs/decisions/ADR-028-drawing-bom-sort-order.md).

2026-11-18 native tree descriptions: backend **0.3.3** / schema **20** runs
on loopback; addon **0.22.1** is installed in both profiles and active in FreeCAD
1.1.4 / Qt 6.8.3. 556 backend, 433 addon (five optional Qt modules skipped),
23 real Qt and nine native Fasteners/browser/BOM/hover checks pass. Native
acceptance uses disposable data; a read-only production probe verifies all three
open screw/washer/nut rows in Portuguese with full tooltips. Lint, formatting,
documentation and packaging checks pass. A verified backup and prior addon copies
are retained under `var/backups/before-tree-descriptions`. Engineering tables,
29 items, 33 revisions, 245 file records and 237 blob hashes are preserved;
a concurrent source-language confirmation is retained. Three open documents keep
their file bytes, object labels/associations, paths and modified/touched flags;
the active document, column layout and authenticated session are preserved.
No production translations were created by acceptance. See
[native tree and installation evidence](docs/validation/tree-descriptions-2026-11-18.json).

2026-11-18 translation editor: backend **0.3.2** runs on loopback with schema
**20**; addon **0.22.0** remains installed. 554 backend tests, 23 Node tests,
34 translation-editor Chrome checks and 13 unified-description Chrome regressions
pass. Lint, formatting, documentation links, backend wheel/sdist, isolated wheel
resources and addon documentation packaging pass. A fresh verified backup is
retained under `var/backups/before-translation-editor`. All database tables,
29 items, 33 revisions, 243 file records and 236 unique blob hashes are preserved.
Three open FreeCAD documents retain their paths, hashes and modified flags;
the active document and authenticated session are unchanged. No production
translations were created. See [editor and installation evidence](docs/validation/translation-editor-2026-11-18.json).

2026-11-18 unified descriptions: backend **0.3.0** / schema **20** runs on
loopback; addon **0.22.0** is installed and verified in both profiles and loaded
in FreeCAD 1.1.4. 550 backend, 426 addon (five optional modules skipped), 23 real Qt,
21 Node, 11 localization Chrome and 13 unified-description Chrome checks pass.
Native acceptance verifies an installed HTTP client and real P description
save/reopen using disposable data. No document/session was open before acceptance;
that state was preserved. Lint, formatting, documentation and packaging checks pass.

A verified schema-19 backup and addon copies are retained under
`var/backups/before-unified-description`. Isolated and installed migration checks
preserve all original engineering tables, localization history, 27 items,
31 revisions, 229 file records and 225 unique blob hashes. All blob hashes,
SQLite integrity and foreign keys verify. Historical shared text backfill records
its origin; stale CAD copies may need explicit description reconciliation.
Existing native files, frozen tables and PDFs are untouched. See
[installed/migration evidence](docs/validation/unified-descriptions-2026-11-18.json).

2026-11-18 Fasteners proposal increment: 543 backend tests pass, including 242
localization cases and per-standard pt-BR/English contract checks. All 297 English
proposals recorded before the change remain identical. Backend/tooling lint,
format, documentation links and an isolated wheel import/generation pass. The
shared standard map, schema and review service are unchanged; old provenance and
approved text are regression-tested. No production translations were created. See
[coverage evidence](docs/validation/fastener-pt-BR-2026-11-18.json).

2026-11-16 localization: 312 backend tests, 426 addon tests (five optional Qt
modules skipped), 23 real Qt checks, and 21 Node checks pass. Real Chrome passes
26 general browsing and 11 localization checks. Installed native acceptance
checks Portuguese creation/English approval, search, unchanged CAD-description
tokens, localized BOM provenance and real format-3 TechDraw save/reopen. Original
four document paths/hashes/dirty states and the authenticated session are retained.

On 2026-11-16 addon 0.21.0 was installed in both profiles and loaded in FreeCAD 1.1.4;
backend 0.2.0 ran on loopback with schema 19. A schema-18 backup is retained under
`var/backups/before-localization`, with an additional immediate deployment backup
and prior addon profiles. Migration rehearsal and installed comparison preserve
all 39 original tables/columns, 26 items, 30 revisions, 221 file records and 220
unique blob hashes. Only language metadata/source history and schema version are
added; all real legacy languages remain `und`. No production translations were
created by acceptance. Schema-19 backup and isolated restore drill pass; prior
schema-18 archives still verify. See [migration evidence](docs/validation/localization-migration-2026-11-16.json),
[installed evidence](docs/validation/localization-installed-2026-11-16.json),
[native evidence](docs/validation/localization-native-2026-11-16.json),
[Chrome evidence](docs/validation/localization-web-2026-11-16.json) and
[ADR-026](docs/decisions/ADR-026-versioned-item-description-localization.md).
Earlier thumbnail/recovery evidence remains in the [validation index](docs/validation/README.md).

Backups use `var/backups/automated`; scratch restores use `var/restore-drills`.
The hourly backup and daily 03:15 drill user timers remain enabled. See
[operations](docs/operations/backups.md). Previous cleanup and backup acceptance,
including data preservation and earlier Qt/browser counts, remains in dated
[history](docs/history/development-log.md) and the validation index.

## Current limits and next priorities

- Localization covers descriptions, with en/pt-BR shipped choices. No interface
  translation, automatic language detection, bulk legacy classification, external
  provider or source promotion is included. Self-approval is permitted; larger
  catalogs may need indexed search. Refresh open presentations after approval.

- Backup storage is on the same local drive. Off-device copies, retention, alerts,
  workstation/unsaved-edit backup and full disaster cutover remain open. No backup
  generation is automatically pruned; timers require an active user systemd manager.
- Production security, controlled GC and wider multiuser/platform/clean-start
  acceptance remain open. Future GC must coordinate with active backup readers.
- Thumbnails have no automatic backfill, per-row lazy loading, headless service or
  sheet-preview rendering. Capture caps individual files at 256 MiB and linked
  documents at 1000; missing/unavailable images never prevent opening CAD.
- TechDraw tables are bounded to 500 rows and one page. Sheet splitting, Indented/Flattened balloon links, automatic placement/recognition,
  CAD-property mappings and stale-publication gates remain open.
- Broader supplier coverage, stock/cutting workflows and ERPNext synchronization
  remain separate increments. Remaining features have no agreed order.
- Advanced material records/APIs, migrations, old-file retrieval and local durable
  recovery journals remain supported compatibility surfaces. Preserve them.

Native acceptance uses Linux FreeCAD 1.1.4 / Python 3.11.14 / Qt 6.8.3. Other
platform/runtime combinations are unverified. Never infer present documents,
sessions or checkout state from earlier evidence. Follow the
[roadmap](docs/development/roadmap.md), [release guide](docs/development/releasing.md)
and [test tiers](docs/development/testing.md); preserve documents and engineering data.
