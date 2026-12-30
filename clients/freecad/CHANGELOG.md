# Changelog

## 0.41.0 — 2026-12-30

- Add the Engineering Changes menu, order-aware revision recovery and active order status.

## 0.40.0 — 2026-12-30

- Group the nine toolbar commands, add fixed-action dropdowns and managed tree shortcuts, and show session, document and recovery hints.

## 0.39.5 — 2026-12-30

- Settle drawing recomputes on verified, privately staged dependencies. Explain which assembly command to resume and offer a new review when only an unsent assembly upload remains.

## 0.39.4 — 2026-12-30

- Verify restored identities before accepting a managed Open. Repair unchanged copies carrying source IDs, avoid interactive format and dependency prompts during reconstruction, and block checkout under a mismatched identity.

## 0.39.3 — 2026-12-15

- Add Recompute Assembly for a managed assembly or one of its linked documents. Recompute dependencies first with each owning document active, then return to the original tab.
- Recompute the working assembly before fresh Upload All and Check In All operations, including affected FrameForge profiles, trims and cutouts.

## 0.39.2 — 2026-12-15

- Preserve native links to shared VarSets as pinned CAD dependencies and omit them from BOMs, component numbering, rigid representations and 3D previews.

## 0.39.1 — 2026-12-14

- Include the FreeCAD browser simplification from 0.38.2.

## 0.39.0

- Add optional revision-managed automatic engineering BOM synchronization on CAD publication, with reusable occurrence exclusions and a published review status. Requires backend 0.9.0 for automatic updates.

## 0.38.2 — 2026-12-14

- Simplify the FreeCAD browser footer to Insert into Assembly and Open. Remove Open As Saved. Checkout actions are available in the ForgePDM Documents menu, and the dock close control hides the browser.

## 0.38.1 — 2026-12-13

- Support native FreeCAD Assembly rigid-group joints in BOM / Mass. Each linked component in the group contributes its own occurrence.
- Include native linear link array instances in BOM review using the exact published pin of the source component. Suppressed instances are omitted.

## 0.38.0 — 2026-12-11

- Reuse one working file per revision for Open, Insert and Check Out. Open As Saved retrieves the exact published configuration.
- Review and publish nested components with Upload All or Check In All. Cancel Check Out All restores and releases owned checkouts across the assembly.
- Choose a fresh working folder when upgrading. Backend 0.8.1 and schema 23 support these operations.

## 0.37.3 — 2026-12-10

- Start raw-material registration from an existing M entry's description and exact physical-material snapshot, then edit and create a separate item.
- Use the account description-language preference automatically for new CAD items, standard/purchased parts, Fasteners and raw materials, without a language prompt.
- Original-description display defaults new-item source language to English; preference changes apply to subsequent registrations.

## 0.37.2 — 2026-12-07

- One Check Out command prepares or renews managed editing, with explicit local-change recovery and stale-snapshot synchronization.
- Insert and Upload offer checkout preparation; guarded native publication rejects stale baselines.

## 0.37.1 — Custom-section frame BOMs

- Ignore ordinary native sketches in assembly BOMs, including sketches with no FrameForge consumer.
- Follow native section-face sources and sketch attachment chains when excluding consumed FrameForge authoring helpers from BOMs and balloon candidates.
- Preserve rejection of unsupported physical geometry, custom helper proxies, cycles and unpinned external dependencies. Exact member snapshot validation remains unchanged.
- Backend 0.8.0 and schema 23 are unchanged.

## 0.37.0 — Workbench preferences

- Centralize account language/workspace and default connection settings.
- Select default drawing presets and report views without rewriting existing tables.
- Default PDF publication on for newly registered documents, retaining per-document overrides and legacy behavior.

## 0.36.1 — Frame balloon picking

- Exclude consumed FrameForge profiles, intermediate trims/cutouts and authoring sketches from automatic balloon picking and attachment evidence.
- Preserve hidden finished members, repeated occurrences and rejection of unregistered physical geometry.
- Backend 0.8.0 and schema 23 are unchanged.

## 0.36.0 — Identical finished frame members

- Automatically group new congruent finished members before P-numbering, with quantity, occurrence evidence and Keep separate review.
- Reuse identical published parts only within the current frame; multiple matches require a target choice and existing P-numbers never merge automatically.
- Preserve exact geometry hashes, pinned material properties and proper occurrence transforms in version-3 intents/version-2 manifests; retain legacy recovery.
- Split diverging automatic groups while unchanged members retain their published identity. EBOM and drawing updates remain explicit.
- Requires backend 0.8.0 capability; schema 23 is unchanged.

