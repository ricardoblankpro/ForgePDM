import { reviewActions } from "./review.mjs";

const base = (kind) => (kind === "ECO" ? "/change-orders" : "/change-requests");
const pretty = (s) =>
  (s || "—").replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const idPattern = /^[a-f0-9-]{36}$/i;
const closed = new Set(["released", "implemented", "rejected", "cancelled"]);
export function changeUI(ui) {
  const {
    state,
    request,
    el,
    button,
    dataTable,
    dateLabel,
    navigate,
    setPage,
  } = ui;
  const panel = document.querySelector("#changes-panel");
  const actions = (...nodes) => el("div", { class: "ec-actions" }, nodes);
  const card = (title, ...nodes) =>
    el("section", {}, el("h3", {}, title), nodes);
  const field = (title, node) => {
    node.setAttribute("aria-label", title);
    return el("label", {}, title, node);
  };
  const grid = (...nodes) => el("div", { class: "ec-grid" }, nodes);
  const select = (pairs, value) =>
    el(
      "select",
      {},
      pairs.map((pair) => {
        const [v, label] = Array.isArray(pair) ? pair : [pair, pretty(pair)];
        return el("option", { value: v, selected: v === value }, label);
      }),
    );
  const projects = () =>
    state.projects.map((p) => [p.id, p.project_number + " · " + p.name]);
  const policy = (pid) => request("/projects/" + pid + "/change-policy");
  const link = (r) => btn(r.number, () => go(r.kind + "/" + r.id));
  const newButtons = (rid = "", filter = null) =>
    actions(
      ...["ECR", "ECO"].map((k) =>
        btn(
          k === "ECR" ? "New request" : "New order",
          () =>
            go(
              "new-" +
                k +
                (rid ? "&revision=" + rid : "") +
                (filter?.value ? "&project=" + filter.value : ""),
            ),
          k === "ECO",
        ),
      ),
    );
  const go = (target) => {
    if (location.hash === "#changes=" + target) open();
    else location.hash = "changes=" + target;
  };
  const reset = () => panel.replaceChildren();
  function btn(label, fn, primary = false) {
    const b = button(
      label,
      async () => {
        b.disabled = true;
        const host = b.closest("section, .tab-content") || panel;
        host.querySelector("[role=alert]")?.remove();
        try {
          await fn();
        } catch (err) {
          if (err.name !== "AbortError") {
            const msg = el("p", { role: "alert" }, err.message);
            host.prepend(msg);
            msg.scrollIntoView({ block: "nearest" });
          }
        } finally {
          b.disabled = false;
        }
      },
      { class: primary ? "primary" : "secondary" },
    );
    return b;
  }
  async function open() {
    if (!state.user || state.user.must_change_password) return;
    setPage("changes");
    const root = el("div", {}, "Loading changes…");
    panel.replaceChildren(root);
    const params = new URLSearchParams(location.hash.slice(1)),
      route = params.get("changes");
    const [kind, id] = route.split("/"),
      rid = params.get("revision");
    try {
      if (rid && !idPattern.test(rid)) throw Error("Invalid revision");
      root.replaceChildren(
        actions(
          ["ECR", "ECO", "new-ECO", "new-ECR"].includes(kind) &&
            btn("All changes", () => go("all")),
          btn("Refresh", open),
        ),
      );
      if (["ECR", "ECO"].includes(kind) && idPattern.test(id))
        await detail(root, await request(base(kind) + "/" + id), rid);
      else if (["new-ECR", "new-ECO"].includes(kind))
        await editor(
          root,
          { kind: kind.slice(4) },
          rid,
          params.get("from"),
          params.get("project"),
        );
      else await dashboard(root, route, rid);
    } catch (e) {
      ui.showError(root, e, open);
    }
  }
  async function forRevision(host, revision) {
    try {
      const data = await request("/revisions/" + revision.id + "/changes");
      host.replaceChildren(
        el(
          "h3",
          {},
          data.controlled ? "Controlled revision" : "Revision changes",
        ),
        newButtons(revision.id),
        data.items.length ? table(data.items) : "No related changes.",
      );
    } catch (e) {
      ui.showError(host, e, () => forRevision(host, revision));
    }
  }
  const late = (r) =>
    r.due &&
    !closed.has(r.state) &&
    r.due < new Date().toLocaleDateString("sv-SE");
  function table(records, notice = false, rid = "") {
    return dataTable(
      ["Number", "Title", "Status", "Priority", "Due", "Project"],
      records.map((r) => [
        btn(notice ? r.number.replace("ECO", "ECN") : r.number, () =>
          go(r.kind + "/" + r.id + (rid ? "&revision=" + rid : "")),
        ),
        r.title,
        pretty(r.state),
        pretty(r.priority),
        el(
          "span",
          { class: late(r) ? "ec-late" : "" },
          r.due || "—",
          late(r) ? " · overdue" : "",
        ),
        state.projects.find((p) => p.id === r.project_id)?.project_number ||
          "—",
      ]),
    );
  }
  async function dashboard(root, route, rid) {
    const all = (
      await Promise.all(["ECO", "ECR"].map((k) => request(base(k))))
    ).flatMap((r) => r.items);
    const me = state.user.id,
      groups = {
        all: ["All", () => true],
        mine: [
          "My changes",
          (r) =>
            [r.engineer_id, r.created_by].includes(me) && !closed.has(r.state),
        ],
        approvals: ["My approvals", (r) => r.pending_reviewer === me],
        requests: ["Requests", (r) => r.kind === "ECR"],
        orders: ["Orders", (r) => r.kind === "ECO"],
        notices: ["Notices", (r) => r.state === "released"],
        late: ["Overdue", late],
      };
    const q = el("input", { type: "search", placeholder: "Number or title" }),
      project = select([["", "All projects"], ...projects()], state.project),
      status = select([
        ["", "All states"],
        ...new Set(all.map((r) => r.state)),
      ]),
      person = select([
        ["", "Anyone"],
        [me, "Me"],
      ]);
    const result = el("div"),
      settings = el("div"),
      tabs = actions();
    function render() {
      const rows = all.filter(
        (r) =>
          (!project.value || r.project_id === project.value) &&
          (!status.value || status.value === r.state) &&
          (!person.value || r.engineer_id === person.value) &&
          (r.number + " " + r.title)
            .toLowerCase()
            .includes(q.value.toLowerCase().replace(/^ecn-/, "eco-")),
      );
      tabs.replaceChildren(
        ...Object.entries(groups).map(([key, [label, test]]) =>
          btn(
            label + " · " + rows.filter(test).length,
            () => {
              route = key;
              render();
            },
            route === key,
          ),
        ),
      );
      const entries = rows.filter(
        (Object.hasOwn(groups, route) ? groups[route] : groups.all)[1],
      );
      result.replaceChildren(
        entries.length
          ? table(entries, route === "notices", rid)
          : el("p", {}, "No matching changes."),
      );
    }
    async function config() {
      settings.replaceChildren();
      const pid = project.value;
      person.replaceChildren(
        el("option", { value: "" }, "Anyone"),
        el("option", { value: me }, "Me"),
      );
      render();
      if (!pid) return;
      try {
        const p = await policy(pid);
        if (project.value !== pid) return;
        for (const m of p.members)
          if (m.id !== me)
            person.append(
              el("option", { value: m.id }, m.display_name || m.username),
            );
        settings.append(
          actions(
            p.controlled
              ? "Controlled · Independent approval required"
              : "Standard · Ordinary revisions available",
            p.role === "owner" &&
              btn(
                p.controlled ? "Switch to Standard" : "Switch to Controlled",
                async () => {
                  if (
                    confirm(
                      "Change the project policy? Existing controlled orders retain their controls.",
                    )
                  ) {
                    await request("/projects/" + pid + "/change-policy", {
                      method: "PUT",
                      body: { version: p.version, controlled: !p.controlled },
                    });
                    await config();
                  }
                },
              ),
          ),
        );
      } catch (e) {
        settings.textContent = e.message;
      }
    }
    project.onchange = config;
    q.oninput = status.onchange = person.onchange = render;
    root.append(
      newButtons(rid, project),
      card(
        "Change register",
        grid(
          field("Search", q),
          field("Project", project),
          field("Status", status),
          field("Responsible engineer", person),
        ),
        settings,
        tabs,
        result,
      ),
    );
    await config();
  }
  async function save(r, path, body, method = "POST") {
    const saved = await request(
      base(r.kind) + (r.id ? "/" + r.id : "") + path,
      {
        method,
        body: {
          operation_id: crypto.randomUUID(),
          version: r.version,
          ...body,
        },
      },
    );
    if (state.page === "changes") {
      go(saved.kind + "/" + saved.id);
    }
  }
  async function editor(root, r, rid, from, selectedProject) {
    const eco = r.kind === "ECO",
      prior = rid ? await request("/revisions/" + rid + "/changes") : null;
    const pinned = rid ? await request("/revisions/" + rid) : null;
    const item = pinned ? await request("/items/" + pinned.item_id) : null;
    const source =
      from && idPattern.test(from)
        ? await request("/change-requests/" + from)
        : null;
    const project = select(
      [["", "Choose a project"], ...projects()],
      r.project_id ||
        source?.project_id ||
        selectedProject ||
        prior?.projects[0] ||
        state.project,
    );
    project.disabled = !!r.id || !!source;
    const fields = {},
      inputs = [];
    function add(key, label, choices, initial, type = "text") {
      const value = r[key] ?? source?.[key] ?? initial ?? "";
      const input = choices
        ? select(choices, value)
        : el(type === "area" ? "textarea" : "input", { type, value });
      fields[key] = input;
      inputs.push(field(label, input));
    }
    add("title", "Title");
    add("description", "Reason for change", null, "", "area");
    add("solution", "Proposed solution", null, "", "area");
    add("origin", "Origin", [
      "engineering",
      "production",
      "quality",
      "supplier",
      "customer",
    ]);
    add("category", "Category", [
      "correction",
      "improvement",
      "cost",
      "safety",
      "obsolescence",
    ]);
    add(
      "priority",
      "Priority",
      ["low", "normal", "high", "critical"],
      "normal",
    );
    add("due", "Due date", null, "", "date");
    if (eco) {
      add("instructions", "Implementation instructions", null, "", "area");
      add("cut_in", "Production cut-in", [
        ["", "Choose…"],
        "immediate",
        "date",
        "serial",
        "order",
        "stock_exhausted",
        "not_applicable",
      ]);
      add("effective_value", "Date, serial or order");
      add("manufacturing_owner", "Manufacturing owner");
    }
    const roles = el("div");
    root.append(
      card(
        r.id
          ? "Edit draft"
          : eco
            ? "New engineering change order"
            : "New engineering change request",
        grid(field("Project", project)),
        rid &&
          el(
            "p",
            {},
            "Includes " +
              item.number +
              " / " +
              pinned.label +
              " · " +
              pretty(pinned.lifecycle_state),
          ),
        grid(inputs),
        roles,
      ),
    );
    async function configure() {
      const pid = project.value;
      roles.replaceChildren();
      if (!pid) {
        roles.append(
          state.projects.length
            ? "Select a project to choose participants."
            : "Create or join a project first.",
        );
        return;
      }
      try {
        const p = await policy(pid);
        if (pid !== project.value) return;
        const people = p.members.map((m) => [
          m.id,
          m.display_name || m.username,
        ]);
        if (!people.some(([id]) => id === state.user.id))
          people.unshift([state.user.id, state.user.username]);
        const engineer = select(people, r.engineer_id || state.user.id);
        const controlled = r.controlled || prior?.controlled || p.controlled;
        const template = select(
          [
            ...(controlled ? [] : [["individual", "Individual"]]),
            ["engineering", "Engineering"],
            ["engineering_manufacturing", "Engineering then manufacturing"],
          ],
          r.template,
        );
        const reviewers = [0, 1].map((i) =>
          select([["", "Select reviewer"], ...people], r.reviewers?.[i]),
        );
        const steps = el("div");
        template.onchange = () =>
          steps.replaceChildren(
            grid(
              ...reviewers
                .slice(
                  0,
                  template.selectedIndex < 0 || template.value === "individual"
                    ? 0
                    : template.value === "engineering"
                      ? 1
                      : 2,
                )
                .map((s, i) =>
                  field(
                    i ? "Manufacturing reviewer" : "Engineering reviewer",
                    s,
                  ),
                ),
            ),
          );
        template.onchange();
        const links =
          eco && !r.id
            ? (await request("/change-requests")).items.filter(
                (a) => a.state === "accepted" && a.project_id === pid,
              )
            : [];
        if (pid !== project.value) return;
        const requests = links.map((a) =>
          el("input", {
            type: "checkbox",
            value: a.id,
            checked: from === a.id,
          }),
        );
        roles.replaceChildren(
          grid(
            field("Assigned engineer", engineer),
            eco && field("Approval workflow", template),
          ),
          eco ? steps : "",
          requests.length
            ? el(
                "details",
                { open: true },
                el("summary", {}, "Accepted requests"),
                requests.map((box, i) =>
                  el(
                    "p",
                    {},
                    el(
                      "label",
                      {},
                      box,
                      " " + links[i].number + " · " + links[i].title,
                    ),
                  ),
                ),
              )
            : "",
          btn(
            r.id ? "Save draft" : "Create draft",
            async () => {
              const details = Object.fromEntries(
                Object.entries(fields).map(([k, v]) => [k, v.value.trim()]),
              );
              const title = details.title;
              delete details.title;
              if (!title || !details.description)
                throw Error("Enter a title and reason for change.");
              details.due ||= null;
              if (eco) {
                details.cut_in ||= null;
                details.template = template.value;
                details.reviewers = reviewers
                  .filter((s) => steps.contains(s) && s.value)
                  .map((s) => s.value);
              }
              await save(
                r,
                "",
                {
                  title,
                  engineer_id: engineer.value,
                  details,
                  ...(r.id
                    ? {}
                    : {
                        project_id: pid,
                        revision_ids: rid ? [rid] : [],
                        request_ids: requests
                          .filter((b) => b.checked)
                          .map((b) => b.value),
                      }),
                },
                r.id ? "PATCH" : "POST",
              );
            },
            true,
          ),
        );
      } catch (e) {
        roles.textContent = e.message;
      }
    }
    project.onchange = configure;
    await configure();
  }
  async function detail(root, r, rid) {
    const eco = r.kind === "ECO",
      s = r.state,
      me = state.user.id,
      owner = r.role === "owner",
      editorRole = r.role !== "viewer",
      coordinator = owner || (editorRole && !r.controlled);
    const author = [r.engineer_id, r.created_by].includes(me),
      engineer = r.engineer_id === me && editorRole;
    const mutable =
      (owner || (author && (!eco || editorRole))) &&
      ["draft", "authorized", "in_work"].includes(s);
    const p = await policy(r.project_id),
      name = (id) =>
        p.members.find((m) => m.id === id)?.display_name ||
        (me === id ? state.user.username : id);
    const download = (label, path, filename) =>
      btn(label, async () => {
        const href = URL.createObjectURL(await request(path, { binary: true }));
        el("a", { href, download: filename }).click();
        setTimeout(() => URL.revokeObjectURL(href), 20000);
      });
    const summary = card(
      r.number + " · " + r.title,
      el(
        "strong",
        {},
        pretty(s) +
          " · " +
          (r.controlled ? "Controlled" : "Standard") +
          " · " +
          name(r.engineer_id),
      ),
      el("p", {}, r.description),
      el("p", {}, r.solution),
      el(
        "p",
        {},
        [r.origin, r.category, r.priority, r.due]
          .filter(Boolean)
          .map(pretty)
          .join(" · "),
      ),
      eco &&
        el(
          "p",
          {},
          [
            pretty(r.template),
            ...r.reviewers.map(name),
            r.instructions,
            "Cut-in " + pretty(r.cut_in),
            r.effective_value,
            r.manufacturing_owner,
          ]
            .filter(Boolean)
            .join(" · "),
        ),
      actions(
        r.related.map(link),
        s === "accepted" &&
          !r.related.length &&
          editorRole &&
          btn("Create order from request", () => go("new-ECO&from=" + r.id)),
        s === "released" &&
          download(
            "Download " + r.number.replace("ECO", "ECN") + " PDF",
            base(r.kind) + "/" + r.id + "/notice?format=pdf",
            r.number.replace("ECO", "ECN") + ".pdf",
          ),
        mutable &&
          s === "draft" &&
          btn("Edit draft", async () => {
            summary.remove();
            await editor(root, r);
          }),
      ),
    );
    root.append(summary);
    const target = el("div");
    const pin = (rev) =>
      rev
        ? btn(rev.number + " / " + rev.label, () =>
            navigate(rev.item_id, rev.id),
          )
        : "—";
    function objectForm(o = {}) {
      const source = el("input", {
          value: o.source_id || "",
          readOnly: !!o.id,
        }),
        result = el("input", {
          value: o.result_id || o.replacement_id || "",
          readOnly: !!o.result_id,
        });
      const action = select(
        eco
          ? [
              "revise",
              "introduce",
              "obsolete",
              "replace",
              "remove",
              "unchanged",
              "investigate",
            ]
          : ["affected"],
        o.action,
      );
      const reason = el("input", { value: o.reason || "" }),
        stock = select(
          [
            ["", "Choose…"],
            "use",
            "rework",
            "scrap",
            "return",
            "quarantine",
            "not_applicable",
          ],
          o.stock,
        ),
        instructions = el("input", { value: o.instructions || "" });
      if (o.id && s !== "draft") {
        action.disabled = reason.disabled = true;
      }
      const query = el("input", { type: "search", placeholder: "Item number" }),
        matches = actions();
      const lookup = btn("Find revisions", async () => {
        const items = (
          await request(
            "/items?q=" + encodeURIComponent(query.value.trim()) + "&limit=10",
          )
        ).items;
        matches.replaceChildren(
          "Choose an item ",
          ...items.map((i) =>
            btn(i.number, async () => {
              const revs = (await request("/items/" + i.id + "/revisions"))
                .items;
              matches.replaceChildren(
                ...revs.map((v) =>
                  btn(
                    i.number + " / " + v.label + " · " + v.lifecycle_state,
                    () => {
                      if (
                        action.value === "introduce" ||
                        (action.value === "replace" && source.value) ||
                        o.id
                      )
                        result.value = v.id;
                      else source.value = v.id;
                    },
                  ),
                ),
              );
            }),
          ),
        );
      });
      target.replaceChildren(
        card(
          "Revision disposition",
          grid(
            field("Action", action),
            field("Reason", reason),
            eco && field("Stock disposition", stock),
            eco && field("Instructions", instructions),
          ),
          (!o.id || (eco && !o.result_id)) &&
            grid(
              field(o.id ? "Find result" : "Find affected revision", query),
              actions(lookup),
            ),
          matches,
          grid(
            field("Source revision ID", source),
            eco && field("Result or replacement revision ID", result),
          ),
          actions(
            btn(
              "Save disposition",
              () =>
                save(r, "/objects", {
                  action: action.value,
                  source_id:
                    action.value === "introduce" ? null : source.value || null,
                  result_id:
                    action.value === "replace" ? null : result.value || null,
                  replacement_id:
                    action.value === "replace" ? result.value || null : null,
                  reason: reason.value,
                  stock: stock.value || null,
                  instructions: instructions.value,
                }),
              true,
            ),
            btn("Close", () => target.replaceChildren()),
          ),
        ),
      );
      target.scrollIntoView({ block: "nearest" });
    }
    root.append(
      card(
        "Affected revisions",
        dataTable(
          ["Before", "After", "Action", "Reason", "Stock", "Review"],
          r.objects.map((o) => [
            pin(o.source),
            pin(o.result || o.replacement),
            pretty(o.action),
            o.reason,
            el("span", {}, pretty(o.stock), " ", o.instructions),
            actions(
              mutable && btn("Edit", () => objectForm(o)),
              o.result &&
                reviewActions(
                  {
                    item: o.result,
                    revision: o.result,
                    revisions: [o.result, o.source].filter(Boolean),
                  },
                  ui,
                ),
            ),
          ]),
        ),
        mutable && btn("Add revision", () => objectForm()),
        target,
      ),
    );
    if (
      rid &&
      mutable &&
      !r.objects.some((o) => [o.result_id, o.source_id].includes(rid))
    ) {
      const revision = await request("/revisions/" + rid);
      if (revision.lifecycle_state === "working" && eco) {
        const revs = (
          await request("/items/" + revision.item_id + "/revisions")
        ).items;
        const before = revs.find((v) => v.sequence === revision.sequence - 1);
        objectForm(
          r.objects.find((o) => before && o.source_id === before.id)
            ? {
                ...r.objects.find((o) => o.source_id === before.id),
                result_id: rid,
              }
            : {
                source_id: before?.id,
                result_id: rid,
                action: before ? "revise" : "introduce",
              },
        );
      } else objectForm({ source_id: rid });
    }
    if (eco) {
      const impact = await request(base(r.kind) + "/" + r.id + "/impact");
      root.append(
        card(
          "Where used · " + impact.paths.length + " paths",
          !impact.complete &&
            el(
              "p",
              { role: "alert" },
              "Incomplete impact assessment. Check project access and traversal limits.",
            ),
          impact.other_orders?.length
            ? el("p", {}, "Other orders · " + impact.other_orders.join(", "))
            : null,
          impact.paths.map((path) => {
            const parent = path.at(-1).parent_revision_id,
              known = r.objects.find((o) =>
                [o.result_id, o.source_id].includes(parent),
              );
            return actions(
              r.objects.find((o) => o.source_id === path[0].child_revision_id)
                ?.source?.number,
              path.map(
                (e) =>
                  " → " +
                  e.parent_number +
                  " / " +
                  e.parent_label +
                  " (" +
                  e.kind +
                  ")",
              ),
              known
                ? pretty(known.action)
                : mutable &&
                    btn("Record decision", () =>
                      objectForm({ source_id: parent, action: "unchanged" }),
                    ),
            );
          }),
        ),
      );
    }
    const file = el("input", { type: "file", "aria-label": "Evidence file" });
    root.append(
      card(
        "Evidence",
        r.attachments.map((f) =>
          download(
            f.original_filename,
            "/changes/" + r.id + "/attachments/" + f.id,
            f.original_filename,
          ),
        ),
        mutable &&
          actions(
            file,
            btn("Attach file", async () => {
              const f = file.files[0];
              if (!f || f.size > 10485760)
                throw Error("Choose a file up to 10 MiB.");
              const content = await new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = () => resolve(reader.result.split(",")[1]);
                reader.onerror = reject;
                reader.readAsDataURL(f);
              });
              await save(r, "/attachments", { filename: f.name, content });
            }),
          ),
      ),
    );
    const reason = el("textarea"),
      commands = actions();
    function allow(enabled, decision, label, primary = false) {
      if (!enabled) return;
      commands.append(
        btn(
          label,
          async () => {
            if (
              decision === "release" &&
              !confirm(
                "Release every approved result and apply the listed obsolescences together?",
              )
            )
              return;
            const direct = ["submit", "authorize", "release"].includes(
              decision,
            );
            await save(r, direct ? "/" + decision : "/decisions", {
              reason: reason.value,
              ...(direct ? {} : { decision }),
            });
          },
          primary,
        ),
      );
    }
    if (!eco) {
      allow(mutable, "submit", "Submit request", true);
      allow(editorRole && s === "submitted", "review", "Start review", true);
      if (editorRole && s === "under_review") {
        allow(true, "accept", "Accept", true);
        allow(true, "defer", "Defer");
        allow(true, "reject", "Reject");
      }
      allow(editorRole && s === "deferred", "reopen", "Reopen");
    } else {
      allow(coordinator && s === "draft", "authorize", "Authorize", true);
      allow(engineer && s === "authorized", "start", "Start work");
      allow(
        engineer && ["authorized", "in_work"].includes(s),
        "submit",
        "Submit for review",
        true,
      );
      allow(me === r.pending_reviewer, "approve", "Approve", true);
      allow(me === r.pending_reviewer, "rework", "Request rework");
      allow(editorRole && s === "approved", "release", "Release ECO", true);
      allow(
        (owner || engineer) && ["approved", "in_review"].includes(s),
        "withdraw",
        "Withdraw",
      );
      allow(
        coordinator && ["authorized", "in_work"].includes(s),
        "rescope",
        "Return to draft",
      );
      allow(
        !closed.has(s) && (coordinator || (author && s === "draft")),
        "cancel",
        "Cancel order",
      );
    }
    if (commands.children.length)
      root.append(
        card("Next action", grid(field("Decision reason", reason)), commands),
      );
    if (r.approvals.length)
      root.append(
        card(
          "Approvals",
          dataTable(
            ["Round", "Step", "Reviewer", "Decision", "Comment"],
            r.approvals.map((a) => [
              a.round,
              a.step,
              name(a.reviewer_id),
              pretty(a.decision || "pending"),
              a.reason,
            ]),
          ),
        ),
      );
    root.append(
      card(
        "History",
        dataTable(
          ["When", "Who", "Action", "State", "Reason"],
          [...r.history]
            .reverse()
            .map((h) => [
              dateLabel(h.occurred_at),
              name(h.actor_id),
              pretty(h.action),
              pretty(h.state),
              h.reason,
            ]),
        ),
      ),
    );
  }
  return { open, reset, go, forRevision };
}
