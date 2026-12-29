import assert from "node:assert/strict";
import test from "node:test";
import { renderComparison } from "../../src/forgepdm/web/comparison.mjs";

function render(report) {
  const tables = [];
  function el(tag, attrs, ...children) {
    return { children, append: (...contents) => children.push(...contents) };
  }
  function dataTable(headers, rows) {
    tables.push({headers, rows});
    return el("table", {}, rows);
  }
  renderComparison(report, {el, dataTable, dateLabel: value => value});
  return tables;
}

test("comparison shows both sources, distinct BOM pins and exact file changes", () => {
  const side = label => ({
    item_number: "A000001", item_kind: "assembly", revision_label: label,
    revision_id: "root-" + label, bom_token: "report-" + label,
    cad: {file_id: "file-" + label, dataset_id: "dataset-" + label, content_hash: label.repeat(64)},
  });
  const component = label => ({
    item_number: "P000001", revision_label: label, component_revision_id: "part-" + label,
    position: 1, quantity: "2",
  });
  const [revisions, bom] = render({
    left: side("A"), right: side("B"), cad_status: "file_changed", documents: [],
    bom: [{left: component("A"), right: component("B"), changes: ["revision"]}],
  });
  assert.deepEqual(revisions.headers, ["A000001", "Rev A", "Rev B"]);
  assert.match(JSON.stringify(revisions), /File changed/);
  for (const label of ["A", "B"]) {
    for (const key of ["root-", "report-", "file-", "dataset-"]) {
      assert.ok(JSON.stringify(revisions).includes(key + label));
    }
    assert.ok(JSON.stringify(bom).includes("part-" + label));
  }
  assert.equal(bom.rows[0][3], "Revision");
});
