# Rehearse the first prerelease

Use the exact wheel and Workbench ZIP under review. Choose one supported Linux
and FreeCAD combination and use throwaway data. The
[release checkpoint](releasing.md#first-public-prerelease) owns acceptance and
the independent tester sign-off.

The [graphical VM rehearsal](../validation/prerelease-vm-2026-12-28.json)
found that the current candidate lacks **Open As Saved**. Step 4 remains a
release check. The available **Open** action opens the working configuration
of the selected revision even when an earlier upload is selected for preview.

## Independent walkthrough

Start in a clean desktop VM with FreeCAD, Python and uv installed. Install the
wheel in a throwaway directory, substituting the actual candidate path.

```sh
uv venv --python 3.11 backend
uv pip install --python backend/bin/python /absolute/path/to/forgepdm-candidate.whl
. backend/bin/activate
```

Use the [local server bootstrap](../operations/server.md) from that directory.
Invoke the installed `forgepdm` and `uvicorn` commands directly and omit
`--app-dir src`. Create the disposable project as **PRJ-QA**. Follow
[Workbench installation and connection](../user/install.md) with the ZIP.
The [managed FreeCAD workflow](../user/freecad.md) owns the command semantics.

1. Create a 10 × 10 × 10 mm box in a new document and save it as **Sample
   Part**. Use **Create / Upload…**, choose **part** and **PRJ-QA**, then use
   **Check In Current Revision** and **Release Current Revision**.
2. Create a new document named **Sample Assembly** with one external
   `App::Link` to the managed box. Register it as an **assembly** in
   **PRJ-QA** and
   [synchronize its BOM from CAD](../user/bom.md#review-changes-from-cad).
   Select the box occurrence and confirm that the BOM contains one part
   revision A. Check in and release assembly A. Record its revision, dataset
   and file and the pinned component snapshot.
3. Use **Create Next Revision** on the part. Change the box length to 25 mm,
   then check in and release part B. Use **Create Next Revision** on assembly
   A. On the selected box link, choose **Manage Component… → Adopt a newer
   revision of the same item** and select the checked-in part B snapshot.
   Upload, synchronize the BOM, check in and release assembly B. Confirm
   one part revision B in the BOM and a 25 mm box length in the assembly.
4. Close the test documents. From the Workbench browser, select the recorded
   assembly A snapshot and open it **As Saved**. Confirm one part A in the BOM
   and the original 10 mm box length. Compare its pins with the recorded ones.

To read the exact pins from the currently open assembly, run this read-only
check in FreeCAD's Python console. Compare its output after steps 2 and 4.

```python
from freecad.forgepdm.workspace import binding

assembly = App.ActiveDocument
entry = binding(assembly.FileName, assembly.ForgePDM_Metadata.ServerUrl)["entry"]
print([entry[key] for key in ("revision_id", "dataset_id", "file_id")])
print([
    [ref[key] for key in ("target_revision_id", "target_dataset_id", "target_file_id")]
    for ref in entry["references"]
])
```

Record the candidate checksums, FreeCAD/Python/Qt and OS versions, observed BOM
and pins, and any divergence. Use the [backup procedure](../operations/backups.md)
and the release checkpoint for the additional recovery and publication checks.

## Automated workstation rehearsal

From the repository, point the Linux runner at the exact candidate artifacts and
FreeCAD AppImage. It installs the wheel in a temporary Python environment, the
ZIP in a new FreeCAD profile, and starts only a loopback backend on a disposable
port. It records the report and logs in the printed temporary directory.

```sh
python clients/freecad/tools/validation/prerelease_rehearsal.py \
  --freecad /absolute/path/to/FreeCAD.AppImage \
  --backend-wheel /absolute/path/to/forgepdm-candidate.whl \
  --addon-zip /absolute/path/to/ForgePDM-candidate.zip
```

The runner starts the packaged Workbench once without a backend and then
exercises the revision cycle against the installed wheel. It enters scripted
dialog choices and bypasses the visual browser selection for the **As Saved**
assertion. Its report covers the actual Workbench workflows and native geometry
in an offscreen FreeCAD process. The independent walkthrough covers the
interactive desktop and installation experience.
