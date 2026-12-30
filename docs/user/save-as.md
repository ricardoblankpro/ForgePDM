# Save an assembly as a new item

Use **Save As…** in the [web workspace](web.md) when a design needs a new
assembly number. To keep the item number and continue its revision history,
use [Create Next Revision](freecad.md#release-a-design-and-start-revision-b).

## Preview and create the copy

1. Select the assembly in the item catalog and choose its **Viewing** revision.
   Save As uses the latest published native CAD on that revision and the stored
   direct engineering BOM. Publish any local work you want included first.
2. Choose **Save As…** and enter the new assembly name. Check **Copy** beside
   each eligible part that needs its own number. Leave shared parts unchecked.
3. Choose **Update preview** after changing the name or selections. Review
   each source revision and result. Expand **Source IDs** to inspect the
   revision and any recorded dataset and file. Previewing reserves no numbers.
4. Choose **Create copy**. The web workspace opens the new assembly. New items
   start at Working revision A, checked in. Review **Bill of materials**.
5. In FreeCAD, choose **Open from ForgePDM…**, find the new assembly number and
   choose **Open**. Verify the components and [check out](freecad.md#choose-the-right-action)
   the items you want to edit. Editing a reused part can affect other assemblies.

The source stays unchanged. Each selected part revision gets one new number
across all its direct occurrences and matching BOM lines. The copy shares
immutable file contents with the source. ForgePDM restores the new identities
and links when you open the managed model. A standalone download can still
contain the original embedded metadata and paths. If the preview flags a newer
upload, the manifest keeps the recorded pin. Normal Open can retrieve newer
geometry within that reused revision. Review it before publishing.

## Before publishing a copied drawing

Compare the new assembly’s stored BOM with its CAD occurrences. A copied
TechDraw table can still show the source assembly’s numbers and quantities.
Check the title block and balloons too. [Review the BOM](bom.md#review-changes-from-cad)
before updating any frozen table.

The copied FreeCAD document can retain its **Automatic Drawing PDFs** setting.
Unresolved balloon links can block PDF generation and the associated CAD upload.
To publish CAD while keeping the drawing frozen, check out the copy, turn off
[automatic PDFs for that document](drawings.md#publish-pdfs-automatically-with-cad)
and save. If an earlier Upload All stopped, follow the
[recovery steps](freecad.md#recover-an-interrupted-publication).
Before enabling PDFs again, verify the table belongs to the copy and
[repair balloon links](drawings.md#find-balloons-that-need-repair).

## Older FreeCAD files

Starting with 0.39.4, the Workbench saves each reconstructed working file in the running FreeCAD
format and verifies the identity and links before marking it clean. This can
upgrade the local copy. It leaves the server snapshot and FreeCAD warning
preferences unchanged.

If a previous Open left the original number on the copy, preserve any edits
separately and close the affected documents. Reopen the **new** assembly
number through **Open from ForgePDM…**. The Workbench rebuilds unchanged
files whose embedded identity disagrees with the workspace. Saved local
edits block replacement. If you previously attempted checkout, check
**My Checkouts** for a lease on the original before continuing.

## Scope and recovery

- You need edit access to the source assembly and read access to its dependencies.
  The source belongs to a single active project. Administrators can also copy
  projectless assemblies. The copy stays in the same project.
- Only directly linked P parts in the same project with no linked dependencies
  and a current managed native snapshot are eligible for new numbers.
  Subassemblies, standards and BOM-only entries are reused. A managed FrameForge
  master with member records or conflicting file pins for one revision prevents
  copying.
- Separate drawing PDFs, other attachments and previews do not carry over.
  Classes and engineering attributes are copied. Material requirement lists
  and translations are excluded.
- If the source or available numbers change, review a fresh preview and select
  parts again before confirming.
- If the server response is lost, return to **Save As…** on the same source
  revision using the same account and browser profile. **Retry same copy**
  reuses the original request. The browser keeps the requested name, selected
  revision IDs and plan ID in local storage until confirmation or definitive
  rejection. Clearing browser data removes this recovery record. If the record
  is gone, check the catalog for an existing copy before starting another.
