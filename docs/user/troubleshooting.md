# Troubleshooting

Preserve edits, workspaces and operation journals. If a publication result
is uncertain, retry the same command before creating another item.

## Connection, installation and editing

| Symptom | Next step |
|---|---|
| Cannot connect or sign in | Check the configured server URL and `/health`, account state and timeout. Expired/revoked sessions need a new login. An administrator can reset local passwords. |
| Addon loads twice or fails after an upgrade | Check `App.getUserAppDataDir()` for the active FreeCAD profile. Keep one namespaced `Mod/ForgePDM` installation there. Replace the folder after preserving work and backing it up. See [installation](install.md). |
| Open is unavailable | Select a revision with an uploaded native CAD snapshot. **Open** uses the selected revision. **Uploaded CAD** selects the preview. |
| Workspace is rejected | Use a writable local root for the intended server/account. Keep its ledgers and cache intact. See [workspaces](freecad.md#browse-and-choose-a-workspace). |
| The document is labelled “as saved” | Open the revision with **Open** in the browser, then **Check Out** to edit the working file. |
| Several tabs show the same revision | Check the historical label and workspace path. Ordinary Open within one working cache activates the same file. See [managed editing](freecad.md#managed-editing-component-updates-and-cancellation). |
| Your checkout exists but its file is missing | Use the workspace where you edited the item. Explicit recovery from the latest upload is available if that workspace is unavailable. |
| A reviewed proposal became stale | Reload and review current leases, snapshots, permissions and source evidence. Prepare a fresh proposal. |
| Upload/check-in/revision/PDF response was lost | Retry the same command to resolve its original durable operation. Preserve newer local edits and journals. Use **Upload** for a pending upload and **Check In** for a pending check-in. |
| Check In All asks you to recover the original graph publication | Resume **Upload All…** in the same workspace. [Review the recovery options](freecad.md#recover-an-interrupted-publication) before checking in. |
| A copied assembly shows source drawing numbers or fails PDF publication | [Check the copied drawing and its PDF setting](save-as.md#before-publishing-a-copied-drawing). |
| Cancel Check Out is blocked | Resolve pending publication first. Review parent assemblies, joints and permissions. Cancellation keeps recovery copies and uploaded history. |

## BOMs, drawings, previews and frames

| Symptom | Next step |
|---|---|
| CAD-to-BOM preparation reports unsaved changes | Save/upload the changed managed components and parent, then review **BOM / Mass… → Update from CAD**. Checkout does not discard or adopt unsaved component edits. |
| Assembly mass is incomplete | Inspect missing density, S mass evidence or unresolved subassembly BOMs. Unknown mass is not zero. See [mass](materials.md) and [BOM rollups](bom.md#mass). |
| Flattened drawing generation is blocked | Complete stored BOMs for empty/unresolved subassemblies. A partial structure cannot generate a complete flattened drawing. |
| A drawing still shows older quantities, descriptions or formatting | Explicitly update it through **Drawing BOM…**. The stored BOM, frozen table and published PDF are separate snapshots. See [drawings](drawings.md). |
| A balloon shows ? or blocks PDF publication | Use **Check BOM Balloons…** and **Link selected…** for remaining ambiguous/missing targets. Keep the page outside its own model view source. See [balloon repair](drawings.md#find-balloons-that-need-repair). |
| PDF generation fails during Upload / Check In | Correct the drawing/export problem and retry the same command. Automatic CAD/PDF publication retains checkout on failure. See [drawing publication](drawings.md#publish-pdfs-automatically-with-cad). |
| A preview is missing | CAD can still open. Older uploads may lack previews. Save dependencies before another publication and inspect preview warnings. See [thumbnails](freecad.md#snapshot-previews) or [3D previews](web-3d.md). |
| A hollow custom FrameForge section is rejected | Supply a planar face with holes in local XY. See [custom sections](frameforge.md#hollow-custom-sections). |
| Frame staging says to save the master | Exit edit mode, recompute and save through the normal FreeCAD/ForgePDM GUI command. Native joint/HLR work may still be touched after a raw script save. Repeat member review. |
| Frame part mappings no longer agree with a drawing | Publish members, review the engineering BOM, then update the frozen table/balloons. See [frame drawing sequence](frameforge.md#bom-drawings-and-assemblies). |

## FreeCAD 26.3 drawing export

**Open the drawing tab before exporting a new TechDraw page.** The Linux
FreeCAD 26.3 AppImage can crash during native PDF export if the tab has never
been displayed. After a crash, preserve recovered edits and inspect pending
operations before publishing again. See the [runtime evidence](../validation/freecad-26.3-compatibility-2026-12-04.json).
Run the [reproducer](../../clients/freecad/tools/validation/freecad_26_3_pdf_probe.py)
only in a disposable process.

## Report a problem

Include the failing step, error text, document state (snapshot or working copy),
and versions of the addon, backend, FreeCAD, Python and Qt. Use a disposable
sample and remove credentials, private paths, item identifiers and engineering
data before [filing an issue](https://github.com/ricardoblankpro/ForgePDM/issues/new).
For server integrity checks, see [recovery](../operations/server.md#recovery).
