# Numeric requirements and verification

Use the [HTTP API](api.md) with an authenticated engineering account. Each
requirement applies to **one exact item revision**. An engineer can record
limits before uploading a model. Recording an observation requires a native
CAD upload. The server compares the submitted number against the recorded
limits. The engineer remains responsible for the method, source, observation
and supporting evidence.

## Read the current state

`GET /api/v1/revisions/{revision_id}/requirements` returns the revision ID,
the latest native CAD `source` (dataset and file IDs or null) and the latest
version of each requirement. Add `?history=true` to include older versions.
Each version carries its own ID, creator, timestamp and ordered
`verifications`. Each verification includes the observed value, evidence
description, actor, file hash, exact pins and original result.

| Status | Meaning |
| --- | --- |
| `unverified` | This version has no observations. |
| `pass` or `fail` | The most recent observation for this version addresses the current native upload. |
| `stale` | The latest native file or dataset has changed since the observation. |

An empty list gives no assurance about compliance. A newer revision or copy
starts with its own empty list. Review applicability and enter the appropriate
requirements for that revision. A recorded pass applies only to the declared
observation and upload. BOM changes and metadata edits can merit a fresh
review even when the file is unchanged.

## Define or revise a requirement

Both writes below require edit access and the caller's current checkout ID and
version on a Working revision. Replace the example identifiers and counters
with the values read from the server.

`PUT /api/v1/revisions/{revision_id}/requirements/BORE`

```json
{
  "checkout_id": "00000000-0000-4000-8000-000000000001",
  "checkout_version": 1,
  "expected_version": 0,
  "kind": "length",
  "unit": "mm",
  "minimum": "8.01",
  "maximum": "8.02",
  "nominal": "8.015",
  "source": "Drawing D1, detail B",
  "rationale": "Allow clearance for the locating pin",
  "method": "inspection"
}
```

Codes start with an uppercase ASCII letter and may contain uppercase letters,
digits, dots, hyphens and underscores, up to 64 characters. Use
`expected_version` zero for a new code, then the current version for a complete
replacement. A successful write returns HTTP 201 with the new `id` and
`version`. Older versions remain available. Methods are `inspection`,
`measurement`, `calculation` and `test`.

Send all engineering numbers as decimal strings with up to 18 integer digits
and 12 fractional digits. Supply at least one of `minimum`, `maximum` or
`nominal`. Limits are inclusive and one-sided limits are valid. A nominal
must fit within the limits. A nominal alone requires exact decimal equality.

| Kind | Accepted units |
| --- | --- |
| length | mm, cm, m, in |
| mass | g, kg |
| force | N, kN |
| pressure | Pa, kPa, MPa |
| angle | deg, rad |
| temperature | degC, K |
| ratio | 1, % |

## Record an observation

`POST /api/v1/revisions/{revision_id}/requirements/BORE/verifications`

```json
{
  "checkout_id": "00000000-0000-4000-8000-000000000001",
  "checkout_version": 1,
  "requirement_id": "00000000-0000-4000-8000-000000000002",
  "expected_sequence": 0,
  "dataset_id": "00000000-0000-4000-8000-000000000003",
  "file_id": "00000000-0000-4000-8000-000000000004",
  "observed": "8.020",
  "unit": "mm",
  "evidence": "Inspection log 14, measurement 2"
}
```

Use the latest requirement version ID, its last verification sequence (zero
initially), the exact unit and the current native source IDs. No implicit unit
conversion occurs. The response includes the observation ID, next sequence
and computed result. Both passing and failing observations return HTTP 201.

A stale checkout, definition, observation sequence or file pin returns HTTP
409. After a conflict or lost reply, read the history before retrying. Invalid
data returns 422. Missing and inaccessible revisions return 404.

Both writes append records and update revision activity in one transaction.
Engineering change review captures the requirement history for scoped
revisions. A change to captured evidence requires renewed review. These
observations remain advisory and introduce no new release gate. This API
does not measure CAD geometry, verify the contents of a cited inspection
log or independently approve a requirement.