## 0.35.0 — Consolidated frame publication

- Reuse unchanged member snapshots automatically; review changed membership and explicit synchronization together.
- Replace per-member checkout prompts with atomic backend acquisition and receipt-fenced release of retained frame checkouts.
- Add changed-row filtering, bulk material/action choices, publication labels and formatted fabrication lengths.
- Requires backend 0.7.0 for new publications; existing version-1 recovery remains supported.

## 0.34.1 — Checkout working-copy resolution

- Reuse matching open working copies for checkout and cancellation; require an explicit choice for multiple copies or different source snapshots.
- Resolve duplicate native document labels using the active-document marker and retained row identities; distinguish snapshots from working copies in PDM status.
- Preserve unsaved edits on checkout renewal and separate optional external-component update review from strict FrameForge BOM/publication validation.

## 0.34.0 — Web 3D preview generation

- Generate exact-source, bounded GLB previews for new native and frame publications, enabled by default with a preference switch.
- Preserve physical occurrences, transforms and managed identities; freeze preview sidecars for recovery and keep preview failures separate from CAD success.
- Requires backend 0.6.0/schema 23 for preview storage and web inspection; older snapshots remain unchanged.

## 0.33.0 — Shared BOM numeric formatting

- Add Workbench preferences for 0–6 decimal places and optional trailing zeros, with a live example.
- Format supported lengths, quantities, mass and plain numeric angles consistently without changing source precision.
- Freeze each table’s chosen format in version 8; keep older tables readable, offer explicit preference adoption and preserve linked balloons.

## 0.32.3 — Frame skeletons in native assembly BOMs

- Exclude native sketches consumed by supported FrameForge features from assembly BOM members, allowing reviewed synchronization of skeleton-driven frames.
- Keep unrelated sketches and custom sketch proxies behind the existing adapter guards; preserve explicit EBOM and frozen drawing-table updates.

## 0.32.2 — Fasteners 0.6.03 compatibility

- Support chamfer angle, pitch/start count and pin surface/tolerance in exact Fasteners geometry, with backend 0.5.2 capability checks.
- Keep unchanged bolt/nut/washer associations compatible; restrict future parameter errors to affected objects and identify the missing fields.
- Preserve tolerance fit-letter case in catalog identity and purchasing descriptions; read generator provenance from namespaced manifests.

## 0.32.1 — Frame project inheritance and native tree display

- Ask for the project only at initial assembly registration; inherit the master project for new frame members on later publications. Requires backend 0.5.1.
- Show managed member numbers, standard occurrence labels and descriptions inside Assembly/group containers and rigid frame representations.
- Project new labels immediately without changing saved source bytes; retain FrameForge identities, PID and model references.

## 0.32.0 — Managed FrameForge frames

- Publish editable A masters and reviewed P member snapshots atomically with materials, finished mass and configured PDFs.
- Preserve exact derivations, persistent member identities, explicit grouping and lost-response recovery.
- Support reviewed EBOM quantities, historical retrieval, rigid frame insertion/updates, member status and explicit PID balloon conversion.
- Requires FrameForge 0.2.1 and backend 0.5.0/schema 22 for managed publication.

## 0.31.0 — FrameForge member inspection (first integration increment)

- Add offline read-only review of finished FrameForge 0.2.1 members and fabrication data.
- Resolve modeling chains conservatively and stage standalone member geometry from exact saved sources.
- Member publication, P-item mapping, EBOM and drawing integration remain under development.

## 0.30.0 — Contextual PDM status hover

- Explain lifecycle, checkout, independent local changes, server updates and next
  actions when hovering over the PDM status column, with full descriptions and local times.
- Keep stale availability unconfirmed, escape rich text and move raw snapshot
  diagnostics out of ordinary hover. Preserve other columns and existing commands.
- Use backend 0.4.1 status access hints; older servers leave editing access unconfirmed.

## 0.29.7 — Non-blocking checkout notices

- Report successful checkout/renewal in the FreeCAD Report view without a modal dialog.
- Keep an acquired checkout when unsaved snapshot edits defer working-copy preparation;
  preserve the document and report that state without treating it as a failed operation.

## 0.29.6 — Resolve unique balloon links before showing problems

- Retry authorized automatic links when opening Check BOM Balloons, clicking
  Recheck and obtaining an editable drawing checkout, without requiring another
  arrow movement or geometry event.
- Show the remaining ambiguity reason instead of an obsolete geometry-change
  message. Preserve manual links, read-only diagnostics and frozen PDF validation.

