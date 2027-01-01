"""Build sanitized fixture inputs with one isolated FreeCAD process per revision."""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def package(source, output):
    for f in source.glob("*.FCStd"):
        with ZipFile(f) as src, ZipFile(output / f.name, "x", ZIP_DEFLATED) as dest:
            for name in src.namelist():
                data = src.read(name)
                if name == "Document.xml":
                    data = data.replace((str(source) + "/").encode(), b"")
                    data = data.replace(b"All rights reserved", b"AGPL-3.0-or-later").replace(
                        b"https://en.wikipedia.org/wiki/All_rights_reserved",
                        b"https://www.gnu.org/licenses/agpl-3.0.html",
                    )
                if bytes(source) in data or b"/home/" in data:
                    raise ValueError("Unexpected path in native file")
                dest.writestr(name, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("freecad", type=Path)
    parser.add_argument("frameforge_mod", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(mode=0o700, exist_ok=False)
    for label in "AB":
        with tempfile.TemporaryDirectory() as directory:
            env = dict(
                PATH=os.environ["PATH"],
                HOME=directory,
                XDG_RUNTIME_DIR=directory,
                TMPDIR=directory,
                FREECAD_USER_HOME=directory,
                LANG="C.UTF-8",
                FREECAD_QT_QPA_PLATFORM="offscreen",
                QT_QPA_PLATFORM="offscreen",
                DEMO_ROOT=str(ROOT),
                DEMO_ASSETS=str(args.output.resolve()),
                DEMO_REVISION=label,
                FRAMEFORGE_MOD=str(args.frameforge_mod.resolve()),
            )
            source = Path(directory)
            result = subprocess.run(
                [str(args.freecad.resolve()), str(ROOT / "tools/demo_frame.FCMacro")],
                env=env,
                timeout=90,
                check=False,
            )
            if (source / "error").exists():
                raise RuntimeError((source / "error").read_text())
            result.check_returncode()
            package(source, args.output)
            for ext in ("json", "pdf"):
                shutil.copyfile(source / f"{label}.{ext}", args.output / f"{label}.{ext}")
            subprocess.run(
                [str(args.freecad.resolve()), str(ROOT / "tools/demo_preview.FCMacro")],
                env=env,
                timeout=90,
                check=True,
            )
            if not (args.output / f"{label}.glb").is_file():
                raise RuntimeError("FreeCAD did not generate a demo preview")


if __name__ == "__main__":
    main()
