# Compare two released equipment frames

Start a disposable ForgePDM project and investigate a 500 mm change. Python 3.11+
and the backend wheel are enough for the web walkthrough. The wheel includes
synthetic FreeCAD models and TechDraw PDFs generated with FrameForge 0.2.1.

## Install and open

From a source checkout with uv, run this in the repository root.

```sh
uv run --locked forgepdm demo install --serve
```

With the backend wheel already installed in an active Python environment, run
`forgepdm demo install --serve` instead. Follow the printed loopback link and
sign in as `demo` with the generated password shown once in your terminal. Keep
that password out of logs, screenshots and shared reports.

The command needs a **new** directory. By default it creates `./forgepdm-demo`
and serves only on `127.0.0.1:8765`. Use `--directory PATH` and `--port 8766`
to try another run. The parent directory must exist. Existing paths are refused
and the command overrides any configured database and file root for this process.
No running server, ERP connection, FreeCAD session or model provider is needed.
Omit `--serve` to generate the files and print a separate server command.

## Walk through the change

1. Open **A000001** and compare revisions A and B. Both are Released. Read the
   drawing for each revision and check the overall dimensions in millimetres.
   A measures 2500 × 1200 × 900. B measures 3000 × 1200 × 900.
   Choose **Open 3D view** in a WebGL2 browser. Select a long rail in the
   component tree, choose **Isolate**, then **Show all**. Each occurrence
   links to the member revision used in that upload.
2. Check the engineering BOM against the cut list below. The automatic BOM
   counts 12 occurrences. Its positions may vary across fresh databases.
   Match the part number and revision. Drawing references identify cut groups.
3. Check **ECR-000001**. A temporary draft credential proposed the extension
   against revision A and was revoked. The draft remains open for inspection.
   This project uses ordinary release rules. The installer releases B
   independently and never records an approval.
4. Compare the files in the demo directory. Each `*-manifest.json` identifies the
   master, exact member uploads and placements. Each `*-preflight.json`
   records a pass with the current PDF before release. Each `*-evidence.json`
   records the three measurements after release. At that point another
   preflight returns `not_working` because the revision is already released.
5. Inspect `comparison.json` and both `*-erp-preview.json` files. Each preview
   maps three component revisions at four pieces each, using invented TEST
   codes and one `Nos` per `ea`. See [offline ERPNext mapping](erp-preview.md).

| Part | Qty | A cut | B cut | Revision in B |
|---|---:|---:|---:|---|
| P000001 long rail | 4 | 2420 mm | 2920 mm | B |
| P000002 cross rail | 4 | 1120 mm | 1120 mm | A |
| P000003 post | 4 | 900 mm | 900 mm | A |

The two unchanged groups retain their exact dataset and file IDs. The extra
tube totals 2 m per frame. The drawing mass is an estimate using an assumed
density of 7850 kg/m³. No physical material is assigned in the database.
The model has idealized 40 × 40 × 2 mm sections. Cutting allowances, welds,
loads and manufacturing approval are outside this exercise.

## Try a read-only agent

Follow [MCP setup](../operations/mcp.md). Use `forgepdm-mcp login --port 8765`
with the demo account and configure the adapter with the same `--port 8765`.
Use a separate client entry so your existing server connection stays intact.
Try these requests.

- Compare A000001-A with A000001-B. Cite both revision IDs, changed BOM line
  IDs and the exact unchanged member pins. Flag anything you cannot verify.
- Read the requirements and drawing evidence for B. Which observations are
  tied to the latest native upload? Explain the current preflight finding.
- Which assemblies directly use each revision of P000001? Report the line
  IDs and quantities per parent.

Check the responses against the local reports. The installer runs the scoped
draft operation locally. Running a language model is optional.

## Stop or reopen

Stop the server with Ctrl+C. The workspace remains on disk. To reopen the
default directory from a Linux or macOS checkout, run the following with
the original demo password available.

```sh
FORGEPDM_DATABASE="$PWD/forgepdm-demo/demo.sqlite3" \
FORGEPDM_FILE_ROOT="$PWD/forgepdm-demo/files" FORGEPDM_SUPPLIER_LOOKUP=0 \
uv run --locked python -m uvicorn forgepdm.main:app --host 127.0.0.1 --port 8765
```

Check both paths first. For an installed wheel, omit `uv run --locked`.
If you no longer need the project, stop the process and remove only its
disposable workspace. Keep the database, file store and sessions out of Git.

## Regenerate the native inputs

Maintainers can build fresh samples from a checkout using trusted Linux
FreeCAD 26.3 and FrameForge 0.2.1 installations. Supply the FrameForge module
directory containing `freecad/frameforge`. Use a fresh destination.

```sh
python3 tools/demo_assets.py "$FREECAD_APPIMAGE" "$FRAMEFORGE_MOD" var/frame-inputs
```

The [generator](../../tools/demo_assets.py) runs the
[macro](../../tools/demo_frame.FCMacro) in a separate temporary profile for
each revision. Never run this macro inside a working FreeCAD session. It exits
the CAD process after exporting. The generator reopens each model, measures
its envelope, checks all 66 solid pairs for interference and compares B
against the saved A member geometry. It removes temporary template paths and
uses the repository license for the generated models. Native IDs and PDF dates
can differ between builds.

The CLI reads the bundled inputs from `src/forgepdm/demo_assets`, fills in
new item and revision identifiers, then submits atomic frame publications.
The verification records use the previously measured bounds with synthetic
±1 mm limits. Installation alone does not rerun CAD geometry checks. Review
any replacement fixtures and rerun `uv run --locked pytest tests/test_demo.py`.
