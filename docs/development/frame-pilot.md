# Offline frame-family pilot

Use this Linux source exercise to test the path from dimensional requirements to
a FreeCAD model, a net cut list and an optional ERPNext mapping review. It uses
invented identifiers and demonstration limits. It has no connection to a PDM
server, an ERP system or an existing CAD session.

## Generate the sample

From the repository root, set `FRAME_PILOT_FREECAD` to a trusted local FreeCAD
26.3 executable. The runner launches the supplied binary with a temporary home,
FreeCAD profile and offscreen display. This isolates preferences and documents.
The process still runs with your OS permissions.

```sh
export FRAME_PILOT_FREECAD=/absolute/path/to/FreeCAD.AppImage
work=$(mktemp -d)
python3 tools/frame_pilot/pilot.py tools/frame_pilot/variant.json \
  --freecad "$FRAME_PILOT_FREECAD" --output "$work/A" \
  --mapping tools/frame_pilot/mapping.json
cat "$work/A/result.json"
```

Always use a fresh output directory. Omit `--mapping` to skip the mapping review.
The runner refuses to overwrite a previous run. Treat a nonzero exit, missing
result or `blocked` status as a stop for engineering review. A failed run may
leave intermediate data. Only read outputs referenced by a completed
`engineering_review_required` result, checking each SHA-256 against the manifest.

## Interpret the results

- [Input](../../tools/frame_pilot/variant.json) selects template
  `demo-shs-frame/1` and a variant label. The three overall dimensions accept
  only integer millimetres. Length is 500–3000, width 400–1500 and height
  300–1200. Changes to template geometry or limits require a new template ID.
- `plan.json` records requirements, target dimensions and cut lengths per frame.
  The template uses ideal square hollow sections with a 40 mm side and 2 mm
  wall. Four full-height posts take eight rails between them. For DEMO-A the
  four cuts per axis are 2420, 1120 and 900 mm, totalling 17,760 mm of stock.
- `frame.FCStd` contains a Master variable set and twelve expression-driven
  solid members. The cut list ties each requirement to internal object names.
  Use the file and plan hashes to identify an exact run. A variant label can
  be reused across runs and has no managed revision semantics.
- `inspection.json` records object positions, dimensions and volumes after
  saving and reopening. The macro checks shape validity, placements, volume
  and all 66 pairwise solid intersections. It then changes each master
  dimension by 1 mm within the limits and checks the model again. This probe
  is discarded. The report covers CAD geometry only. Physical inspection
  requires separate evidence.
- [Mapping](../../tools/frame_pilot/mapping.json) explicitly pairs product
  and stock identifiers with distinct item codes. The fixture accepts
  `Nos` for the product and `mm` or `Meter` for the stock. The optional
  `erp-review.json` ties these choices to the plan, model and inspection
  hashes. It proposes net stock per single product using exact decimal
  quantities. No ERPNext catalog lookup, import or submission occurs.

To exercise a second variant, copy both input files, change the variant label,
product source and product code together, and set the length to 3000 mm.
Expect 19.76 metres. A length of 3001 must stop before CAD or ERP review.
Run the automated exercises with the executable set as above.

```sh
uv run --group dev --locked pytest tests/test_frame_pilot.py -q
```

The native test skips when the environment variable is unset. The generation
code uses FreeCAD Part operations in one document. FrameForge integration,
managed publication, release authorization, loads, real section radii, welds,
kerf, tolerances and manufacturing approval are outside this exercise.
Keep all outputs in a disposable workspace.

Use the [ForgeCore offline handoff](forgecore-pilot.md) to review a mapped
result against separate inspection data and prepare a local draft.

## Exercise a managed draft

With `FRAME_PILOT_FREECAD` set, run the isolated integration test.

```sh
uv run --group dev --locked pytest tests/test_managed_frame_pilot.py -q
```

The fixture generates DEMO-A and uploads the native model to a disposable
working part revision through the authenticated API. An editor defines
three exact nominal [requirements](requirements.md) and records the overall
dimensions measured from the reopened CAD solids. A draft-scoped credential
reads the revision evidence and creates a draft change request. Uploading
identical bytes again creates a new source pin. All three measurements become
stale, and the earlier evidence token cannot authorize a new proposal.
Replaying the original operation still returns the same draft.

This test uses an isolated SQLite database and file store. It exercises
a single native dataset, without assembly publication or lifecycle release.
