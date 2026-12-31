# Preview a released BOM for ERPNext

Use this offline dry run to review item codes and units before planning a
handoff. The server makes no ERP connection and stores no draft or mapping.
The caller must be able to read the entire stored engineering BOM.

The [web workflow](../user/web.md#preview-erpnext-quantities) downloads
the complete JSON response for local review. To automate the same check
with the API, follow these steps.

1. Select an exact Released assembly revision and call
   `GET /api/v1/revisions/{revision_id}/bom-report`. Keep its `token`. If
   using a language query parameter, supply the same language on both calls.
2. Prepare a mapping for the root and every distinct `component_revision_id`
   in `views.indented`, including subassemblies. Use the selected revision IDs
   even when newer revisions exist. Confirm item codes, units and factors
   against the target catalog. The stored BOM supplies quantities. The
   reviewer supplies their units and checks dimensional compatibility.
3. With the same authenticated account, send
   `POST /api/v1/revisions/{revision_id}/erp-preview`. A POST carries the
   mapping list in the request body. The operation uses a read-only database
   transaction. Send an empty list for an inventory of missing mappings.

Example body with synthetic IDs and token to replace before use

```json
{
  "bom_token": "0000000000000000000000000000000000000000000000000000000000000000",
  "mappings": [
    {
      "revision_id": "00000000-0000-4000-8000-000000000001",
      "item_code": "PRODUCT",
      "source_uom": "Nos",
      "uom": "Nos",
      "conversion_factor": "1"
    },
    {
      "revision_id": "00000000-0000-4000-8000-000000000002",
      "item_code": "MODULE",
      "source_uom": "Nos",
      "uom": "Nos",
      "conversion_factor": "1"
    },
    {
      "revision_id": "00000000-0000-4000-8000-000000000003",
      "item_code": "TUBE",
      "source_uom": "mm",
      "uom": "Meter",
      "conversion_factor": "0.001"
    }
  ]
}
```

## Check the proposed quantities

`conversion_factor` gives target units per engineering unit as a positive
decimal string with up to 18 integer and 18 fractional digits. For three
modules using 2.5 mm each, the tube row has `quantity_per_parent` 2.5,
`quantity_per_root` 7.5 and `mapped_quantity_per_root` 0.0075 Meter.
Conversion happens once after multiplying engineering quantities along the
path. The root always represents one engineering assembly.

The response retains the `revision_id`, `bom_token`, a separate
`mapping_token` for the exact mapping set, the mapped `root` and ordered
`rows`. Each row carries its own mapping, immediate parent revision, line
ID, full path of line IDs, position path and exact component revision.
Repeated occurrences remain separate. Use the full path to distinguish
repeated subassemblies. Avoid summing subassembly quantities together with
the material consumption of their children.

## Resolve findings

`ready_for_review` is false whenever a finding exists. Each finding gives a
code, revision ID, path and explanation. Affected rows show null converted
quantities. Check for missing Item codes, missing units or factors, non-unit
factors for identical units, and case-insensitive Item code collisions
across revisions. Also review empty assembly branches, components that are
no longer Released and automatic BOM review findings.

An inaccessible dependency returns 404 without partial data. A stale report
token, unreleased root, invalid BOM or traversal limit returns 409. Refresh
the selected report before retrying. Duplicate or unrelated revision
mappings and malformed factors return 422.

A successful review candidate is a local calculation only. Verify the ERP
catalog, target precision, unit compatibility, manufacturing decisions and
authorization separately. No destination acceptance or transfer is implied.

The [disposable fixture](../../tests/test_erp_preview.py) supplies a local
mapping table and checks nested quantities, authorization, stale evidence
and the absence of network connections or persisted changes.

Run [browser acceptance](../../tests/web/erp-preview-browser.mjs) against a
fresh [disposable server](../../tests/web/serve.py) only. It checks in and
releases the fixture assemblies before exercising the viewer workflow and
inspecting both JSON downloads. See [test setup](testing.md).
