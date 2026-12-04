# Troubleshooting

Keep open edits, workspaces and operation journals while diagnosing a failure.
Do not create a duplicate item to work around an uncertain upload. Start with the
symptom below; [server recovery](../operations/server.md#recovery) owns the restore
and integrity procedure.

## Connection, installation and editing

| Symptom | Next step |
|---|---|
| Cannot connect or sign in | Check the configured server URL and `/health`, account state and timeout. Expired/revoked sessions need a new login. An administrator can reset local passwords. |
| Addon loads twice or fails after an upgrade | Check `App.getUserAppDataDir()` for the active FreeCAD profile. Keep one namespaced `Mod/ForgePDM` installation there; replace the folder after preserving work and backing it up. See [installation](install.md). |
| Open is unavailable | Select a revision with an uploaded native CAD snapshot. Historical selections do not fall back to another upload. |
| Workspace is rejected | Use a writable local root for the intended server/account. Preserve its ledgers/cache; do not edit them manually. See [workspaces](freecad.md#browse-and-choose-a-workspace). |
| The document is a snapshot or editing is rejected | Use **Open for Editing…** or **Check Out / Renew** to prepare a managed Working copy. Finish active CAD edit mode. Released content needs a new revision. |
| Several copies of the same revision are open | Choose the intended working copy/snapshot explicitly. Different exact pins remain separate; renewal preserves unsaved edits. See [managed editing](freecad.md#managed-editing-component-updates-and-cancellation). |
| Checkout succeeded but no editing copy was prepared | Read the Report view. An unsaved retrieved document is preserved; preparing a separate working copy can be deferred. |
| A reviewed proposal became stale | Reload and review current leases, snapshots, permissions and source evidence. Prepare another proposal rather than blindly repeating a stale write. |
| Upload/check-in/revision/PDF response was lost | Retry the same command to resolve its original durable operation. Preserve newer local edits and journals. Recover pending Upload through Upload, and pending Check In through Check In. |
| Cancel Check Out is blocked | Resolve pending publication first. Review affected parents/joints and access; cancellation keeps recovery copies and does not remove uploaded history. |

## BOMs, drawings, previews and frames

| Symptom | Next step |
|---|---|
| CAD-to-BOM preparation reports unsaved changes | Save/upload the changed managed components and parent, then review **BOM / Mass… → Update from CAD**. Checkout does not discard or adopt unsaved component edits. |
| Assembly mass is incomplete | Inspect missing density, S mass evidence or unresolved subassembly BOMs. Unknown mass is not zero. See [mass](materials.md) and [BOM rollups](bom.md#mass). |
| Flattened drawing generation is blocked | Complete stored BOMs for empty/unresolved subassemblies. A partial structure cannot generate a complete flattened drawing. |
| A drawing still shows older quantities, descriptions or formatting | Explicitly update it through **Drawing BOM…**. The stored BOM, frozen table and published PDF are separate snapshots. See [drawings](drawings.md). |
| A balloon shows ? or blocks PDF publication | Use **Check BOM Balloons…** and **Link selected…** for remaining ambiguous/missing targets. Keep the page outside its own model view source. See [balloon repair](drawings.md#find-balloons-that-need-repair). |
| PDF generation fails during Upload / Check In | Correct the drawing/export problem and retry the same command. Automatic CAD/PDF publication retains checkout on failure. See [drawing publication](drawings.md#publish-pdfs-automatically-with-cad). |
| A preview is missing | CAD can still open. Previews belong to exact uploaded files; older snapshots are not backfilled. Save dependencies before another publication and inspect preview warnings. See [thumbnails](freecad.md#snapshot-previews) or [3D previews](web-3d.md). |
| A hollow custom FrameForge section is rejected | A multi-loop sketch is a compound of wires. Supply a planar face with holes in local XY; see [custom sections](frameforge.md#hollow-custom-sections). |
| Frame staging says to save the master | Exit edit mode, recompute and save through the normal FreeCAD/ForgePDM GUI command. Native joint/HLR work may still be touched after a raw script save. Re-run member review; dirty geometry guards still apply. |
| Frame part mappings no longer agree with a drawing | Publish members, review the engineering BOM, then update the frozen table/balloons. See [frame drawing sequence](frameforge.md#bom-drawings-and-assemblies). |

## FreeCAD 26.3 drawing export

The Linux 26.3 AppImage can crash in native TechDraw PDF export when a newly created
page's drawing tab has never been displayed. Open that page before exporting.
This reproduces without ForgePDM; the same probe passes on 1.1.4. Normal ForgePDM
saved-snapshot automatic/manual PDF export passed the recorded audit, which does
not certify every native page state. See [runtime evidence](../validation/freecad-26.3-compatibility-2026-12-04.json).

After a crash, preserve recovered edits and inspect any pending operation before
starting another publication. No upstream binary fix is installed by a documentation
update. The [isolated reproducer](../../clients/freecad/tools/validation/freecad_26_3_pdf_probe.py)
is for a disposable test process, not an engineering session.

## Report a problem

Include the command/action, item/revision, addon/backend versions, FreeCAD/Python/Qt
runtime, full error text and whether the document is a snapshot or working copy.
Keep credentials, tokens and private CAD out of reports. See [contributor guidance](../../CONTRIBUTING.md).
A read-only `forgepdm recovery-report` checks database/blob integrity without
removing data; run it with writers stopped as described in [operations](../operations/server.md#recovery).
