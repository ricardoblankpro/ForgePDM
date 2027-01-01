"""Run the packaged CLI boundary in a fresh interpreter with decoy live paths."""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

from forgepdm.demo import FIXTURES


def command(root, *args):
    return subprocess.run(
        [sys.executable, "-c", "from forgepdm.cli import main; main()", "demo", "install", *args],
        cwd=root,
        env={
            **os.environ,
            "FORGEPDM_DATABASE": str(root / "live.sqlite3"),
            "FORGEPDM_FILE_ROOT": str(root / "live-files"),
            "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_install_released_frame(tmp_path):
    result = command(tmp_path)
    assert result.returncode == 0, result.stderr
    folder = tmp_path / "forgepdm-demo"

    def read(name):
        return json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))

    members = {}
    for label in "AB":
        assert read(f"{label}-preflight")["passed"]
        obs = read(f"{label}-evidence")
        assert obs["revision"]["lifecycle_state"] == "released"
        assert obs["revision"]["revision_label"] == label
        assert obs["automatic_bom"]["result"]["status"] == "updated"
        assert [r["status"] for r in obs["requirements"]] == ["pass"] * 3
        [drawing] = [doc for doc in obs["documents"] if doc.get("page_name") == "GA"]
        assert drawing["source_file_id"] == obs["cad"]["file_id"]
        preview = read(f"{label}-erp-preview")
        assert preview["ready_for_review"] and not preview["findings"]
        assert [row["quantity_per_root"] for row in preview["rows"]] == ["4"] * 3
        rows = read(f"{label}-manifest")["members"]
        members[label] = {
            m["item_number"]: (m["target_revision_id"], m["target_dataset_id"], m["target_file_id"])
            for m in rows
        }
        assert [m["revision_label"] for m in rows] == [label, "A", "A"]
        assert [round(m["fabrication"]["finished_length_mm"]) for m in rows] == [
            2420 if label == "A" else 2920,
            1120,
            900,
        ]
    assert members["A"]["P000001"] != members["B"]["P000001"]
    for number in ("P000002", "P000003"):
        assert members["A"][number] == members["B"][number]
    assert read("draft")["state"] == "draft"
    assert read("comparison")["left"]["revision_label"] == "A"
    with sqlite3.connect(folder / "demo.sqlite3") as db:
        for label in "AB":
            cad = read(f"{label}-evidence")["cad"]
            manifest, digest = db.execute(
                "SELECT manifest_json,source_content_hash FROM file_model_previews WHERE source_file_id=?",
                (cad["file_id"],),
            ).fetchone()
            assert digest == cad["content_hash"]
            nodes = json.loads(manifest)
            assert len(nodes) == 12
            assert {n["path"]: n["revision_id"] for n in nodes} == {
                occurrence["object_name"]: m["target_revision_id"]
                for m in read(f"{label}-manifest")["members"]
                for occurrence in m["occurrences"]
            }
        for table in ["agent_credentials", "auth_sessions"]:
            assert (
                db.execute(f"SELECT count(*) FROM {table} WHERE revoked_at IS NULL").fetchone()[0]
                == 0
            )
        assert (
            db.execute("SELECT count(*) FROM checkouts WHERE released_at IS NULL").fetchone()[0]
            == 0
        )
    assert not (tmp_path / "live.sqlite3").exists()
    assert not (tmp_path / "live-files").exists()


def test_refuses_existing_workspace(tmp_path):
    before = tmp_path / "demo.sqlite3"
    before.write_bytes(b"existing")
    result = command(tmp_path, "--directory", str(tmp_path))
    assert result.returncode and "new directory" in result.stderr
    assert before.read_bytes() == b"existing"


def test_assets_have_no_local_paths():
    for path in FIXTURES.glob("*.FCStd"):
        with ZipFile(path) as z:
            for name in z.namelist():
                data = z.read(name)
                assert b"/home/" not in data and b"/tmp/" not in data