## 0.29.5 — Preserve modified source documents during snapshot updates

- Allow selected occurrences to adopt a reviewed same-revision server snapshot
  while keeping their old source documents and unsaved edits open and unchanged.
- Keep the saved-parent, checkout, exact-reference and structural guards;
  BOM synchronization still rejects unsaved component geometry.

## 0.29.4 — Refresh resolvable automatic BOM balloons

- Retry existing automatic links after geometry/view changes and before new
  Upload, Check In and assembly graph snapshots; uniquely identified arrows
  relink without a chooser.
- Leave ambiguous/missing targets for user review; preserve manual/literal links,
  checkout and permission guards, read-only inspection and frozen-intent recovery.

## 0.29.3 — Support embedded TechDraw welding symbols

- Validate native welding tiles' embedded SymbolIncluded SVGs before accepting
  their SymbolFile source paths, including when the original SVG is unavailable.
- Preserve embedded symbol bytes through managed configuration reconstruction;
  reject missing, oversized, unsafe or externally dependent SVGs and unrelated assets.
- Restore weld rendering from exact embedded SVGs in owned configuration copies,
  compensating for FreeCAD 1.1.4's dependence on the original SymbolFile path.

## 0.29.2 — Focus the password when logging in

- Open the Connect to ForgePDM dialog with keyboard focus in Password.

## 0.29.1 — Restore the browser dock tab group

- Restore the browser's saved Qt dock position before adding it to the window,
  preserving its Model/Tasks tab group after a normal FreeCAD restart.
- Default to the native Model/Tasks area when no saved position exists; retain
  saved floating/custom layouts and the ability to move the browser.

## 0.29.0 — Automatic drawing PDFs with CAD publication

- Add a remembered Automatic Drawing PDFs option per document for all TechDraw pages.
- Upload and Check In store native CAD, PDFs and exact source links atomically;
  Upload retains checkout and Check In releases it after successful publication.
- Stop before native publication on PDF errors; recover frozen bundles after lost
  responses without duplicates or discarding newer local edits.
- Apply the option to graph publication steps and recover them before re-rendering.
- Initialize the native camera wrapper for previews in a fresh FreeCAD profile.
- Requires backend 0.4.0 for enabled automatic publication; existing CAD-only and
  manual PDF workflows remain compatible.

## 0.28.2 — Settle drawing saves and keep mass refresh read-only

- Recompute dimension changes queued after TechDraw background calculations before
  saving, uploading/checking in or completing a retrieved configuration. Bound retries
  and reject unsettled drawings before saving/uploading them.
- Read native material density without the mutable getter that marks solids as
  changed during background mass refresh, retaining density and assignment checks.
- Restore clean upload previews and PDF-source readiness for SheetMetal drawings.

## 0.28.1 — Preserve uploaded drawing sources on checkout

- Keep clean working-copy bytes unchanged when obtaining or renewing checkout.
- Save actual edits and updated tree labels as before; preserve exact uploaded
  source checks for PDF publication and local status.

## 0.28.0 — Managed editing sessions

- Preserve checkout provenance and incoming references with separate editable documents.
- Adopt saved local component generations and reconcile deleted Fasteners members.
- Add reviewed Cancel Check Out with recovery copies and fenced replay.
- Publish assembly dependencies child-first with durable graph recovery.
- Add browser Open for Editing and cancellation actions.

## 0.27.0 — Insert complete rigid components

- Add Insert into Assembly in the browser for exact uploaded parts and assemblies.
- Include external Fasteners with a native rigid representation, preserving source
  layout, attachments and bytes. Count one assembly occurrence in the parent BOM.
- Resolve component identity for tree labels and balloons, and rebuild representations
  during guarded component replacement. Keep save/upload and BOM review explicit.

## 0.26.0 — Stable automatic-balloon geometry evidence

- Fingerprint supported OCCT geometry with versioned numeric normalization and
  removal of transient kernel flags, retaining topology, placement and shape data.
- Use version-3 automatic bindings and format-7 tables; retain legacy readers and
  reject unknown profiles. Real geometry/revision/arrow/view changes still block PDF
  publication. Explicit relinking upgrades old attachments; inspection never does.

## 0.25.0 — Highlight drawing balloon problems

- Add Check BOM Balloons with numbered red page markers and a modeless list of
  affected balloons, validation reasons, selection and the existing link workflow.
- Recheck after drawing edits/relinking; keep diagnostics offline and read-only.
  Markers are viewport widgets, excluded from native drawing data and PDF output.
