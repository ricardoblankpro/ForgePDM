export function renderPreflight(report, { el, dataTable }) {
  const { item_number, revision_label, lifecycle_state, source, findings } = report;
  return el("div", {},
    el("h3", {}, `${item_number} · Revision ${revision_label} · ${lifecycle_state}`),
    el("p", { class: "small-muted" },
      "Advisory checks cover lifecycle, direct component pins and BOM review. ",
      report.require_pdf
        ? "At least one published PDF must match the latest CAD file. Individual page coverage is unchecked."
        : "PDF freshness was skipped."),
    el("p", { role: "status", class: report.passed ? "info-card" : "revision-note" },
      report.passed ? "No findings for the selected checks." : `${findings.length} finding${findings.length === 1 ? "" : "s"} to review`),
    findings.length > 0 && dataTable(["Check", "Finding"],
      findings.map(finding => [finding.area, finding.message]), "", "Release preflight findings"),
    source && el("details", {}, el("summary", {}, "Checked CAD source"),
      el("p", {}, `Dataset: ${source.dataset_id}`),
      el("p", {}, `File: ${source.file_id}`)));
}
