"""Run the Linux prerelease rehearsal against a supplied wheel and Workbench ZIP."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import socket
import subprocess
import tempfile
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen
from zipfile import ZipFile


MACRO = """\
import json
import os
from pathlib import Path
import runpy
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

case = Path(os.environ["FORGEPDM_QA_CASE"])
stage = os.environ["FORGEPDM_QA_STAGE"]
try:
    actions = runpy.run_path(os.environ["FORGEPDM_QA_GUI"])
    result = actions["startup"](App, Gui, case)
    if stage == "revision-cycle":
        result.update(actions["revision_cycle"](
            App, Gui, case, os.environ["FORGEPDM_QA_URL"], os.environ.pop("FORGEPDM_QA_PASSWORD")
        ))
    result["python"] = ".".join(map(str, __import__("sys").version_info[:3]))
    result["status"] = "passed"
except Exception:
    traceback.print_exc()
    result = {"status": "failed"}

(case / (stage + ".json")).write_text(json.dumps(result, indent=2))
QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)
"""


def wait_for_backend(url, server):
    deadline = monotonic() + 15
    while monotonic() < deadline and server.poll() is None:
        try:
            with urlopen(url + "/openapi.json", timeout=1) as response:
                return json.load(response)["info"]["version"]
        except (URLError, TimeoutError):
            sleep(0.1)
    raise RuntimeError("Disposable backend did not start. Inspect backend.log.")


def run_freecad(executable, case, environment, stage):
    with (case / f"{stage}.log").open("w") as log:
        subprocess.run(
            [executable, str(case / "rehearsal.FCMacro")],
            cwd=case,
            env=dict(environment, FORGEPDM_QA_STAGE=stage),
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=150,
            check=True,
        )
    result_path = case / f"{stage}.json"
    result = json.loads(result_path.read_text()) if result_path.is_file() else {}
    if result.get("status") != "passed":
        raise RuntimeError(f"FreeCAD {stage} did not pass. Inspect {stage}.log.")
    return result


def run(args, case):
    wheel, addon = args.backend_wheel.resolve(strict=True), args.addon_zip.resolve(strict=True)
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    for name, relative in {
        "FREECAD_USER_HOME": "profile",
        "XDG_CACHE_HOME": "cache",
        "XDG_CONFIG_HOME": "config",
        "XDG_DATA_HOME": "data",
        "XDG_STATE_HOME": "state",
    }.items():
        directory = case / relative
        directory.mkdir()
        environment[name] = str(directory)
    (case / "workspace").mkdir()
    environment.update(
        FORGEPDM_QA_CASE=str(case),
        FORGEPDM_QA_GUI=str(Path(__file__).with_name("prerelease_gui.py").resolve()),
        FORGEPDM_DATABASE=str(case / "metadata.sqlite3"),
        FORGEPDM_FILE_ROOT=str(case / "files"),
        FORGEPDM_SUPPLIER_LOOKUP="0",
        QT_QPA_PLATFORM="offscreen",
        FREECAD_QT_QPA_PLATFORM="offscreen",
    )

    installed_addon = case / "profile/Mod/ForgePDM"
    installed_addon.mkdir(parents=True)
    with ZipFile(addon) as archive:
        archive.extractall(installed_addon)
    (case / "rehearsal.FCMacro").write_text(MACRO)
    executable = str(args.freecad.resolve(strict=True))
    startup = run_freecad(executable, case, environment, "startup")

    def setup(command, **kwargs):
        subprocess.run(command, cwd=case, env=environment, check=True, **kwargs)

    backend_env = case / "backend"
    setup(["uv", "venv", "--python", "3.11", str(backend_env)])
    python = backend_env / "bin/python"
    setup(["uv", "pip", "install", "--python", str(python), str(wheel)])

    # The temporary password only reaches the disposable CLI and FreeCAD process.
    password = secrets.token_urlsafe(24)
    cli = [str(backend_env / "bin/forgepdm")]
    with (case / "bootstrap.log").open("w") as log:
        setup(
            cli + ["create-user", "rehearsal", "Prerelease tester", "--role", "admin"],
            input=f"{password}\n{password}\n",
            text=True,
            start_new_session=True,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        setup(cli + ["create-project", "PRJ-QA", "Prerelease fixture"], stdout=log)

    with socket.socket() as listener, (case / "backend.log").open("w") as log:
        listener.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        fd = listener.fileno()
        server = subprocess.Popen(
            [python, "-m", "uvicorn", "forgepdm.main:app", "--fd", str(fd)],
            pass_fds=[fd],
            env=environment,
            cwd=case,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            version = wait_for_backend(url, server)
            cycle = run_freecad(
                executable,
                case,
                dict(environment, FORGEPDM_QA_URL=url, FORGEPDM_QA_PASSWORD=password),
                "revision-cycle",
            )
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()

    def digest(path):
        sha256 = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                sha256.update(block)
        return sha256.hexdigest()

    dependencies = subprocess.check_output(
        ["uv", "pip", "list", "--python", str(python), "--format", "json"],
        env=environment,
        cwd=case,
    )
    report = {
        "os": platform.platform(),
        "backend": version,
        "backend_dependencies": {
            package["name"]: package["version"] for package in json.loads(dependencies)
        },
        "backend_wheel_sha256": digest(wheel),
        "addon_zip_sha256": digest(addon),
        "startup_without_backend": startup,
        "revision_cycle": cycle,
    }
    (case / "report.json").write_text(json.dumps(report, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freecad", required=True, type=Path)
    parser.add_argument("--backend-wheel", required=True, type=Path)
    parser.add_argument("--addon-zip", required=True, type=Path)
    args = parser.parse_args()
    case = Path(tempfile.mkdtemp(prefix="forgepdm-prerelease-"))
    print(f"Disposable rehearsal case: {case}", flush=True)
    run(args, case)
    print(f"Passed. Evidence: {case / 'report.json'}")


if __name__ == "__main__":
    main()