- Explain changed arrow, view scale/orientation and component geometry evidence.

## 0.24.4 — Refresh saved component paths

- Refresh external component links on ordinary ForgePDM saves and writable Save As
  copies, preserving their targets and placements after a document changes folder.
- Keep upload validation strict: genuine target changes and unresolved links still
  prevent publication. No backend/schema change.

## 0.24.3 — Concise balloon component choices

- Remove the redundant CAD occurrence label from automatic balloon choices; keep
  the item number, revision, BOM position and frozen description.

## 0.24.2 — Descriptions in balloon component choices

- Show the frozen BOM description alongside the item, revision and position when
  choosing among overlapping components; fall back to the item name when absent.

## 0.24.1 — Projection-group balloon page validation

- Recognize projected source views through their owning page's projection group
  for both balloon linking and PDF preflight; retain cross-page/document rejection.

## 0.24.0 — Automatic balloon attachments

- Resolve normal TechDraw balloon placement and arrow movement to managed component
  geometry and frozen Direct BOM Positions; prompt for overlapping candidates.
- Keep manual fallback, separate undo transactions and authorization guards.
- Persist version-2 attachment evidence in format-6 tables and validate PDF input.

## 0.23.0 — Linked TechDraw BOM balloons

- Link existing native balloons explicitly to frozen Direct BOM entries using
  the existing BOM Position, preserving leader placement and style.
- Update table and balloon text atomically; unresolved targets display `?` and
  require explicit reconciliation. Sorting/localization retain exact links.
- Persist native links/expressions offline with format-5 tables; older addons
  refuse table edits they cannot maintain. Existing unadopted drawings stay intact.
- Check adopted frozen links before ForgePDM PDF rendering; preserve prior PDFs
  and publication recovery. No backend/schema change.

## 0.22.2 — TechDraw BOM sorting

- Add Sort by and ascending/descending controls, defaulting new tables to item number.
- Sort BOM position, displayed description, quantities or masses; keep missing values last and indented subtrees together.
- Persist sorting in drawing/layout presets while preserving source evidence, positions and custom notes.
- Sorted tables use saved format 4; older tables retain their original order until explicitly changed. Backend/schema unchanged.

## 0.22.1 — Localized native-tree Fasteners descriptions

- Show each embedded or linked Fastener's exact associated S revision description in the native tree.
- Follow the browser/BOM description language with approved translations and original fallback; retain explicit local source edits.
- Show the full Description cell in a hover tooltip, including when the column is narrow.
- Keep assembly checkout/status ownership and native document properties unchanged; changed or unassociated Fasteners show local parameters.
- Backend 0.3.3 adds optional language resolution to the existing bounded status query; schema remains 20.

## 0.22.0 — One revision description

- One description and translation editor per revision, with legacy text retained as history.
- Allow manual P component descriptions without material; material assignment remains explicit.
- Requires backend description model 2 / schema 20 for the unified workflow.

## 0.20.1 — Refresh retained native command handlers

- Resolve the current command implementation before starting a workflow when
  FreeCAD retains a toolbar/menu callback across a live module reload. Preserve
  instance state, documents and session; do not start an outdated Check In flow
  that omits the new preview payload.
- Test retained callbacks and the actual registered Check In entry point,
  separately from directly constructing a command class.

## 0.20.0 — Shared isometric snapshot previews

- Generate optional 384px isometric PNGs after native save, preserving camera,
  selection, visibility, animation settings and original file bytes.
- Attach previews to exact uploaded/check-in files; immutable server associations
  reject changed intent. Pending check-in previews survive retry and lost responses.
- Show the selected snapshot's authorized preview in the native browser and web
  interface. Missing previews never prevent opening CAD. Existing uploads are not
  automatically opened, saved or backfilled.
- Requires backend 0.1.2/schema 18 for previews. Prior CAD/recovery contracts remain.

## 0.19.1 — Repository and contributor cleanup

- Replace obsolete installation/status text with canonical current user,
  operations and contributor guides; package those guides with working links.
- Archive phase plans and development chronology, remove unused prototype inputs,
  and consolidate portable native validation scripts without changing PDM rules.
- Add documentation/version/package checks and reviewable artifact automation.
- Correct source metadata and apply owner-approved LGPL-2.1-or-later Workbench /
  AGPL-3.0-or-later server licensing and public maintainer contact. Catalog
  distribution remains separate. Backend/schema compatibility unchanged.

## 0.19.0 — Shared engineering BOM report views

- Add Direct, Indented and Flattened reports shared by the backend, FreeCAD and
  web viewers and TechDraw tables. Preserve exact revision pins and quantities.
