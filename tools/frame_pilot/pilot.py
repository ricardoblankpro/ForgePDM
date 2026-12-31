"""Run a disposable, offline frame-family engineering exercise."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
TEMPLATE = "demo-shs-frame/1"
STOCK = "demo-shs-40x40x2"
AXES = ("length", "width", "height")
BOUNDS = ((500, 3000), (400, 1500), (300, 1200))
SIDE = 40
WALL = 2


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate input field")
    return obj


def read_json(path):
    result = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object")
    return result


def write_json(path, obj):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(obj, stream, indent=2, allow_nan=False)
        stream.write("\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_fields(obj, keys):
    if not isinstance(obj, dict) or set(obj) != set(keys):
        raise ValueError(f"Expected exactly these fields: {', '.join(keys)}")


def plan(request):
    check_fields(request, ("template", "variant", "requirements"))
    if request["template"] != TEMPLATE:
        raise ValueError("Unknown template revision")
    if not isinstance(request["variant"], str) or not re.fullmatch(
        r"[A-Z][A-Z0-9-]{0,39}", request["variant"]
    ):
        raise ValueError("Invalid variant identifier")
    dimensions = request["requirements"]
    check_fields(dimensions, AXES)
    requirements = {}
    cuts = []
    for index, (axis, (low, high)) in enumerate(zip(AXES, BOUNDS, strict=True)):
        spec = dimensions[axis]
        check_fields(spec, ("value", "unit"))
        size = spec["value"]
        if type(size) is not int or spec["unit"] != "mm" or not low <= size <= high:
            raise ValueError(f"{axis} requires an integer in [{low}, {high}] mm")
        requirements[axis] = {
            "id": f"{TEMPLATE}/{request['variant']}/{axis}",
            "target_mm": size,
            "min_mm": low,
            "max_mm": high,
        }
        cuts.append(
            {
                "axis": axis,
                "requirement_id": requirements[axis]["id"],
                "length_mm": size if axis == "height" else size - 2 * SIDE,
                "objects": [f"Member{'XYZ'[index]}{n}" for n in range(1, 5)],
                "quantity_per_frame": 4,
            }
        )
    return {
        "template": TEMPLATE,
        "variant": request["variant"],
        "requirements": requirements,
        "stock": STOCK,
        "section_mm": SIDE,
        "wall_mm": WALL,
        "cuts": cuts,
        "net_stock_mm": sum(row["quantity_per_frame"] * row["length_mm"] for row in cuts),
    }


def offline_draft(frame, mapping):
    check_fields(mapping, ("product", "stock"))
    codes = []
    for role, source, units in (
        ("product", frame["variant"], ("Nos",)),
        ("stock", frame["stock"], ("mm", "Meter")),
    ):
        row = mapping[role]
        check_fields(row, ("source", "item_code", "uom"))
        code = row["item_code"]
        if row["source"] != source or row["uom"] not in units:
            raise ValueError(f"Invalid {role} source or UoM")
        if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", code):
            raise ValueError(f"Missing or invalid {role} item code")
        codes.append(code)
    if codes[0].casefold() == codes[1].casefold():
        raise ValueError("Conflicting product and stock item codes")
    unit = mapping["stock"]["uom"]
    qty = Decimal(frame["net_stock_mm"]) / (1000 if unit == "Meter" else 1)
    return {
        "dry_run": True,
        "template": frame["template"],
        "variant": frame["variant"],
        "product": {"item": codes[0], "quantity": 1, "uom": "Nos"},
        "items": [{"item_code": codes[1], "qty": str(qty), "uom": unit}],
        "basis": "Net cut length only. No allowance, waste or purchasing authorization.",
    }


def generate(freecad, output):
    # Keep workstation settings, third-party modules and credentials out of the child.
    with TemporaryDirectory(prefix="frame-pilot-") as workspace:
        root = Path(workspace)
        env = {
            "PATH": os.environ["PATH"],
            "LANG": "C.UTF-8",
            "QT_QPA_PLATFORM": "offscreen",
            "FREECAD_QT_QPA_PLATFORM": "offscreen",
            "FRAME_PILOT_OUTPUT": str(output),
        }
        for key in (
            "HOME",
            "FREECAD_USER_HOME",
            "XDG_CONFIG_HOME",
            "XDG_STATE_HOME",
            "XDG_DATA_HOME",
            "XDG_CACHE_HOME",
            "XDG_RUNTIME_DIR",
            "TMPDIR",
        ):
            (root / key).mkdir(mode=0o700)
            env[key] = str(root / key)
        macro = root / "generate.FCMacro"
        macro.write_bytes((HERE / "native.py").read_bytes())
        with (output / "freecad.log").open("x") as log:
            subprocess.run(
                [freecad, macro],
                cwd=root,
                env=env,
                check=True,
                timeout=120,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        inspection = output / "inspection.json"
        if not inspection.exists() or read_json(inspection).get("passed") is not True:
            raise ValueError("CAD verification failed. Inspect freecad.log")


def run(request, output, freecad, mapping=None):
    output = output.resolve()
    output.mkdir(mode=0o700)
    try:
        frame = plan(request)
        draft = offline_draft(frame, mapping) if mapping is not None else None
        write_json(output / "plan.json", frame)
        generate(freecad.resolve(strict=True), output)
        hashes = {
            name: digest(output / name) for name in ("plan.json", "frame.FCStd", "inspection.json")
        }
        if draft:
            draft["source_sha256"] = hashes.copy()
            draft["mapping"] = mapping
            write_json(output / "erp-review.json", draft)
            hashes["erp-review.json"] = digest(output / "erp-review.json")
        report = {
            "status": "engineering_review_required",
            "sha256": hashes,
            "generator_sha256": {name: digest(HERE / name) for name in ("pilot.py", "native.py")},
        }
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        write_json(output / "result.json", {"status": "blocked", "reason": str(exc)})
        raise
    write_json(output / "result.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--freecad", required=True, type=Path)
    parser.add_argument("--mapping", type=Path)
    args = parser.parse_args()
    try:
        run(
            read_json(args.request),
            args.output,
            args.freecad,
            read_json(args.mapping) if args.mapping else None,
        )
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.error(str(error))
