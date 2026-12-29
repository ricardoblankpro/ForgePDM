import { stateLabel } from "./model.mjs";

const labels = {
  file_changed: "File changed",
  unavailable: "No CAD files",
  added: "Added",
  removed: "Removed",
  unchanged: "Unchanged",
  revision: "Revision",
  quantity: "Quantity",
  position: "Position",
};

export function renderComparison(report, { el, dataTable, dateLabel }) {
  const { left, right } = report;
  const columns = [left, right].map(side => `Rev ${side.revision_label}`);

  function evidence(summary, fields) {
    return el("details", {}, el("summary", {}, summary),
      fields.filter(([, value]) => value).map(([label, value]) =>
        el("div", {}, label, " ", el("code", {}, value))));
  }

  function fileCell(file) {
    if (!file) return "—";
    return el("div", {}, file.original_filename,
      el("div", { class: "muted" }, dateLabel(file.created_at)),
      evidence(`SHA-256 ${file.content_hash.slice(0, 12)}…`, [
        ["Dataset", file.dataset_id], ["File", file.file_id], ["SHA-256", file.content_hash],
        ["Page", file.page_name], ["Source dataset", file.source_dataset_id],
        ["Source file", file.source_file_id],
      ]));
  }

  function componentCell(row) {
    if (!row) return "—";
    return evidence(`Rev ${row.revision_label} · Qty ${row.quantity} · Pos ${row.position}`,
      [["Revision", row.component_revision_id], ["BOM line", row.id]]);
  }

  const revisions = [
    ["Lifecycle", ...[left, right].map(side => stateLabel(side.lifecycle_state))],
    ["Description", left.description || "—", right.description || "—"],
    ["Change note", left.change_note || "—", right.change_note || "—"],
    ["Sources", ...[left, right].map(side => evidence("Revision and report IDs", [
      ["Item", side.item_id], ["Revision", side.revision_id], ["BOM token", side.bom_token],
    ]))],
    [el("strong", {}, labels[report.cad_status]), fileCell(left.cad), fileCell(right.cad)],
  ];
  const content = el("section", {},
    dataTable([left.item_number, ...columns], revisions, "", "Revision and native CAD comparison"),
    el("p", { class: "muted" }, "CAD comparison uses file hashes. Geometry is not evaluated."));

  if (left.item_kind === "assembly") {
    const rows = report.bom.map(row => [
      (row.left ?? row.right).item_number, componentCell(row.left), componentCell(row.right),
      row.changes.map(change => labels[change]).join(", "),
    ]);
    content.append(el("h3", {}, "Direct BOM"),
      el("p", { class: "muted" }, "These are the stored BOMs at comparison time. Selecting an earlier CAD upload only changes the CAD comparison."),
      rows.length ? dataTable(["Item", ...columns, "Change"], rows, "", "Direct BOM comparison")
        : el("p", {}, "Both revisions have empty BOMs."));
  }

  const documents = report.documents.map(row => [
    (row.left ?? row.right).dataset_type, fileCell(row.left), fileCell(row.right),
    row.status === "unchanged" ? "Same content" : labels[row.status],
  ]);
  content.append(el("h3", {}, "Other documents"),
    documents.length ? el("div", {},
      el("p", { class: "muted" }, "All attachments are matched by type and file hash. Changed content appears as a removal and an addition."),
      dataTable(["Type", ...columns, "Change"], documents, "", "Document comparison"))
      : el("p", {}, "Neither revision has other documents."));
  return content;
}