- Show quantities per immediate parent and per root assembly, root extended
  masses, rolled-up subassembly mass, incomplete totals and CAD estimate markers.
- Keep CAD synchronization as a reviewed direct-BOM operation. Remember drawing
  view in layouts and freeze report values in saved tables; isolate row notes by
  view and full occurrence identity. Preserve custom titles and omit the footer.
- Require the updated backend report endpoint. No database migration.

## 0.18.1 — Editable TechDraw BOM title

- Edit the full drawing BOM title, with optional item/revision placeholders or a
  blank title. Preserve it in the drawing and reusable layouts; older layouts
  retain the original default title.
- Remove the generated footer from new and explicitly updated tables. Existing
  saved drawings retain their frozen contents until explicitly updated.

## 0.18.0 — Customizable TechDraw engineering BOM tables

- Add Drawing BOM in BOM and publishing: direct stored-EBOM rows, editable column
  layouts, reusable local presets, custom row text and explicit update/placement.
- Embed frozen values and self-contained SVG in a native TechDraw symbol. Preserve
  exact source revision pins and drawing data through save/retrieval/PDF export.
- Revalidate checkout, edit access, source token and GUI target before changing
  local CAD. Do not automatically upload, check in or synchronize BOMs.
- Add a consistent read-only drawing report endpoint; schema remains 17.

## 0.17.0 — Persistent browser and opening shortcuts

- Remove Name from opening results; keep number, description, revision and lifecycle.
- Keep one modeless dockable browser open alongside CAD, with one-click All Items,
  Recent Items, Favorites and My Checkouts tabs and in-place history selectors.
- Store local account/server-scoped favorites and exact recent snapshot IDs;
  resolve current permissions on refresh and label expired checkouts.
- Preserve dirty documents, exact component pins, explicit checkout and existing
  command IDs. Clear protected UI on session changes; no backend/schema change.
- Document shared FreeCAD/web thumbnails as a future implementation. Native
  assembly insertion remains in FreeCAD's tools for this increment.

## 0.16.0 — One-window search and opening

- Search as you type, P/A/S filters, result paging, revision/snapshot selectors
  and Enter/double-click opening in one asynchronous native window.
- Reuse a configured workspace per server/account. Add Set Workspace to the
  Session menu and Change inside Open; retain existing document workspaces.
- Activate already-open exact snapshots without overwriting local edits. Open
  other snapshots separately and show success in the status bar.
- Preserve exact component pins, explicit checkout and existing command IDs.
  No backend/schema changes. See docs/freecad-open-browser.md in the source repo.

## 0.15.0 — Checkout fencing and revision recovery

- Require exact checkout ID/version on ordinary upload, manifest and check-in;
  protected routes fail explicitly against older servers.
- Recover revision creation with durable, credential-free local intent and an
  actor-scoped server operation result; retain the prepared working-copy path.
- Backend schema 17 adds revision operation records. Read-only recovery diagnostics
  report storage integrity, unreferenced candidates and incomplete native uploads.
- Checkout duration, lifecycle rules and explicit BOM synchronization are unchanged.

## 0.14.0 — BOM review and mass presentation

- Display mass with at most three decimals in FreeCAD and web, preserving full
  calculation/publication precision. Positive sub-threshold values show <0.001.
- Open a persistent expandable published BOM viewer with asynchronous loading
  and newer-revision notices. Prepare CAD changes in the same window with all
  supported components included by default and optional occurrence selection.
- Apply a combined review in one action; confirm removals/custom-line replacement,
  skip exact no-ops and refresh published BOM/mass in place. Preserve snapshot,
  checkout, exact revision and concurrency guards. No automatic upload/BOM writes.

## 0.13.0 — Workbench organization

- Reduce the main toolbar to nine actions and group the menu by workflow.
- Add Manage Component with explicit snapshot/revision/item choices; preserve
  all previous command IDs and replacement safety checks.
- Give every command distinct vector artwork. Add fastener tree context access
  and document/series/selection activation guards.


## 0.12.0 — 2026-11-09

- Activate each retrieved component before recomputing, so SheetMetal unfolds
  resolve document-local subobject references correctly in assembly downloads.

- Show backend assembly mass totals in Show BOM using exact stored revision pins,
  nested quantities and published P/S mass sources. Show missing reasons and a
  known subtotal when incomplete; identify CAD fastener estimates.
- Requires the assembly-mass backend API; schema remains 16.

## 0.11.0 — 2026-11-07

