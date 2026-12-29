# Web 3D inspection

In the [web workspace](web.md), select a revision and a CAD upload, then
choose **Open 3D view**. You need WebGL2 and permission to access the source
revision and all managed dependencies shown. The viewer runs in your browser
using files served by ForgePDM.

| Task | Control |
|---|---|
| Orbit, zoom or pan | Drag, scroll or right-drag |
| Inspect a component | Click its geometry or tree entry to see available item, revision and description details |
| Change visibility | Tree checkboxes, **Hide selected**, **Isolate**, **Show all** |
| Reorient | **Fit / reset**, **Front**, **Top**, **Right** |
| Expand | **Fullscreen** |

The tree shows physical occurrences, including repeated parts. Use the
[engineering BOM](bom.md) for quantities and the original CAD for measurements
and manufacturing. The tessellated preview supports visual inspection only.

## Missing previews

Each preview belongs to one upload. Earlier snapshots may have only a
thumbnail. Changing **Edit → Preferences → ForgePDM → 3D previews → Generate
3D previews on Upload / Check In** affects future publications. It defaults on.

Save the source and all linked documents and check their recorded snapshots.
Missing or modified dependencies, unsupported geometry and export limits
produce a preview warning while CAD publication can still succeed. The limits
are 50 MiB per GLB file, two million rendered triangles and 10,000 occurrences.
