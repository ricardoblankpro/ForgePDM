// Keep only unconfirmed input. A lost response must never trigger a new plan.
export function saveAsJournal(actor, revision, request, storage = globalThis.localStorage) {
  const key = `forgepdm.save-as.v1:${actor}:${revision}`;
  const path = `/revisions/${revision}/save-as`;
  function pending() {
    const raw = storage.getItem(key);
    if (raw === null) return null;
    const body = JSON.parse(raw);
    if (!body || typeof body.plan_id !== "string" || !body.plan_id ||
        typeof body.name !== "string" || !Array.isArray(body.duplicate_revision_ids) ||
        body.duplicate_revision_ids.some(id => typeof id !== "string")) {
      throw new Error("The pending Save As record needs inspection. It has been preserved.");
    }
    return body;
  }
  async function submit(body) {
    const raw = JSON.stringify(body);
    const execute = async () => {
      const existing = storage.getItem(key);
      if (existing !== null && existing !== raw) {
        throw new Error("Another copy is pending. Close and reopen Save As to recover it.");
      }
      storage.setItem(key, raw);
      try {
        const result = await request(path, { method: "POST", body });
        if (storage.getItem(key) === raw) storage.removeItem(key);
        return result;
      } catch (error) {
        if ([409, 422].includes(error.status) && storage.getItem(key) === raw) storage.removeItem(key);
        throw error;
      }
    };
    return globalThis.navigator?.locks ? navigator.locks.request(key, execute) : execute();
  }
  return { pending, submit, preview: body => request(path + "/preview", { method: "POST", body }) };
}

export function saveAsAction({ item, revision, user }, ui) {
  const { el, button, dataTable, request, showError, onCreated } = ui;
  const action = button("Save As…", open, { class: "secondary" });
  function open() {
    const name = el("input", { value: item.name, maxlength: 200, required: true, onInput: invalidate });
    const close = button("Close", () => dialog.close(), { class: "secondary" });
    const refresh = button("Update preview", preview, { class: "secondary" });
    const create = button("Create copy", submit, { class: "primary", disabled: true });
    const status = el("div", { role: "status" });
    const errorBox = el("div");
    const table = el("div");
    const controls = el("div", { class: "review-controls" },
      el("div", { class: "review-side" }, el("label", {}, "New assembly name", name)), refresh);
    const dialog = el("dialog", { class: "review-dialog save-as", "aria-labelledby": "save-as-title" },
      el("header", {}, el("h2", { id: "save-as-title" }, `Save As · ${item.number} / ${revision.label}`), close),
      controls, el("div", { class: "review-result" }, errorBox, table),
      el("footer", {}, status, create));
    action.after(dialog);
    dialog.addEventListener("close", () => dialog.remove());
    dialog.addEventListener("cancel", event => { if (close.disabled) event.preventDefault(); });
    dialog.showModal();

    let journal, plan;
    const selected = new Set();
    try {
      journal = saveAsJournal(user.id, revision.id, request);
      plan = journal.pending();
      if (plan) recover();
      else preview();
    } catch (error) {
      controls.hidden = create.hidden = true;
      showError(errorBox, error);
    }

    function recover() {
      controls.hidden = true;
      table.replaceChildren(el("p", {}, `Copy “${plan.name}” has an unknown result. Retry the original request to finish or retrieve the existing copy.`));
      create.textContent = "Retry same copy";
      create.disabled = false;
      status.textContent = "Awaiting confirmation";
    }

    function invalidate() {
      plan = null;
      create.disabled = true;
      refresh.disabled = !name.value.trim();
      status.textContent = refresh.disabled ? "Enter a name for the new assembly." : "Choose Update preview to see the new numbers.";
      for (const target of table.querySelectorAll(".save-target")) target.textContent = "—";
    }

    function rowCells(row) {
      const source = `${row.number} · Rev ${row.revision}`;
      const details = el("details", {}, el("summary", {}, "Source IDs"),
        el("div", {}, `Revision ${row.revision_id}`),
        row.file_id && el("div", {}, `Dataset ${row.dataset_id}`),
        row.file_id && el("div", {}, `File ${row.file_id}`));
      const target = row.action === "copy" ? `${row.target_number} · Rev A` : source;
      const choice = row.can_duplicate ? el("label", { class: "review-check" },
        el("input", { type: "checkbox", "aria-label": "Copy " + source, checked: row.action === "copy",
          onChange(event) {
            if (event.target.checked) selected.add(row.revision_id);
            else selected.delete(row.revision_id);
            invalidate();
          } }), "Copy") : row.action === "copy" ? "New assembly" : "Reuse";
      return [el("div", {}, el("strong", {}, source), el("div", {}, row.name), row.newer_upload && el("strong", {}, "Newer upload available. Open uses the latest upload of this revision."), details),
        choice, el("strong", { class: "save-target" }, target)];
    }

    async function preview() {
      const input = { name: name.value.trim(), duplicate_revision_ids: [...selected] };
      plan = null;
      create.disabled = true;
      controls.hidden = false;
      name.disabled = refresh.disabled = true;
      create.textContent = "Create copy";
      errorBox.replaceChildren();
      table.inert = true;
      status.textContent = "Preparing preview…";
      try {
        const result = await journal.preview(input);
        if (!dialog.isConnected || !dialog.open) return;
        name.value = result.name;
        table.replaceChildren(
          el("p", {}, "Check a part to give it a new number. Unchecked parts and subassemblies keep their revisions. The copy excludes PDF attachments and previews."),
          dataTable(["Source", "Action", "Result"], result.rows.map(rowCells), "", "Save As preview"));
        plan = { ...input, plan_id: result.plan_id };
        const count = result.rows.filter(row => row.action === "copy").length;
        status.textContent = `${count} new · ${result.rows.length - count} reused · Working revision A for new items`;
        create.disabled = false;
      } catch (error) {
        invalidate();
        status.textContent = "Preview unavailable";
        showError(errorBox, error);
      } finally {
        table.inert = false;
        name.disabled = refresh.disabled = false;
      }
    }

    async function submit() {
      if (!plan || create.disabled) return;
      close.disabled = create.disabled = true;
      controls.inert = table.inert = true;
      errorBox.replaceChildren();
      status.textContent = "Creating copy…";
      try {
        const copy = await journal.submit(plan);
        if (!dialog.isConnected || !dialog.open) return;
        dialog.close();
        onCreated(copy);
      } catch (error) {
        if (!dialog.isConnected || !dialog.open) return;
        showError(errorBox, error);
        if ([409, 422].includes(error.status)) {
          controls.hidden = false;
          name.value = plan.name;
          plan = null;
          table.replaceChildren();
          selected.clear();
          status.textContent = "Review a fresh preview and select parts again.";
        } else recover();
      } finally {
        controls.inert = table.inert = close.disabled = false;
      }
    }
  }
  return action;
}
