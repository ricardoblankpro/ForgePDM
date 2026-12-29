# Test ForgePDM Alpha 1

Download the wheel, Workbench ZIP and `SHA256SUMS` from
[Alpha 1](https://github.com/ricardoblankpro/ForgePDM/releases/tag/v0.9.0-alpha.1).
Use disposable data. We welcome reports from testers installing ForgePDM
on a separate workstation for the first time.

## Independent walkthrough

Use a clean Linux x86_64 desktop with FreeCAD 26.3.0, Python 3.11 and uv.
The graphical rehearsal used Ubuntu 24.04.5 and Qt 6.11.3. Put the candidate
wheel, Workbench ZIP and `SHA256SUMS` in a new `~/forgepdm-prerelease` directory.
Run the following commands and confirm that **both** named files report `OK`.

```sh
cd ~/forgepdm-prerelease
sha256sum --check --ignore-missing SHA256SUMS
```

Install the wheel and initialize the disposable server from that same
directory. Choose a temporary password when prompted.

```sh
uv venv --python 3.11 backend
uv pip install --python backend/bin/python ./forgepdm-0.9.0-py3-none-any.whl
. backend/bin/activate
export FORGEPDM_DATABASE="$PWD/metadata.sqlite3"
export FORGEPDM_FILE_ROOT="$PWD/files"
export FORGEPDM_SUPPLIER_LOOKUP=0
forgepdm create-user reviewer "Prerelease reviewer" --role admin
forgepdm create-project PRJ-QA "Prerelease sample"
uvicorn forgepdm.main:app --host 127.0.0.1 --port 8000
```

Leave the server running. In the clean FreeCAD profile, open **View → Panels →
Python console** and evaluate `App.getUserAppDataDir()` to find the profile
directory. Quit FreeCAD, then extract `ForgePDM-0.39.3.zip` into a new
`Mod/ForgePDM` under that directory. Confirm that `Mod/ForgePDM/package.xml`
exists. Restart FreeCAD, switch to the **ForgePDM** workbench and use **Log In**
with `http://127.0.0.1:8000` and the reviewer credentials. Choose an empty
workspace folder with **ForgePDM → Session → Set Workspace…**.

### Publish and reopen the sample

1. In FreeCAD's Python console, create and save the disposable part.

   ```python
   from pathlib import Path

   sample = Path.home() / "forgepdm-prerelease"
   part = App.newDocument("SamplePart")
   box = part.addObject("Part::Box", "Box")
   box.Length = box.Width = box.Height = 10
   part.recompute()
   part.saveAs(str(sample / "SamplePart.FCStd"))
   ```

   Use **Create / Upload…**, choose **part** and **PRJ-QA**, then use
   **Check In Current Revision** and **Release Current Revision**.
2. With the managed part A active, create and save the sample assembly.

   ```python
   part_a = App.ActiveDocument
   assembly = App.newDocument("SampleAssembly")
   assembly.saveAs(str(sample / "SampleAssembly.FCStd"))
   link = assembly.addObject("App::Link", "Component")
   link.setLink(part_a.Box)
   assembly.recompute()
   assembly.save()
   ```

   Use **Create / Upload…** and choose **assembly** and **PRJ-QA**. Open
   **BOM / Mass… → Update from CAD**, keep the box occurrence included, and
   apply the proposed direct BOM with one part A. Check in and release
   assembly A. With assembly A active, run the pin check below and record
   the output and the assembly item number.
3. Activate part A and use **Create Next Revision** with a change note. Set
   the new revision's box length to 25 mm, for example with
   `App.ActiveDocument.Box.Length = 25` followed by
   `App.ActiveDocument.recompute()`. Check in and release part B. Activate
   assembly A and use **Create Next Revision** with a change note. Select its
   box link in the model tree and choose **Manage Component… → Adopt a newer
   revision of the same item**. Select the checked-in part B snapshot and
   approve the replacement. Upload, update and apply the direct BOM, then
   check in and release assembly B. Confirm one part B in the BOM and
   2500 mm³ in the pin check.
4. Close the sample documents and use **Set Workspace…** to select a second
   empty folder. Use **Open from ForgePDM…**, search for the assembly item,
   select released revision A in **Revision** and click **Open**. Confirm
   one part A in the BOM. Repeat the pin check and compare with step 2.
   The assembly and component pins must match and the box must have its
   original volume of 1000 mm³. **Uploaded CAD** selects the preview.

Use this read-only check in FreeCAD's Python console with the managed assembly
active.

```python
from freecad.forgepdm.workspace import binding

assembly = App.ActiveDocument
server = assembly.ForgePDM_Metadata.ServerUrl
entry = binding(assembly.FileName, server)["entry"]
keys = ("revision_id", "dataset_id", "file_id")
print("Assembly:", [entry[key] for key in keys])
recorded = [
    [ref[key] for key in ("target_revision_id", "target_dataset_id", "target_file_id")]
    for ref in entry["references"]
]
component = assembly.Component.LinkedObject.Document
linked = binding(component.FileName, server)["entry"]
print("Recorded component:", recorded)
print("Opened component:", [linked[key] for key in keys])
assert recorded == [[linked[key] for key in keys]]
print("Volume in mm³:", assembly.Component.Shape.Volume)
```

Record the candidate checksums, OS and FreeCAD/Python/Qt versions, observed BOM,
pins and volume, and any divergence. Report reproducible problems with the
disposable sample and the step that failed in the [ForgePDM issue tracker](https://github.com/ricardoblankpro/ForgePDM/issues/new).
Keep credentials, workstation paths and engineering data out of reports. See
the [release checkpoint](releasing.md#first-public-prerelease) for recovery and
publication acceptance.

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
dialog choices, selects revision A in the Workbench browser and clicks **Open**.
Its report covers the Workbench workflows and native geometry in an offscreen
FreeCAD process. The independent walkthrough covers the interactive desktop
and installation experience.
