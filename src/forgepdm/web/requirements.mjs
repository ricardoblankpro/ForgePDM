// Numeric inputs stay plain decimal strings through to the backend.
const units = {
  length: ["mm", "cm", "m", "in"], mass: ["g", "kg"], force: ["N", "kN"],
  pressure: ["Pa", "kPa", "MPa"], angle: ["deg", "rad"], temperature: ["degC", "K"],
  ratio: ["1", "%"]
};

function limits(row) {
  return [["min", row.minimum], ["nominal", row.nominal], ["max", row.maximum]]
    .filter(([, value]) => value != null)
    .map(([label, value]) => label + " " + value + " " + row.unit).join(" · ");
}

export function requirementsPanel({ controls, output }, revision, user, ui) {
  const { request, el, button, loading, showError, dateLabel } = ui;
  const base = `/revisions/${revision.id}`;
  const path = base + "/requirements";
  const secondary = (name, action) => button(name, action, { class: "secondary" });
  const note = text => el("p", { class: "small-muted" }, text);
  const option = value => el("option", { value }, value);
  const label = (text, control) => el("label", {}, text, control);
  let lease, source;
  let generation = 0;

  async function load() {
    const current = ++generation;
    controls.replaceChildren();
    output.replaceChildren(loading("Reading requirements…"));
    try {
      const [report, checkout] = await Promise.all([request(path + "?history=true"), request(base + "/checkout")]);
      if (!output.isConnected || current !== generation) return;
      source = report.source;
      lease = revision.lifecycle_state === "working" && checkout?.user_id === user.id
        ? { checkout_id: checkout.id, checkout_version: checkout.version } : null;
      controls.append(secondary("Refresh", load));
      if (lease) controls.append(button("Add requirement", () => specify(), { class: "primary" }));
      else controls.append(note("Editing requires your own checkout of a Working revision."));
      const groups = new Map();
      for (const row of report.requirements) {
        if (!groups.has(row.code)) groups.set(row.code, []);
        groups.get(row.code).push(row);
      }
      output.replaceChildren(note("Results compare reported values with limits. Review the evidence before release."));
      if (!source) output.append(note("Upload native CAD to record observations."));
      if (!groups.size) output.append(el("p", {}, "No requirements recorded for this revision."));
      for (const versions of groups.values()) {
        const row = versions.pop();
        const card = details(row);
        if (lease) {
          const actions = el("div", { class: "review-actions" }, secondary("Revise " + row.code, () => specify(row)));
          if (source) actions.append(secondary("Verify " + row.code, () => observe(row)));
          card.append(actions);
        }
        if (versions.length) card.append(el("details", {}, el("summary", {}, "Previous versions"), versions.reverse().map(details)));
        output.append(card);
      }
    } catch (error) {
      if (current === generation) showError(output, error, load);
    }
  }

  function details(row) {
    const status = { pass: "Pass", fail: "Fail", stale: "Stale", unverified: "Unverified" }[row.status];
    return el("section", { class: "requirement-card" },
      el("h3", {}, `${row.code} · v${row.version} · ${status}`),
      el("p", {}, limits(row)),
      el("p", {}, row.rationale),
      note(`${row.method} · ${row.source} · ${dateLabel(row.created_at)}`),
      el("details", {}, el("summary", {}, "Evidence and observations (" + row.verifications.length + ")"),
        note(`Requirement ${row.id} · recorded by ${row.created_by}`),
        [...row.verifications].reverse().map(v => el("div", {},
          el("strong", {}, `#${v.sequence} · ${v.observed} ${row.unit} · ${v.result}`),
          el("p", {}, v.evidence), note(`${dateLabel(v.created_at)} · ${v.created_by}`),
          note(`Observation ${v.id} · dataset ${v.dataset_id} · file ${v.file_id} · SHA-256 ${v.content_hash}`)))));
  }

  function form(title, caption, children, submitText, save) {
    controls.replaceChildren(secondary("Cancel", load));
    const errors = el("div");
    const submit = el("button", { type: "submit", class: "primary" }, submitText);
    const editor = el("form", { class: "requirement-form" }, el("h3", {}, title), note(caption), children, errors, submit);
    editor.addEventListener("submit", async event => {
      event.preventDefault();
      if (submit.disabled) return;
      submit.disabled = true;
      errors.replaceChildren();
      try {
        await save();
        if (editor.isConnected) await load();
      } catch (error) {
        if (editor.isConnected) showError(errors, error);
      } finally {
        submit.disabled = false;
      }
    });
    output.replaceChildren(editor);
    editor.querySelector("input:not([readonly])")?.focus();
  }

  function specify(row = {}) {
    const code = el("input", { required: true, readonly: !!row.id, value: row.code || "",
      pattern: "[A-Z][A-Z0-9_.\\-]{0,63}", placeholder: "BORE", maxlength: 64 });
    const kind = el("select", {}, Object.keys(units).map(option));
    kind.value = row.kind || "length";
    const unit = el("select", {}, units[kind.value].map(option));
    if (row.unit) unit.value = row.unit;
    kind.onchange = () => unit.replaceChildren(...units[kind.value].map(option));
    const method = el("select", {}, ["inspection", "measurement", "calculation", "test"].map(option));
    method.value = row.method || "inspection";
    const reference = el("input", { required: true, maxlength: 2000, value: row.source || "" });
    const rationale = el("textarea", { required: true, maxlength: 2000, value: row.rationale || "" });
    const [min, nominal, max] = [row.minimum, row.nominal, row.maximum].map(value =>
      el("input", { inputmode: "decimal", value: value || "" }));
    form(row.id ? "Revise " + row.code : "New requirement",
      "Use a decimal point. Limits include their endpoints. A nominal alone requires an exact match.",
      [label("Requirement code", code),
        el("div", { class: "requirement-values" }, label("Quantity", kind), label("Unit", unit), label("Method", method)),
        el("div", { class: "requirement-values" }, label("Minimum", min), label("Nominal", nominal), label("Maximum", max)),
        label("Requirement source", reference), label("Rationale", rationale)],
      "Save requirement", () => request(path + "/" + encodeURIComponent(code.value), {
        method: "PUT", body: { ...lease, expected_version: row.version || 0, kind: kind.value,
          unit: unit.value, method: method.value, source: reference.value, rationale: rationale.value,
          minimum: min.value || null, maximum: max.value || null, nominal: nominal.value || null }
      }));
  }

  function observe(row) {
    const observed = el("input", { required: true, inputmode: "decimal" });
    const evidence = el("textarea", { required: true, maxlength: 2000 });
    form(`Verify ${row.code} · v${row.version}`, limits(row),
      [note(`Use ${row.method} for dataset ${source.dataset_id} · file ${source.file_id}`),
        label("Observed value (" + row.unit + ")", observed), label("Supporting evidence", evidence)],
      "Record observation", () => request(path + "/" + row.code + "/verifications", {
        method: "POST", body: { ...lease, ...source, requirement_id: row.id,
          expected_sequence: row.verifications.at(-1)?.sequence || 0, unit: row.unit,
          observed: observed.value, evidence: evidence.value }
      }));
  }
  load();
}
