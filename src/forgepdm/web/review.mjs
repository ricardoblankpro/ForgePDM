import { erpPanel } from "./erp-preview.mjs";
import { requirementsPanel } from "./requirements.mjs";
import { renderComparison } from "./comparison.mjs";
import { renderPreflight } from "./preflight.mjs";

export function reviewActions({ item, revision, revisions, user }, ui) {
  const { el, button, request, loading, showError, dateLabel } = ui;
  const actions = el("div", { class: "review-actions" });

  function openReport(title, renderer) {
    const controls = el("div", { class: "review-controls" });
    const output = el("div", { class: "review-result", "aria-live": "polite" });
    const dialog = el("dialog", { class: "review-dialog", "aria-labelledby": "review-title" },
      el("header", {}, el("h2", { id: "review-title" }, title),
        button("Close", () => dialog.close(), { class: "secondary" })),
      controls, output);
    actions.append(dialog);
    dialog.addEventListener("close", () => dialog.remove());
    dialog.showModal();

    let generation = 0;
    async function run(path) {
      const current = ++generation;
      output.replaceChildren(loading("Reading revision records…"));
      try {
        const report = await request(path);
        if (dialog.open && current === generation) output.replaceChildren(renderer(report, ui));
      } catch (error) {
        if (dialog.open && current === generation) showError(output, error, () => run(path));
      }
    }
    return { controls, output, run, clear() { generation++; output.replaceChildren(); } };
  }

  function preflight() {
    const report = openReport(`Release preflight · ${item.number} / ${revision.label}`, renderPreflight);
    const pdf = el("input", { type: "checkbox" });
    const check = () => report.run(`/revisions/${revision.id}/release-preflight?require_pdf=${pdf.checked}`);
    pdf.addEventListener("change", check);
    report.controls.append(el("label", { class: "review-check" }, pdf, "Require a current drawing PDF"),
      button("Run again", check, { class: "secondary" }));
    check();
  }

  function compare() {
    const report = openReport(`Compare revisions · ${item.number}`, renderComparison);
    const submit = button("Compare", run, { class: "primary", disabled: true });
    const index = revisions.findIndex(r => r.id === revision.id);
    const baseline = revisions[index + 1] || revision;
    const target = baseline === revision ? revisions[index - 1] : revision;
    const left = side("From", baseline);
    const right = side("To", target);
    let selection = 0;
    report.controls.append(left.group, right.group, submit);
    refresh();

    function side(label, initial) {
      const picker = el("select", { "aria-label": label + " revision", onChange: refresh },
        revisions.map(r => el("option", { value: r.id }, `Rev ${r.label} · ${r.lifecycle_state}`)));
      picker.value = initial.id;
      const file = el("select", { "aria-label": label + " CAD snapshot", onChange: report.clear });
      const group = el("div", { class: "review-side" }, el("label", {}, label, picker), file);
      return { group, picker, file };
    }

    async function refresh() {
      const current = ++selection;
      report.clear();
      submit.disabled = true;
      const sides = [left, right].filter(side => side.loaded !== side.picker.value);
      for (const side of sides) {
        side.loaded = null;
        const { file } = side;
        file.disabled = true;
        file.replaceChildren(el("option", {}, "Loading snapshots…"));
      }
      const { output } = report;
      if (left.picker.value === right.picker.value) {
        for (const { file } of sides) file.replaceChildren(el("option", {}, "Select another revision"));
        output.textContent = "Choose two different revisions.";
        return;
      }
      try {
        const snapshots = await Promise.all(sides.map(({picker}) =>
          request(`/revisions/${picker.value}/datasets`)));
        if (!output.isConnected || current !== selection) return;
        sides.forEach((side, i) => {
          const { file } = side;
          const options = snapshots[i].filter(d => d.dataset_type === "native_cad").reverse()
            .flatMap(d => d.files.map(f => el("option", { value: f.id },
              `${dateLabel(d.created_at)} · ${f.original_filename} · ${f.id.slice(0, 8)}`)));
          file.replaceChildren(el("option", { value: "" }, options.length ? "Latest CAD snapshot" : "No CAD uploaded"), ...options);
          file.disabled = !options.length;
          side.loaded = side.picker.value;
        });
        submit.disabled = false;
        run();
      } catch (error) {
        if (output.isConnected && current === selection) showError(output, error, refresh);
      }
    }

    function run() {
      const query = new URLSearchParams({ other_revision_id: right.picker.value });
      if (left.file.value) query.set("file_id", left.file.value);
      if (right.file.value) query.set("other_file_id", right.file.value);
      report.run(`/revisions/${left.picker.value}/compare?${query}`);
    }
  }

  if (revisions.length > 1) actions.append(button("Compare revisions", compare, { class: "secondary" }));
  actions.append(button("Release preflight", preflight, { class: "secondary" }));
  actions.append(button("Requirements", () => requirementsPanel(
    openReport(`Requirements · ${item.number} / ${revision.label}`), revision, user, ui
  ), { class: "secondary" }));
  if (item.kind === "assembly" && revision.lifecycle_state === "released") {
    actions.append(button("ERPNext preview", () => erpPanel(
      openReport(`ERPNext preview · ${item.number} / ${revision.label}`), revision.id, ui
    ), { class: "secondary" }));
  }
  return actions;
}