- Estimate missing S fastener mass from a valid native solid and an explicit
  reference density for its selected material; label source and thread detail.
- Add optional manual grams per piece in fastener registration and the web
  Description tab, with checkout/concurrency checks and source-preserving audit.
- Reuse saved manual/estimated masses and preserve Released revisions. Supplier
  lookup may upgrade Working estimates; unknown materials/invalid solids stay
  unavailable. No schema migration beyond 16; assembly totals remain future work.

## 0.10.0 — 2026-11-07

- Automatically retrieve verified supplier reference mass when registering supported
  S fasteners; reuse saved revision mass during association. Missing data or supplier
  outages do not block registration. Backend migration 16 required.
- Add exact-specification supplier CSV import and a simple S mass/provenance web view.
  Released revisions stay unchanged; assembly mass totals remain future work.

## 0.9.1 — 2026-11-07

- Upgrade matching legacy description metadata during upload/check-in preparation,
  applying the saved physical material and generating native mass evidence.
- Rebuild missing mass metadata in matching v2 working copies without replacing
  conflicting local material edits.

## 0.9.0 — 2026-11-07

- Register raw materials in one native dialog with description and physical material;
  link existing M entries with curator/checkout protection.
- Apply native density snapshots on P parts, calculate final-solid mass and refresh
  it after owned-document geometry recompute and before publication.
- Preserve source-pinned mass through atomic upload/check-in and portable retrieval.
  Existing description-only entries and assembly descriptions remain supported.
- Requires backend migration 15. Managed density cache cards do not overwrite
  original FreeCAD material cards; FEM/thermal models are not synchronized.

## 0.8.1 — 2026-11-07

- Replace manufacturing-input prompts with M-only material selection for P parts
  and free-text descriptions for A assemblies.
- Add one Description tree column beside existing PDM status.
- Persist revision-bound descriptions through atomic native publication and
  configuration retrieval. Preserve historical material/BOM records.
- Requires backend migration 14 for the simple description workflow.

## 0.8.0 — 2026-11-07

- Assign catalog M/S manufacturing inputs to Working P/A revisions.
- Calculate selected-solid mass from pinned material density, preserving multiple materials.
- Embed revision-bound evidence for atomic upload/check-in; detect conflicting web edits.
- Requires backend migration 13 for material workflows; existing commands remain supported.

## 0.7.4 — 2026-11-05

- Register all S items in the shared Standard Parts Library without a project
  prompt, including Fasteners registration and native purchased-part uploads.
- Require shared-library backend capability and maintainer rights before
  registration. Existing library parts remain reusable by readers.
- Requires backend migration 12; existing item/revision/BOM identities are retained.

## 0.7.3 — 2026-11-05

- Replace fastener material/grade/finish text prompts with one controlled selection
  form, dependent mechanical/finish options and an extended-options view.
- Generate uppercase catalog name/description in TYPE MATERIAL FAMILY NORM
  DIMENSION GRADE FINISH order. Show the complete name before registration;
  require explicit classification for unrecognized standards.
- Preserve legacy catalog text and specification values. Generic purchased-item
  registration remains available when there is no Fasteners geometry schema.

## 0.7.2 — 2026-11-05

- Add Change Standard Part Association for selected direct Fasteners objects.
  Choose an existing matching S specification or register another grade/material/
  finish; retain occurrence UUIDs, geometry, placements and unselected associations.
- Require an owned Working assembly checkout and recheck it after review.
  Changes are undoable and remain local until explicit Upload and BOM review.

## 0.7.1 — 2026-11-05

- Accept qualified local Fasteners attachment paths produced by native Assembly
  selection, such as Body002.Hole.Edge5. Validate the full path against a non-null
  shape; preserve exact external-link pins and the existing external adapter limits.

## 0.7.0 — 2026-11-05

- Add S-numbered standard/purchased items and metadata-only registration.
- Resolve Fasteners catalog associations during Upload and Check In, with grouped
  confirmation, missing-item registration, exact revision pins and edit detection.
- Preserve embedded occurrence evidence and managed external attachments; include
  associated fasteners in explicitly reviewed mixed BOM proposals.
- Require backend migrations 10–11 and Fasteners integration capability.
- See docs/standard-parts.md for validated versions and unsupported cases.

## 0.6.6 — 2026-11-03

- Add Publish Drawing PDFs: review selected TechDraw pages, render an isolated
  verified native snapshot and publish one immutable PDF per page. Require an
  owned Working checkout; preserve the original documents and checkout.
- Retain frozen PDFs and a credential-free operation journal for safe retry after
  response loss. Requires backend drawing-publication support and migration 9.
