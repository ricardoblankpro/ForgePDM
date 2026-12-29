# Install the FreeCAD addon

Get your server URL, username and password from your administrator or
[set up a local server](../operations/server.md). Install the Workbench on
the desktop running FreeCAD. It uses FreeCAD’s bundled Python and Qt.

## Build and install

**Already have the Workbench ZIP?** Go straight to step 1. To build a ZIP
from source, install [uv](https://docs.astral.sh/uv/) and run these commands
from the repository root. The build prints the archive path.

```sh
uv run --project clients/freecad --extra dev --locked python clients/freecad/tools/addon.py check
uv run --project clients/freecad --extra dev --locked python clients/freecad/tools/addon.py build
```

1. In FreeCAD, open **View → Panels → Python console**. Run
   `App.getUserAppDataDir()` to find the active profile. Check this path
   again after changing FreeCAD versions.
2. Save your edits and quit FreeCAD. For upgrades, back up the existing
   Workbench and preferences outside the profile. Keep the previous FreeCAD
   executable until you verify the upgrade.
3. Extract the ZIP into a fresh `Mod/ForgePDM` directory under the profile.
   Check that these paths exist without an extra nested folder.

   ```text
   Mod/ForgePDM/package.xml
   Mod/ForgePDM/freecad/forgepdm/init_gui.py
   ```

## Connect

1. Start FreeCAD and select **View → Workbench → ForgePDM**.
2. Choose **Log In** and enter your server URL, username and password.
   The default local URL is `http://127.0.0.1:8000`.
3. Choose **ForgePDM → Session → Set Workspace…**. For a first installation,
   select an empty local folder outside the profile. Keep existing workspaces
   intact during upgrades.
4. Open **Open from ForgePDM…** to check catalog access, or
   [publish your first part](freecad.md#create-edit-and-publish-cad).

The Workbench remembers the URL, username and timeout. Passwords and tokens
stay in memory. Sign in again after restarting FreeCAD or when a session expires.

## Support and distribution

The declared minimum is FreeCAD 1.0 with Python 3.11. Native acceptance has used
Linux FreeCAD 1.1.4 / Python 3.11.14 / Qt 6.8.3. The scoped
[Linux FreeCAD 26.3 audit](../validation/freecad-26.3-compatibility-2026-12-04.json)
also passes core PDM, frame, drawing and publication workflows with Python 3.13.18
and Qt 6.11.3. Read the [native 26.3 PDF-export caveat](troubleshooting.md#freecad-263-drawing-export)
before direct TechDraw export. Other platforms, network
shares and runtime combinations need acceptance before being advertised as supported.
This archive is a manual-install preview. Public Addon Index distribution still
requires the decisions in [release preparation](../development/releasing.md).
