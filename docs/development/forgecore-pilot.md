# ForgeCore offline handoff

This source CLI coordinates one local review of a [frame pilot](frame-pilot.md).
It stages an offline manufacturing draft. It has no connection to ForgePDM,
ERPNext, machines or a production release process.

## Prepare a review

Run the frame pilot with its example mapping. Keep the same shell and `work`
directory for these steps. Reviewers need the exact source directory and the
same source code. The CLI rejects missing or changed hashes, inconsistent cuts,
failed native checks, incomplete mappings and mismatched source references.

Record a separate inspection in `$work/measured.json`. For a synthetic DEMO-A
exercise, copy the SHA-256 printed by `sha256sum "$work/A/result.json"` into
this example. The sample values below are invented measurements.

```json
{
  "result_sha256": "replace-with-64-hex-digits",
  "inspector": "fixture-inspector",
  "measured_mm": {"length": 2500.5, "width": 1200, "height": 899.7}
}
```

The demonstration rule accepts measured values within one millimetre of each
target and within the variant family's limits, inclusive. At the 3000 mm
length limit the highest accepted value remains 3000. This tolerance is
arbitrary for the exercise. Actual fabrication tolerances and inspection
procedures require engineering approval.

```sh
python3 -m tools.forgecore_pilot.handoff prepare \
  "$work/A" "$work/measured.json" "$work/review.json"
```

If preparation fails, retain the original inputs and return to engineering.
Use a new review path after corrections. Do not edit the original manifest
to bypass a mismatch.

## Record the decision

A human reviewer checks the model, measurements, cut list and proposed
item codes and units. Leave the `evidence` section untouched in
`review.json`. Record your name in `reviewer`, your rationale in `reason`
and one of the following dispositions.

- `pending` keeps the review open.
- `reject` records a refusal in the review file. Return it to engineering.
- `approve_offline_draft` allows preparation of one local draft.

Only the last decision permits this command to produce a packet.

```sh
python3 -m tools.forgecore_pilot.handoff handoff \
  "$work/A" "$work/measured.json" "$work/review.json" "$work/outbox"
```

The command repeats the checks and compares the evidence with the review.
The resulting JSON includes the decision, dimensional checks, requirements,
cut list, material mapping and exact source hashes. Keep the original files
with the draft. The CAD file is referenced by digest. The CLI never executes
the model. The outbox must support local hard links. Repeating the identical
handoff returns the existing file. A different decision or altered packet
for the same result in that outbox raises a conflict.

This pilot assumes a trusted operator and workspace. The names and disposition
are unsigned local declarations. Hashes detect drift against a retained review
but cannot authenticate an operator or prove measurements were taken. A local
draft never authorizes release, procurement or fabrication.

## Reproduce acceptance

With `FRAME_PILOT_FREECAD` set as in the frame guide, run
`uv run --group dev --locked pytest tests/test_forgecore_pilot.py -q`.
The native case drives the CLI against a newly generated 3000 mm frame.
It blocks 3000.5 mm, accepts 2999.7 mm for review, blocks the pending
decision and verifies that two simulated approvals of the identical request
yield one packet. Other tests use synthetic evidence for failure and
concurrent replay cases. The native case skips without the executable.