- Add web Drawings preview/download, publication history, exact source details
  and newer-native-snapshot warnings. Publication is separate from native check-in.

## 0.6.5 — 2026-11-03

- Support TechDraw SVG templates proven embedded and self-contained in native
  FCStd snapshots. Preserve page/title/dimension data and restore without the
  uploader's original template file. Keep other external-asset guards intact.
- Settle native TechDraw background projection before saving managed/retrieved
  snapshots; exclude drawing documentation from assembly BOM quantities.
- Distinguish local CAD validation failures from uncertain server writes, while
  retaining clear warnings about earlier successful operations.

## 0.6.4 — 2026-11-03

- Add Refresh PDM Status and an ephemeral native-tree column for checkout owners,
  released revisions, newer revisions and per-occurrence newer snapshots. Colored
  badges/text/tooltips preserve native icons, CAD labels and document clean state.
- After explicit activation, refresh in the background every 60 seconds and after
  PDM commands. Handle stale/offline results and clear private data on logout or
  account changes. Requires the additive authorized backend batch-status endpoint.

## 0.6.3 — 2026-11-03

- Add Update Selected Components from Server for reviewed same-revision snapshot
  replacement in owned clean uploaded Working assemblies. Preserve occurrence
  identities, labels, placements and unselected targets; check joints and rollback
  failures. Recheck original pins, parent bytes and lease after review. Leave the
  assembly modified for inspection and separate explicit check-in.

## 0.6.2 — 2026-11-03

- Add Update from Server to compare the active managed revision with its latest
  native upload and open a reviewed verified copy, preserving original documents
  and incoming assembly links. Block dirty/unuploaded local changes and pending
  check-in recovery; report newer revisions without automatically adopting them.

## 0.6.1 — 2026-11-02

- Extend atomic check-in to assemblies and external-reference parts. Publish
  exact occurrence/revision/dataset/file pins together with native bytes, audits
  and fenced checkout release. Preserve these pins through retries and recovery.
- Use an explicit manifest endpoint so older servers cannot ignore references.
  Update/restart the backend with the addon; no legacy check-in fallback.
- Validate real nested native AssemblyLink occurrences, generated child links,
  lost responses and retained unsaved edits in isolated FreeCAD/HTTP tests.

## 0.6.0 — 2026-11-02

- Eligible part check-in now uses one fenced, replayable backend operation.
  Persist a credential-free journal and immutable snapshot to recover timeouts,
  interrupted transfers and local ledger failures without duplicate datasets.
- Recheck exact checkout ID/version after upload; preserve original pending
  snapshots and require explicit restart when their lease is superseded.
- Assemblies and parts with external references retain the existing multi-request
  check-in path pending the next Phase 5 increment. Update the backend together
  with this addon; no automatic downgrade to legacy part check-in is performed.


## 0.5.8 — 2026-11-02

- Add Replace Component with item-number/name search, explicit revision and
  snapshot selection, and whole-object mapping across different items/names.
- Share occurrence selection, checkout/lifecycle guards, review, placement/joint
  preservation and rollback with Replace with New Revision. Keep that shortcut
  restricted to newer revisions of the same item.
- Update item labels without changing occurrence UUIDs. Save/upload and reviewed
  engineering BOM synchronization remain separate actions.


## 0.5.7 — 2026-11-02

- Add Replace with New Revision for reviewed direct component occurrences.
  Choose the newer revision and uploaded native snapshot explicitly.
- Retain link objects, placements, occurrence UUIDs and valid joint references;
  roll back local replacement failures. Require a clean Working parent and owned
  checkout. Save/upload and BOM synchronization remain separate actions.


## 0.5.6 — 2026-11-02

- Create next revisions in distinct FreeCAD documents from verified saved copies.
  Existing live assembly links keep the original revision and geometry.
- Require a clean source at the latest Released revision; preserve historical
  documents and reject source changes during preparation.
- Show BOM reports newer component revisions without replacing pinned revisions.
  Preserve indentation when displaying nested BOM text.


## 0.5.5 — 2026-11-02

- Synchronize native assembly BOMs from direct parts and AssemblyLink
  subassemblies. Exclude generated subassembly children from parent quantities.
- Preserve exact revision pins, repeated occurrence quantities, snapshot checks
  and explicit selection/review. Subassemblies own their independent BOMs.


## 0.5.4 — 2026-11-02

- Rebase native AssemblyLink references through their LinkedObject property;
  FreeCAD's inherited setLink Python binding fails for this native type.
