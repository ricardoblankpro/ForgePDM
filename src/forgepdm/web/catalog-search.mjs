// Suggestions are advisory. The user can still enter a class if lookup fails.
function suggestClasses(input, list, request, project = () => "") {
  let timer, generation = 0;
  function clear() {
    generation++;
    clearTimeout(timer);
    list.replaceChildren();
  }
  function suggest() {
    clear();
    const version = generation;
    timer = setTimeout(async () => {
      if (!input.isConnected) return;
      const params = new URLSearchParams({ q: input.value.trim().slice(0, 200), limit: "50" });
      if (project()) params.set("project_id", project());
      try {
        const result = await request(`/items/classifications?${params}`);
        if (version === generation && input.isConnected) {
          list.replaceChildren(...result.items.map(row => new Option(row.classification, row.classification)));
        }
      } catch { /* Suggestions are optional. */ }
    }, 180);
  }
  input.addEventListener("focus", suggest);
  input.addEventListener("input", suggest);
  return clear;
}

export function advancedSearch(form, request, project) {
  const panel = form.querySelector("#advanced-search");
  const fields = [...panel.querySelectorAll("[name]")];
  const summary = panel.querySelector("#filter-summary");
  const clearSuggestions = suggestClasses(form.elements.classification,
    panel.querySelector("datalist"), request, project);
  let filters = [];
  function apply() {
    const applied = fields.filter(input => input.value.trim());
    filters = applied.map(input => [input.name, input.value.trim()]);
    const labels = applied.map(input =>
      `${input.labels[0].firstChild.textContent}: ${input.selectedOptions?.[0].textContent || input.value.trim()}`
    );
    summary.textContent = labels.length ? " · Applied — " + labels.join(" · ") : "";
  }
  function reset() {
    clearSuggestions();
    for (const input of fields) input.value = "";
    apply();
  }
  panel.querySelector("#clear-filters").addEventListener("click", () => {
    reset();
    form.requestSubmit();
  });
  return {
    apply, clearSuggestions,
    reset() { reset(); panel.open = false; },
    appendTo(params) { for (const [key, value] of filters) params.set(key, value); }
  };
}

export async function renderClassification(host, revision, editable, ui) {
  const { request, el, button, showError, onSaved } = ui;
  const path = `/revisions/${revision.id}/classification`;
  const section = el("section", { class: "filter-actions" });
  const label = el("span");
  let current;
  host.append(section);
  function display(record) {
    current = record;
    label.textContent = record.classification ? `Classification: ${record.classification}` : "Unclassified";
    section.replaceChildren(label);
    if (editable) section.append(button("Edit classification", edit, { class: "secondary" }));
  }
  async function read() {
    try { display(await request(path)); }
    catch (error) { showError(section, error, read); }
  }
  function edit() {
    const input = el("input", { value: current.classification, maxlength: "200",
      list: "revision-classes", autocomplete: "off" });
    const list = el("datalist", { id: "revision-classes" });
    const result = el("div");
    const save = el("button", { type: "submit", class: "primary", disabled: true }, "Save classification");
    const cancel = button("Cancel", () => dialog.close(), { class: "secondary" });
    const dialog = el("dialog", { class: "review-dialog classification-editor", "aria-labelledby": "class-title" },
      el("form", { onSubmit: submit },
        el("h2", { id: "class-title" }, `Classify revision ${revision.label}`),
        el("label", {}, "Revision classification", input), list,
        el("p", {}, "Choose an existing class, enter a new one or leave blank to clear. Changing the class marks existing material inputs as unreviewed."),
        result, el("div", { class: "filter-actions" }, save, cancel)));
    section.append(dialog);
    const clear = suggestClasses(input, list, request);
    input.addEventListener("input", () => { save.disabled = input.value.trim() === current.classification; });
    dialog.addEventListener("close", () => { clear(); dialog.remove(); });
    dialog.addEventListener("cancel", event => { if (input.disabled) event.preventDefault(); });
    dialog.showModal();

    async function submit(event) {
      event.preventDefault();
      if (save.disabled) return;
      input.disabled = save.disabled = cancel.disabled = true;
      try {
        const record = await request(path, { method: "PUT",
          body: { classification: input.value.trim(), expected_token: current.token } });
        dialog.close();
        display(record);
        if (section.isConnected) onSaved();
      } catch (error) {
        input.disabled = save.disabled = cancel.disabled = false;
        showError(result, error);
        if (error.status === 409) {
          result.append(el("p", {}, "Reopen the Description tab to review the latest revision properties."));
        }
      }
    }
  }
  await read();
}
