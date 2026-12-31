"""Coordinate an offline review of one exact frame-pilot result."""

import argparse
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

from tools.frame_pilot import pilot

FILES = ("plan.json", "frame.FCStd", "inspection.json", "erp-review.json")
APPROVAL = "approve_offline_draft"


def encode(data):
    return json.dumps(data, sort_keys=True, indent=2, allow_nan=False).encode() + b"\n"


def read(path, expected=None):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file: {path.name}")
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError(f"Stale evidence: {path.name}")
    if path.name == "frame.FCStd":
        return digest, None
    return digest, json.loads(data.decode(), object_pairs_hook=pilot.unique_object)


def verify_source(folder):
    fingerprint, manifest = read(folder / "result.json")
    pilot.check_fields(manifest, ("status", "sha256", "generator_sha256"))
    if manifest["status"] != "engineering_review_required":
        raise ValueError("No completed frame result")
    generators = {name: pilot.digest(pilot.HERE / name) for name in ("native.py", "pilot.py")}
    if manifest["generator_sha256"] != generators:
        raise ValueError("Generator changed. Regenerate and review the variant.")
    hashes = manifest["sha256"]
    pilot.check_fields(hashes, FILES)
    files = {}
    for name in FILES:
        if not isinstance(hashes[name], str):
            raise ValueError("Missing digest")
        files[name] = read(folder / name, hashes[name])[1]
    plan = files["plan.json"]
    # Recreate derived data from the pinned template instead of accepting arbitrary cuts.
    expected = pilot.plan(
        {
            "variant": plan["variant"],
            "template": plan["template"],
            "requirements": {
                axis: {"unit": "mm", "value": plan["requirements"][axis]["target_mm"]}
                for axis in pilot.AXES
            },
        }
    )
    if encode(plan) != encode(expected):
        raise ValueError("Inconsistent frame requirements or cuts")
    cad = files["inspection.json"]
    if (
        cad["passed"] is not True
        or cad["parameter_probe_passed"] is not True
        or cad["pairwise_interference_checks"] != 66
    ):
        raise ValueError("Incomplete native CAD checks")
    objects = cad["objects"]
    pilot.check_fields(objects, [name for row in plan["cuts"] for name in row["objects"]])
    for index, row in enumerate(plan["cuts"]):
        dimensions = [pilot.SIDE] * 3
        dimensions[index] = row["length_mm"]
        for name in row["objects"]:
            if math.dist(objects[name]["size_mm"], dimensions) > 1e-6:
                raise ValueError(f"Cut length mismatch for {name}")
    encode(cad)  # Reject non-finite observations.
    erp = files["erp-review.json"]
    mapped = pilot.offline_draft(plan, erp["mapping"])
    mapped["mapping"] = erp["mapping"]
    mapped["source_sha256"] = {name: hashes[name] for name in FILES[:-1]}
    if encode(mapped) != encode(erp):
        raise ValueError("Inconsistent material mapping or CAD reference")
    return {"result_sha256": fingerprint, "manifest": manifest, "frame": plan, "material": erp}


def prepare(folder, inspection):
    evidence = verify_source(folder)
    digest, record = read(inspection)
    pilot.check_fields(record, ("result_sha256", "inspector", "measured_mm"))
    if record["result_sha256"] != evidence["result_sha256"]:
        raise ValueError("Measurements refer to a different result")
    require_text(record["inspector"], "inspector")
    measured = record["measured_mm"]
    pilot.check_fields(measured, pilot.AXES)
    checks = {}
    for axis, requirement in evidence["frame"]["requirements"].items():
        target = requirement["target_mm"]
        # Synthetic pilot policy only. Never extend the template envelope.
        lower = max(target - 1, requirement["min_mm"])
        upper = min(target + 1, requirement["max_mm"])
        value = measured[axis]
        valid = type(value) in (int, float) and lower <= value <= upper
        if not valid:
            raise ValueError(f"Inspection failed for {axis}. Return to engineering.")
        checks[axis] = {
            "requirement_id": requirement["id"],
            "target_mm": target,
            "lower_mm": lower,
            "upper_mm": upper,
            "measured_mm": value,
        }
    evidence.update(
        {
            "inspection_sha256": digest,
            "inspector": record["inspector"],
            "checks": checks,
            "policy": "offline-frame-demo/1",
            "handoff_sha256": pilot.digest(Path(__file__)),
        }
    )
    return {"evidence": evidence, "reviewer": "", "reason": "", "disposition": "pending"}


def require_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {field}")


def publish_offline(folder, inspection, review_path, outbox):
    prepared = prepare(folder, inspection)
    digest, review = read(review_path)
    pilot.check_fields(review, prepared)
    if encode(review["evidence"]) != encode(prepared["evidence"]):
        raise ValueError("Evidence changed. Prepare a fresh review.")
    if review["disposition"] != APPROVAL:
        raise ValueError("An explicit approval for an offline draft is required")
    for key in ("reviewer", "reason"):
        require_text(review[key], key)
    packet = encode(
        {
            "status": "offline_draft",
            "release_authorized": False,
            "review_sha256": digest,
            "review": review,
        }
    )
    key = review["evidence"]["result_sha256"]
    outbox.mkdir(mode=0o700, exist_ok=True)
    destination = outbox / f"{key}.json"
    # Publish a complete file without replacing a conflicting or concurrent decision.
    with tempfile.NamedTemporaryFile(dir=outbox) as staged:
        staged.write(packet)
        staged.flush()
        os.fsync(staged.fileno())
        try:
            os.link(staged.name, destination)
        except FileExistsError:
            if (
                destination.is_symlink()
                or not destination.is_file()
                or destination.read_bytes() != packet
            ):
                raise ValueError("Conflicting packet for this result") from None
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(required=True, dest="action")
    for action in ("prepare", "handoff"):
        command = actions.add_parser(action)
        command.add_argument("folder", type=Path)
        command.add_argument("inspection", type=Path)
        command.add_argument("review", type=Path)
        if action == "handoff":
            command.add_argument("outbox", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            pilot.write_json(args.review, prepare(args.folder, args.inspection))
            print(args.review)
        else:
            print(publish_offline(args.folder, args.inspection, args.review, args.outbox))
    except (ValueError, OSError, KeyError, TypeError, OverflowError) as error:
        parser.error(f"Blocked. {error}")


if __name__ == "__main__":
    main()
