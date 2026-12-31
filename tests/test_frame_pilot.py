import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "tools/frame_pilot"
SPEC = importlib.util.spec_from_file_location("frame_pilot", ROOT / "pilot.py")
pilot = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pilot)


@pytest.fixture
def variant():
    return pilot.read_json(ROOT / "variant.json")


@pytest.fixture
def mapping():
    return pilot.read_json(ROOT / "mapping.json")


def test_plan_and_mapping(variant, mapping):
    frame = pilot.plan(variant)
    assert [row["length_mm"] for row in frame["cuts"]] == [2420, 1120, 900]
    assert frame["net_stock_mm"] == 17760
    assert len({obj for row in frame["cuts"] for obj in row["objects"]}) == 12
    for row in frame["cuts"]:
        assert row["requirement_id"] == frame["requirements"][row["axis"]]["id"]
    dry_run = pilot.offline_draft(frame, mapping)
    assert dry_run["dry_run"] is True
    assert dry_run["items"] == [{"item_code": "DEMO-SHS-40-40-2", "qty": "17.76", "uom": "Meter"}]
    mapping["stock"]["uom"] = "mm"
    assert pilot.offline_draft(frame, mapping)["items"][0]["qty"] == "17760"


@pytest.mark.parametrize("value", [True, 499, 3001, 1000.0, "1000", None])
def test_invalid_variant_stops_before_generation(tmp_path, variant, mapping, value):
    variant["requirements"]["length"]["value"] = value
    output = tmp_path / "bad"
    with pytest.raises(ValueError, match="length"):
        pilot.run(variant, output, tmp_path / "missing", mapping)
    assert list(output.iterdir()) == [output / "result.json"]
    assert pilot.read_json(output / "result.json")["status"] == "blocked"


def test_no_implicit_units_templates_or_extra_fields(variant):
    for change in ({"template": "v2"}, {"extra": 0}):
        with pytest.raises(ValueError):
            pilot.plan(variant | change)
    variant["requirements"]["height"]["unit"] = "cm"
    with pytest.raises(ValueError, match="height"):
        pilot.plan(variant)


@pytest.mark.parametrize(
    "change",
    [
        {"item_code": ""},
        {"source": "wrong"},
        {"uom": "kg"},
        {"item_code": "demo-frame-a"},
    ],
)
def test_invalid_mapping(change, variant, mapping):
    mapping["stock"].update(change)
    with pytest.raises(ValueError):
        pilot.offline_draft(pilot.plan(variant), mapping)


def test_reject_duplicate_fields(tmp_path):
    data = tmp_path / "bad.json"
    data.write_text('{"length": 1, "length": 2}')
    with pytest.raises(ValueError, match="Duplicate"):
        pilot.read_json(data)


def test_cad_failure_suppresses_draft_and_preserves_output(tmp_path, variant, mapping):
    output = tmp_path / "failed"
    with pytest.raises(FileNotFoundError):
        pilot.run(variant, output, tmp_path / "missing", mapping)
    assert not (output / "erp-review.json").exists()
    assert pilot.read_json(output / "result.json")["status"] == "blocked"
    with pytest.raises(FileExistsError):
        pilot.run(variant, output, tmp_path / "missing", mapping)


@pytest.mark.skipif(not os.getenv("FRAME_PILOT_FREECAD"), reason="requires isolated FreeCAD")
def test_native_variants(tmp_path, variant, mapping):
    for key, length in (("A", 2500), ("B", 3000)):
        output = tmp_path / key
        variant["variant"] = mapping["product"]["source"] = f"DEMO-{key}"
        mapping["product"]["item_code"] = f"DEMO-FRAME-{key}"
        variant["requirements"]["length"]["value"] = length
        pilot.run(variant, output, Path(os.environ["FRAME_PILOT_FREECAD"]), mapping)
        result = pilot.read_json(output / "result.json")
        assert result["status"] == "engineering_review_required"
        for name, digest in result["sha256"].items():
            assert pilot.digest(output / name) == digest
        inspection = pilot.read_json(output / "inspection.json")
        assert inspection["parameter_probe_passed"]
        assert inspection["pairwise_interference_checks"] == 66
        assert inspection["objects"]["MemberX1"]["size_mm"] == [length - 80, 40, 40]
        draft = pilot.read_json(output / "erp-review.json")
        assert draft["source_sha256"]["frame.FCStd"] == result["sha256"]["frame.FCStd"]
        assert draft["items"][0]["qty"] == {"A": "17.76", "B": "19.76"}[key]
