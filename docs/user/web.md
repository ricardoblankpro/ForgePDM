# Web workspace

Sign in at [the local workspace](http://127.0.0.1:8000/app/) or your server's
`/app/` URL. The [backend](../operations/server.md) serves the web client.
Browser and FreeCAD sessions are independent. Reloading the page clears the
in-memory token and requires another sign-in.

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

## Accounts and projects

Use **My checkouts** to review leases and expiry. All users can change their
password and review activity within their permissions.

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
