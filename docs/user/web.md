# Web workspace

Use [Engineering changes](changes.md) to review requests, control revisions by project,
approve changes and release an order.

Sign in at [the local workspace](http://127.0.0.1:8000/app/) or your server's
`/app/` URL. The [backend](../operations/server.md) serves the web client.
Browser and FreeCAD sessions are independent. Reloading the page clears the
in-memory token and requires another sign-in.

## Advanced search and classification

Expand **Advanced search** in **Item catalog**. Combine filters with the main
search, project and number series, then choose **Apply filters**. Results must
match every applied filter on the **current revision**. For example, to find
released steel hinges, enter `Hinge` as the classification, `steel` as the
material and select **Released**.

- **Classification** matches the whole class, ignoring case and accents. Start
  typing for suggestions from accessible items in the selected project.
- **Material** matches part of an M number, material description, physical
  material name or structured purchasing material.
- **Revision label** matches a whole label. Use the item's revision picker to
  inspect older revisions.
- **Property name** matches a whole engineering attribute name. **Property
  value** matches part of its text. Enter both to match the same attribute.

The summary shows the applied filters, even when collapsed. **Refresh** uses
those filters until you apply changes. **Clear advanced filters** keeps the
main search, project and number series.

To classify a part, assembly or purchased item, open **Description** on a
Working revision checked out to you. Choose **Edit classification**, select
an existing class or enter a new one, then **Save classification**. Leave the
field blank to remove the class. A change marks existing material inputs as
unreviewed. Raw materials use their own specification.

## Engineering navigation

Search the catalog, choose an item, then select a revision. **Refresh** beside
Search reloads the current results while preserving filters, language, page,
selection, open forms and login. Links to a revision keep its exact ID.

| Tab | What you can do |
|---|---|
| Overview | Review revision history. Choose **Show all revisions** for longer histories. |
| Description | Edit a checked-out part, assembly, raw material or generic purchased item. Assign material to a part or review [mass sources](materials.md). A structured purchasing specification fixes the description. |
| Translations | Review [description translations](localization.md). |
| Bill of materials | Switch between [Direct, Indented and Flattened reports](bom.md). **Refresh BOM** fetches current quantities and masses. |
| Drawings | Preview or download [PDFs](drawings.md) and check their source snapshot. |
| Files & datasets | Download individual files. Use FreeCAD to reopen a complete assembly, replace CAD or edit the engineering BOM. |
| Where used | Find accessible parent BOMs referencing **any revision** of the item. |

In **Overview** or **Files & datasets**, choose **CAD snapshot for preview**
to see the [thumbnail](freecad.md#snapshot-previews) for a specific upload.
Choose **Open 3D view** for [interactive inspection](web-3d.md). Files remain
available for download when a preview is missing.

To create a new assembly number, choose [Save As…](save-as.md) above the tabs.
Review which components to reuse and which to duplicate before confirming.

## Compare revisions

In the item header, choose **Compare revisions**. This appears when an item
has at least two revisions. Choose **From** and **To** to set the direction.
The report opens with the previous and selected revisions, or A and its
successor when viewing the first revision.

- **CAD files** default to the latest upload on each side. To compare earlier
  uploads, choose their timestamps and file IDs, then click **Compare**.
  A file change means the SHA-256 hashes differ. Geometry requires a separate
  inspection. Expand the hash to see the exact file and dataset.
- **Direct BOM** shows changes in component revision, position and quantity.
  Expand the source details for each revision's BOM report token. The stored
  engineering BOM is read at comparison time, even for an older CAD upload.
- **Other documents** includes all attachments on the two revisions. A change
  in file contents appears as a removal and an addition. Expand a drawing
  PDF to see its source CAD file.

## Record a numeric requirement

Choose **Requirements** in the item header to review the selected revision.
A new revision starts with an empty list. Review any requirements that should
continue to apply and record them again.

1. Check out the Working revision and choose **Add requirement**. Choose a
   short code such as `BORE`, the quantity, unit and verification method.
2. Enter at least one limit or nominal value. Use a decimal point. The
   minimum and maximum include their endpoints. A nominal value alone
   requires an exact match. Record the source and why the limit matters.
3. Choose **Save requirement**. Use **Revise** to change a specification.
   Each new version starts unverified. Expand **Previous versions** to
   review older limits and their observations.
4. After a native CAD upload, choose **Verify** for a requirement. Confirm
   the displayed dataset and file match the evidence. Enter the observed
   value in the specified unit and identify the supporting record. Choose
   **Record observation** to compare the value with the limits.
5. Expand **Evidence and observations** to inspect the original results,
   exact file IDs and hashes. Choose **Refresh** after an upload. **Stale**
   means the latest observation refers to an earlier CAD upload.

A pass covers the reported value only. Independently review the geometry,
inspection record and any relevant BOM changes. The requirements are advisory
and do not block release. Engineering change review includes the requirement
history for its scoped revisions.

## Preview ERPNext quantities

Open a **Released** assembly revision and choose **ERPNext preview** in the
item header. The preview runs entirely in ForgePDM. It requires read access
to every component. No ERP connection is needed.

1. Enter the ERPNext Item code, source unit, target UoM and conversion factor
   for the assembly and each distinct component revision. Confirm the units
   against your records. The source unit describes the stored BOM quantity.
2. Enter the number of target units in one source unit. For example, enter
   `0.001` to convert millimetres to metres or `1` for unchanged units. Use
   a decimal point. Leave unknown values blank to see missing mappings.
3. Choose **Preview quantities**. Check findings and the amounts for one
   root assembly. A part used in several places has a row per occurrence.
   Expand a position to inspect its revision and line IDs. Review nested
   material consumption separately from subassembly quantities.
4. Choose **Download JSON** to save the current preview locally, including
   any findings, exact source IDs, mappings and report tokens. Editing a
   field clears the result. Run the preview again before downloading.

Closing the dialog discards the entries. Handle downloaded files as
engineering data. **Ready for review** means the local mapping checks
passed. Confirm destination codes, conversion factors and manufacturing
decisions independently. The preview never creates an ERPNext draft.

## Run release preflight

Choose **Release preflight** on the revision you intend to release. The report
checks Working state, active checkout, component release status, required
material descriptions and available CAD evidence. It flags direct BOM lines
without matching component revision references and outstanding automatic BOM
reviews. Check quantities and geometry separately.

Select **Require a current drawing PDF** to check that at least one published
page refers to the latest native CAD dataset and file. Review the **Drawings**
tab for coverage of individual sheets.

Resolve findings in the owning workflow and choose **Run again**. The report
is advisory. Release still requires the usual permissions and the explicit
**Release Current Revision** command in FreeCAD.

## Accounts and projects

Use **My checkouts** to review leases and expiry. All users can change their
password and review activity within their permissions. In **My account**,
use [Agent access](../operations/mcp.md#delegate-access) to issue a named,
short-lived credential or revoke an existing grant.

- **Project viewers** can read. **Editors and owners** can edit under checkout.
  Removing membership or archiving a project preserves its history.
- **Administrators** manage users, project details and memberships, import
  supplier-reference CSV files and access all items. Administrative checkout
  overrides require a reason. The active administrator cannot disable their
  own account.
- Projectless parts and assemblies are admin-only. The [shared library](components.md)
  grants separate reader and curator permissions.

Accounts created or reset with a temporary password through the web workspace
must change it before accessing engineering data. Password resets revoke
existing sessions.
