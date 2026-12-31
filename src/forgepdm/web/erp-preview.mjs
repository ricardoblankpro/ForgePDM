// The API returns a local review report. Nothing is sent to an ERP site.
export async function erpPanel({ controls, output }, revisionId, ui) {
  const { el, request, button, dataTable, showError, loading } = ui;
  const base = "/revisions/" + revisionId;
  const report = el("div", { class: "erp-report" });
  const editor = el("form", { class: "erp-editor", autocomplete: "off" });
  const run = el("button", { type: "submit", class: "primary" }, "Preview quantities");
  const download = button("Download JSON", save, { class: "secondary", disabled: true });
  const inputs = new Map();
  let result;
  let generation = 0;

  output.replaceChildren(loading("Reading the released BOM…"));
  let bom;
  try {
    bom = await request(base + "/bom-report");
  } catch (error) {
    showError(output, error, () => erpPanel({ controls, output }, revisionId, ui));
    return;
  }
  if (!output.isConnected) return;
  controls.append(el("span", {}, "Offline review only. No ERP connection or draft."), download);
  output.replaceChildren(el("p", {}, "Map each revision once. Enter the target units per source unit, including 1 for unchanged units. Leave unknowns blank to list findings."),
    el("details", {}, el("summary", {}, "Released BOM evidence"),
      el("p", {}, "Revision " + revisionId), el("p", {}, "BOM token " + bom.token)), editor, report);
  addRow(revisionId, bom);
  for (const row of bom.views.indented) addRow(row.component_revision_id, row);
  editor.append(run);
  editor.addEventListener("input", clear);
  editor.addEventListener("submit", preview);

  function addRow(id, identity) {
    if (inputs.has(id)) return;
    const title = identity.item_number + " / " + identity.revision_label;
    const values = {};
    function field(key, name, limit) {
      const input = el("input", { "aria-label": name + " · " + title, maxlength: limit });
      values[key] = input;
      return el("label", {}, name, input);
    }
    editor.append(el("fieldset", {},
      el("legend", {}, title, id === revisionId ? " · Root" : ""),
      el("div", { class: "small-muted" }, id),
      el("div", { class: "erp-fields" },
        field("item_code", "ERPNext Item", 140), field("source_uom", "Source unit", 64),
        field("uom", "Target UoM", 64), field("conversion_factor", "Factor", 37))));
    inputs.set(id, values);
  }

  function clear() {
    generation++;
    result = null;
    download.disabled = true;
    run.disabled = false;
    report.replaceChildren();
  }

  async function preview(event) {
    event.preventDefault();
    if (run.disabled) return;
    clear();
    const current = generation;
    const mappings = Array.from(inputs, ([revision_id, fields]) => ({
      revision_id, ...Object.fromEntries(Object.entries(fields).map(([k, input]) => [k, input.value.trim() || null]))
    }));
    const language = bom.language ? "?language=" + encodeURIComponent(bom.language) : "";
    run.disabled = true;
    report.replaceChildren(loading("Checking mappings…"));
    try {
      const data = await request(base + "/erp-preview" + language, {
        method: "POST", body: { bom_token: bom.token, mappings }
      });
      if (current !== generation || !output.isConnected) return;
      const rows = [data.root, ...data.rows];
      const names = new Map(rows.map(row => [row.revision_id, row.item_number + " / " + row.revision_label]));
      report.replaceChildren(el("h3", {}, data.ready_for_review
        ? "Ready for review" : "Review findings (" + data.findings.length + ")"));
      if (data.findings.length) report.append(el("ul", {}, data.findings.map(finding =>
        el("li", {}, names.get(finding.revision_id) + " — " + finding.message))));
      report.append(el("p", { class: "small-muted" }, "Mapping token " + data.mapping_token),
        dataTable(["Position", "Revision", "Item", "Per parent", "Per root", "Factor", "Target per root"],
          rows.map(row => {
            const map = row.mapping;
            return [el("details", {}, el("summary", {}, row.position_path?.join(".") || "Root"),
              el("div", {}, row.revision_id), row.path.map(id => el("div", {}, "Line " + id))),
              names.get(row.revision_id), map?.item_code || "—", row.quantity_per_parent || "—",
              row.quantity_per_root + " " + (map?.source_uom || ""), map?.conversion_factor || "—",
              row.mapped_quantity_per_root == null ? "—" : row.mapped_quantity_per_root + " " + map.uom];
          }), "", "ERPNext quantities"));
      result = data;
      download.disabled = false;
      report.scrollIntoView({ block: "nearest" });
    } catch (error) {
      if (current === generation) showError(report, error);
    } finally {
      if (current === generation) run.disabled = false;
    }
  }

  function save() {
    if (!result) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2) + "\n"], { type: "application/json" }));
    el("a", { href: url, download: "erp-preview-" + revisionId + ".json" }).click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
