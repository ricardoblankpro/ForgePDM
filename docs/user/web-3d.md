# Web 3D inspection

Open an item revision in the web workspace and choose **Open 3D view** below its
snapshot selector. The viewer uses that exact uploaded snapshot. Choose another
snapshot to inspect an earlier publication; it never substitutes newer geometry.
Older files without a preview show a clear unavailable message and retain their
isometric thumbnail.

Drag to orbit, use the wheel to zoom, and right-drag to pan. Click geometry or a
component in the tree to select it and see its item number, revision and description.
Use the checkboxes, **Hide selected**, **Isolate**, and **Show all** to inspect the
assembly. **Fit / reset**, **Front**, **Top**, **Right**, and **Fullscreen** control
the view. Closing the viewer or signing out releases its graphics resources.

The tree describes physical CAD occurrences, including repeated parts; it does
not replace the engineering BOM. A preview is tessellated visual geometry, not a
measurement or manufacturing authority. Measurement, sections, exploded views,
editing, STEP/IGES import and historical preview backfill are not included.

New Upload/Check In operations generate previews by default. Activate ForgePDM
and open **Edit → Preferences → ForgePDM → 3D previews** to change **Generate
3D previews on Upload / Check In**. This preference controls future publications.
No existing native file is rewritten to add a preview.

The source and linked documents must be saved and match their publication pins.
Missing/modified dependencies, unsupported geometry or export limits leave CAD
publication successful and report a preview warning. Limits are 50 MiB of GLB,
two million rendered triangles and 10,000 occurrences. An incomplete assembly
preview is never used as a fallback.

Preview access requires access to the source revision and its represented managed
dependency closure. Files stay on the ForgePDM server; no external viewer service
or CDN receives engineering data. A browser with WebGL2 support is required.
