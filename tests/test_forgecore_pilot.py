import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def update(path, **changes):
    path.write_text(json.dumps(json.loads(path.read_text()) | changes))


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    from tools.forgecore_pilot import handoff
    from tools.frame_pilot import pilot

    folder = tmp_path / "source"
    inspection = tmp_path / "measured.json"
    review = tmp_path / "review.json"
    outbox = tmp_path / "outbox"

    def fixture_generation(executable, target):
        objects = {}
        for index, row in enumerate(pilot.read_json(target / "plan.json")["cuts"]):
            size = [40] * 3
            size[index] = row["length_mm"]
            objects.update({name: {"size_mm": size} for name in row["objects"]})
        (target / "frame.FCStd").write_bytes(b"synthetic CAD fixture")
        pilot.write_json(
            target / "inspection.json",
            {
                "passed": True,
                "parameter_probe_passed": True,
                "pairwise_interference_checks": 66,
                "objects": objects,
            },
        )

    with monkeypatch.context() as patch:
        patch.setattr(pilot, "generate", fixture_generation)
        pilot.run(
            pilot.read_json(pilot.HERE / "variant.json"),
            folder,
            Path(sys.executable),
            pilot.read_json(pilot.HERE / "mapping.json"),
        )
    pilot.write_json(
        inspection,
        {
            "result_sha256": pilot.digest(folder / "result.json"),
            "inspector": "fixture-inspector",
            "measured_mm": {"length": 2500.5, "width": 1199, "height": 900},
        },
    )
    pilot.write_json(review, handoff.prepare(folder, inspection))
    return SimpleNamespace(
        folder=folder,
        inspection=inspection,
        review=review,
        outbox=outbox,
        prepare=lambda: handoff.prepare(folder, inspection),
        send=lambda: handoff.publish_offline(folder, inspection, review, outbox),
    )


def approve(case):
    update(
        case.review,
        reviewer="fixture-reviewer",
        reason="Synthetic test",
        disposition="approve_offline_draft",
    )


def test_replay_and_conflicting_record(case):
    approve(case)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: case.send(), range(8)))
    packet = results[0]
    assert set(results) == {packet}
    assert list(case.outbox.iterdir()) == [packet]
    data = json.loads(packet.read_bytes())
    assert data["status"] == "offline_draft"
    assert data["release_authorized"] is False
    assert data["review"]["evidence"]["checks"]["length"]["measured_mm"] == 2500.5
    update(case.review, reason="Changed decision")
    with pytest.raises(ValueError, match="Conflicting packet"):
        case.send()
    assert json.loads(packet.read_bytes()) == data


@pytest.mark.parametrize(
    "change",
    [
        {"disposition": "pending"},
        {"disposition": "reject"},
        {"reviewer": ""},
        {"reason": "  "},
        {"evidence": {}},
    ],
)
def test_human_disposition(case, change):
    approve(case)
    update(case.review, **change)
    with pytest.raises(ValueError):
        case.send()
    assert not case.outbox.exists()


@pytest.mark.parametrize("file", ["plan.json", "frame.FCStd", "inspection.json", "erp-review.json"])
def test_changed_source(case, file):
    approve(case)
    with (case.folder / file).open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(ValueError, match="Stale evidence"):
        case.send()
    assert not case.outbox.exists()


@pytest.mark.parametrize(
    "change",
    [
        {"inspector": "other"},
        {"result_sha256": "wrong"},
        {"measured_mm": {"length": 2501.01, "width": 1200, "height": 900}},
        {"measured_mm": {"length": "2500", "width": 1200, "height": 900}},
        {"measured_mm": {"length": 2499, "width": 1200, "height": 900}},
    ],
)
def test_stale_or_failed_inspection(case, change):
    approve(case)
    update(case.inspection, **change)
    with pytest.raises(ValueError):
        case.send()
    assert not case.outbox.exists()


def test_changed_generator(case):
    update(case.folder / "result.json", generator_sha256={})
    with pytest.raises(ValueError, match="Generator changed"):
        case.prepare()


@pytest.mark.parametrize(
    ("file", "change", "error"),
    [
        ("plan.json", {"net_stock_mm": 0}, "requirements"),
        ("inspection.json", {"parameter_probe_passed": False}, "native CAD"),
        ("erp-review.json", {"source_sha256": {}}, "material mapping"),
    ],
)
def test_invalid_data_with_updated_manifest(case, file, change, error):
    from tools.frame_pilot import pilot

    update(case.folder / file, **change)
    manifest = case.folder / "result.json"
    hashes = pilot.read_json(manifest)["sha256"]
    hashes[file] = pilot.digest(case.folder / file)
    update(manifest, sha256=hashes)
    with pytest.raises(ValueError, match=error):
        case.prepare()


@pytest.mark.skipif(not os.getenv("FRAME_PILOT_FREECAD"), reason="requires isolated FreeCAD")
def test_native_cli(case):
    from tools.frame_pilot import pilot

    folder = case.folder.parent / "native"
    variant = pilot.read_json(pilot.HERE / "variant.json")
    variant["requirements"]["length"]["value"] = 3000
    pilot.run(
        variant,
        folder,
        Path(os.environ["FRAME_PILOT_FREECAD"]),
        pilot.read_json(pilot.HERE / "mapping.json"),
    )
    command = [sys.executable, "-m", "tools.forgecore_pilot.handoff"]
    review = folder.parent / "native-review.json"
    args = [folder, case.inspection, review]
    update(
        case.inspection,
        result_sha256=pilot.digest(folder / "result.json"),
        measured_mm={"length": 3000.5, "width": 1200, "height": 900},
    )
    assert subprocess.run([*command, "prepare", *args], cwd=ROOT).returncode == 2
    assert not review.exists()
    update(case.inspection, measured_mm={"length": 2999.7, "width": 1200, "height": 900})
    subprocess.run([*command, "prepare", *args], cwd=ROOT, check=True)
    case.review = review
    send = [*command, "handoff", *args, case.outbox]
    assert subprocess.run(send, cwd=ROOT).returncode == 2
    approve(case)
    for _ in range(2):
        subprocess.run(send, cwd=ROOT, check=True)
    [path] = case.outbox.iterdir()
    evidence = pilot.read_json(path)["review"]["evidence"]
    assert evidence["checks"]["length"]["upper_mm"] == 3000
    assert evidence["manifest"]["sha256"]["frame.FCStd"] == pilot.digest(folder / "frame.FCStd")