- Use native property assignment when restoring pinned AssemblyLink targets.


## 0.5.3 — 2026-11-02

- Project native subassembly generated child labels from the exact linked source
  occurrences instead of assigning the subassembly identity to every part.
- Allocate a parent occurrence for the AssemblyLink itself and observe native
  subassembly insertion for deferred label refresh.


## 0.5.2 — 2026-11-02

- Accept whole-object native `Assembly::AssemblyLink` references during upload,
  path rebasing and pinned reconstruction. Keep subelement/array rejection.
- Native subassembly BOM synchronization remains outside the current direct
  App::Link BOM adapter.


## 0.5.1 — legacy component retrieval after tree-label projection

- Recompute loader-created occurrence metadata before saving reconstructed
  documents. A successful GUI save alone does not clear FeaturePython Touched.
- Keep the strict saved-state guard; genuine unresolved touches still prevent
  completion. Preserve legacy blobs and historical occurrence labels/identities.

## 0.5.0 — persistent tree occurrence labels

- Show managed component links as ITEM-REVISION|OCCURRENCE with persistent UUIDs,
  parent/revision-scoped numbering and retained allocation history.
- Preserve surviving indices after deletion and allocate fresh identities/numbers
  for copied links. Keep names, reference pins and BOM quantities independent.
- Add Refresh ForgePDM Tree Labels; project labels during upload and owned
  retrieval, and after insertion under a previously verified owned checkout.

## 0.4.3 — clean state after configuration retrieval

- Save reconstruction metadata/link changes through FreeCAD's GUI document save,
  preventing downloaded components from retaining a false unsaved-change flag.
- Keep genuine edits blocked during BOM synchronization and retain modified
  documents on failed reconstruction. Identify the affected component in errors.

## 0.4.2 — native Assembly BOM support

- Accept a single native Assembly container with direct whole-object App::Link
  components; exclude its standard joint group and Joint/GroundedJoint objects.
- Reject nested local assemblies, stray links and unknown proxies/types with
  object-specific explanations. Keep pinned component verification and review.

## 0.4.1 — check-in and toolbar fixes

- Remove the change-note prompt from check-in. The updated backend accepts
  check-in without a note and preserves an existing revision note when omitted.
- Refresh command activation when asynchronous workflows start and finish so
  toolbar/menu actions recover after success, cancellation and errors.

## 0.4.0 — reviewed engineering BOM synchronization

- Add occurrence selection and BOM replacement review to Show ForgePDM BOM.
- Count supported external links and repeated internal links by exact revision;
  keep linked subassemblies as direct components rather than flattening them.
- Verify uploaded assembly/component snapshots before review and before writing.
- Reject stale BOM snapshots and replaced checkout leases in one server transaction.
- Preserve manual lines until explicit replacement consent; never retry uncertain writes.
- Distinguish CAD dependencies from engineering components during retrieval.
- Requires the additive Phase 4 synchronization API; schema remains version 6.

## 0.3.0 — managed workspace and pinned CAD references

- Give each command its own original SVG icon, matching the Workbench palette.
- Fork source and next-revision files into isolated managed working copies.
- Upload verified snapshots with immutable exact dependency manifests.
- Retrieve nested whole-object App::Link configurations through verified cache,
  relative path rewriting and GUI document/object validation.
- Preserve dirty local files; reject inaccessible, corrupt or mismatched graphs.
- Keep engineering BOM synchronization and atomic check-in for later phases.
- Requires the additive Phase 3 backend manifest API and migration 6.

## 0.2.0 — connectivity and catalog browsing

- Run all HTTP requests and file transfers in a worker, with GUI-thread
  continuations, progress, cooperative cancellation and no automatic retries.
- Remember server URL, username and request timeout without storing passwords
  or bearer tokens; clear expired/revoked sessions and provide recovery messages.
- Select authorized projects by number/name and browse items and historical
  revisions through additive, permission-filtered catalog API endpoints.
- Keep existing command IDs and authoritative PDM editing rules unchanged.

## 0.1.0 — development preview

- Migrate existing commands to the modern `freecad.forgepdm` namespace.
- Add standalone ZIP packaging, offline manifest checks and original SVG icon.
- Preserve command IDs, document metadata and backend API requests.
- Prompt for a writable copy when uploading a read-only document, such as a
  bundled FreeCAD example inside an AppImage; report save failures with the path.
- Explain project IDs versus project numbers, reject malformed IDs before item
  creation, and display readable API validation messages instead of raw errors.
- Actual FreeCAD GUI validation and public distribution approval remain pending.
