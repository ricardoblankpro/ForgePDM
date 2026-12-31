import { changeUI } from "./changes.mjs";
import { advancedSearch, renderClassification } from "./catalog-search.mjs";
import { reviewActions } from "./review.mjs";
import { saveAsAction } from "./save-as.mjs";
import { bomViews, reportRows, reportMass, reportSummary } from "./bom-report.mjs";
import { materialsUI } from "./materials.mjs";
import { managementUI } from "./management.mjs";
import { drawingViewer } from "./drawings.mjs";
import { localizationUI } from "./localization.mjs";
import { API } from "./api.mjs";
import { thumbnailViewer } from "./thumbnails.mjs";
import { readRoute, routeFor, fileSize, dateLabel, stateLabel } from "./model.mjs";

const $ = selector => document.querySelector(selector);
const api = new API();
const localeUI = localizationUI({api,el,button,onChange:refreshTranslationPresentation});
const languagePicker = el('select', {'aria-label':'Description language',onChange:()=>{api.language=languagePicker.value;state.cache={};loadItems();if(state.item)loadDetail({tab:state.tab});}}, el('option',{value:'en'},'English descriptions'),el('option',{value:'pt-BR'},'Descrições em português'));
$('#advanced-search').before(languagePicker);
const previewUI = thumbnailViewer({api, el});
const state = { user: null, projects: [], items: [], query: "", project: "", offset: 0,
  hasMore: false, item: null, revision: null, revisions: [], tab: "overview",
  cache: {}, expanded: new Set(), bomView: "indented", page: "catalog", historyAll: false };
let session = new AbortController();
let listVersion = 0;
let detailVersion = 0;
let tabVersion = 0;
let toastTimer;
let management;
const filters = advancedSearch($("#search-form"), request, () => state.project);
const materialUI = materialsUI({api, el, button, state,
  classification(host, revision, editable) {
    renderClassification(host, revision, editable, { request, el, button, showError, onSaved: loadItems });
  },
  descriptionSaved(revision, record) {
    // Material changes can move this row into or out of the applied filters.
    if (state.user) loadItems();
    if (state.revision?.id !== revision.id) return;
    state.revision.description_record = record;
    state.revision.localized_description = null;
    const title = $(".detail-name");
    if (title) title.textContent = record.description || "No description assigned.";
  }
});
document.querySelector("#new-material").addEventListener("click", async()=>{
  const host=document.querySelector("#detail");
  materialUI.create(host, item=>navigate(item.id,item.current_revision_id));
});
const drawingUI = drawingViewer({ state, request, el, button, dateLabel });

function el(tag, attrs = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (name.startsWith("on")) element.addEventListener(name.slice(2).toLowerCase(), value);
    else if (name === "class") element.className = value;
    else if (name === "value") element.value = value;
    else if (value !== false && value != null) element.setAttribute(name, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child != null && child !== false) element.append(child);
  }
  return element;
}
function icon(kind = "part") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.35");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", kind === "assembly" ?
    "m3 7 9-5 9 5-9 5Z M3 7v10l9 5 9-5V7 M12 12v10 M3 12l9 5 9-5" :
    "m4 7 8-4 8 4v10l-8 4-8-4Z M4 7l8 4 8-4 M12 11v10");
  svg.append(path);
  return svg;
}
function badge(value) { return el("span", { class: `badge ${["working", "released", "obsolete"].includes(value) ? value : ""}` }, stateLabel(value)); }
function button(text, handler, attrs = {}) { return el("button", { type: "button", onClick: handler, ...attrs }, text); }
function loading(text = "Loading…") { return el("div", { class: "loading", role: "status" }, el("span", { class: "spinner", "aria-hidden": "true" }), text); }
function empty(title, text, kind = "part") {
  return el("div", { class: "empty-state" }, el("div", { class: "empty-symbol" }, icon(kind)), el("h2", {}, title), el("p", {}, text));
}
function showError(target, error, retry) {
  if (error.name === "AbortError" || !state.user) return;
  target.replaceChildren(el("div", { class: "inline-error", role: "alert" },
    el("div", {}, error.message || "The server could not be reached."),
    retry && button("Try again", retry, { class: "secondary" })));
}
function toast(message) {
  $("#toast").textContent = message; $("#toast").hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { $("#toast").hidden = true; }, 5000);
}
function request(path, options = {}) { return api.request(path, { signal: session.signal, ...options }); }
async function refreshTranslationPresentation(item,revision) {
  if(!state.user||state.item?.id!==item.id||state.revision?.id!==revision.id)return;
  const version=detailVersion;
  const sources=await request(`/items/${item.id}/localized-texts?revision_id=${revision.id}&language=${encodeURIComponent(api.language)}`);
  if(version!==detailVersion||state.item?.id!==item.id||state.revision?.id!==revision.id)return;
  const resolved=sources.find(s=>s.field==='description')?.resolved;
  state.revision.localized_description=resolved||null;
  const title=document.querySelector('.detail-name');
  if(title)title.textContent=resolved?.text||'No description assigned.';
  await loadItems();
}
function resetSession(message = "") {
  changes.reset();
  localeUI.reset();
  api.language = 'en'; languagePicker.value = 'en';
  previewUI.reset();
  drawingUI.reset();
  management?.reset();
  session.abort(); session = new AbortController(); api.token = null;
  listVersion++; detailVersion++; tabVersion++;
  Object.assign(state, { user: null, items: [], projects: [], item: null, revision: null, revisions: [], cache: {}, offset: 0, project: "", query: "", page: "catalog" });
  $("#workspace").hidden = true; $("#login-screen").hidden = false;
  $("#items-list").replaceChildren(); $("#detail").replaceChildren();
  $("#project-links").replaceChildren(); $("#project-cards").replaceChildren();
  $("#account-name").textContent = ""; $("#account-avatar").textContent = "";
  $("#project-filter").replaceChildren(el("option", { value: "" }, "All accessible projects"));
  $("#series-filter").value = "";
  filters.reset();
  $("#list-count").textContent = $("#page-number").textContent = "";
  $("#refresh-items").disabled = false; $("#refresh-items").textContent = "Refresh";
  $("#refresh-items").removeAttribute("aria-busy");
  $("#search").value = ""; $(".skip-link").setAttribute("href", "#main");
  $("#password").value = "";
  $("#login-error").textContent = message; $("#login-error").hidden = !message;
  document.title = "ForgePDM · Engineering workspace";
}
api.onExpired = () => resetSession("Your session has expired. Sign in again to continue.");

$("#login-form").addEventListener("submit", async event => {
  event.preventDefault();
  const submit = $("#login-button"); submit.disabled = true;
  $("#login-error").hidden = true;
  try {
    const result = await api.request("/auth/login", { method: "POST", body: {
      username: $("#username").value.trim(), password: $("#password").value
    } });
    api.token = result.access_token; state.user = result.user;
    $("#password").value = "";
    $("#login-screen").hidden = true; $("#workspace").hidden = false;
    $(".skip-link").setAttribute("href", "#workspace-main");
    $("#account-name").textContent = result.user.display_name || result.user.username;
    $("#account-avatar").textContent = (result.user.display_name || result.user.username).slice(0, 2).toUpperCase();
    $("#search").value = "";
    for (const nav of document.querySelectorAll(".nav-button")) nav.hidden = result.user.must_change_password || (nav.id === "nav-users" && result.user.role !== "admin");
    document.querySelector("#nav-account").hidden = false;
    if (result.user.must_change_password) { setPage("account"); return; }
    if (!location.hash.startsWith("#changes=")) setPage("catalog");
    renderEmptyDetail();
    loadProjects().then(() => { if (state.user && location.hash.startsWith("#changes=")) changes.open(); }); loadItems();
    if (readRoute(location.hash).itemId) loadDetail();
    $("#workspace-main").focus();
  } catch (error) {
    $("#login-error").textContent = error.status === 401 ? "The username or password is incorrect." : (error.message || "Could not reach ForgePDM.");
    $("#login-error").hidden = false;
  } finally { submit.disabled = false; $("#password").value = ""; }
});
$("#logout").addEventListener("click", () => {
  const revoke = api.request("/auth/logout", { method: "POST" });
  resetSession();
  revoke.catch(() => toast("Signed out locally. The server could not confirm session revocation."));
});

async function loadProjects() {
  const currentSession = session;
  try {
    const rows = await api.allPages("/projects", session.signal);
    if (currentSession !== session || !state.user) return;
    state.projects = rows;
    if (state.project && !rows.some(project => project.id === state.project)) {
      state.project = ""; state.offset = 0; loadItems();
    }
    $("#project-filter").replaceChildren(el("option", { value: "" }, "All accessible projects"),
      ...rows.map(p => el("option", { value: p.id }, `${p.project_number} · ${p.name}`)));
    $("#project-filter").value = state.project;
    $("#project-links").replaceChildren(...rows.map(p => button(p.project_number, () => chooseProject(p.id), {
      class: "project-nav", title: p.name
    })));
    if (!rows.length) $("#project-links").append(el("p", { class: "small-muted" }, "No assigned projects"));
    renderProjects();
  } catch (error) {
    if (error.name !== "AbortError" && state.user) {
      $("#project-links").replaceChildren(button("Retry loading projects", loadProjects, { class: "project-nav" }));
      showError($("#project-cards"), error, loadProjects);
    }
  }
}
function renderProjects() {
  const cards = state.projects.map(project => el("article", { class: "project-card" },
    el("div", { class: "type-icon assembly" }, icon("assembly")),
    el("h2", {}, project.project_number), el("p", {}, project.name),
    button("Browse project items →", () => chooseProject(project.id), { class: "text-button" })));
  $("#project-cards").replaceChildren(...(cards.length ? cards : [empty("No projects available", "Your assigned projects will appear here. Contact your administrator if you need access.")]));
}
function setPage(page) {
  drawingUI.reset();
  if (state.user?.must_change_password) page = "account";
  state.page = page;
  $("#changes-panel").hidden = page !== "changes";
  if(page !== "changes" && location.hash.startsWith("#changes=") && state.user && !state.user.must_change_password) history.replaceState(null, "", location.pathname);
  const managed = !["projects", "catalog","changes"].includes(page);
  const titles = {changes:"Engineering changes",catalog:"Item catalog", projects:"Projects", users:"Users", "project-settings":"Project management", checkouts:"My checkouts", activity:"Activity history", account:"My account"};
  $("#projects-panel").hidden = page !== "projects";
  $("#catalog-panel").hidden = page !== "catalog";
  $("#management-panel").hidden = !managed;
  for (const nav of document.querySelectorAll(".nav-button")) nav.classList.toggle("active", nav.id === `nav-${page}`);
  $("#page-crumb").textContent = $("#page-title").textContent = titles[page] || page;
  $("#page-subtitle").textContent = page === "changes" ? "Track requests, review affected revisions and release approved orders." : page === "projects" ? "Explore the projects you have access to." : page === "catalog" ? "Find a component. Follow its history. Understand its place." : "Manage your workspace through controlled, authorized actions.";
  if (managed) management.open(page);
  else management.reset();
}
$("#nav-catalog").addEventListener("click", () => setPage("catalog"));
$("#nav-projects").addEventListener("click", () => setPage("projects"));
function chooseProject(id) {
  filters.clearSuggestions();
  state.project = id; state.offset = 0; $("#project-filter").value = id;
  setPage("catalog"); location.hash = ""; loadItems();
}
$("#project-filter").addEventListener("change", () => chooseProject($("#project-filter").value));
$("#series-filter").addEventListener("change", () => { state.offset = 0; loadItems(); });
$("#search-form").addEventListener("submit", event => {
  event.preventDefault(); filters.apply(); state.query = $("#search").value.trim(); state.offset = 0; loadItems();
});
$("#refresh-items").addEventListener("click", loadItems);
$("#previous").addEventListener("click", () => { state.offset = Math.max(0, state.offset - 20); loadItems(); });
$("#next").addEventListener("click", () => { if (state.hasMore) { state.offset += 20; loadItems(); } });
document.addEventListener("keydown", event => {
  if (event.key === "/" && state.user && !["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName)) {
    event.preventDefault(); setPage("catalog"); $("#search").focus();
  }
});
async function loadItems() {
  const version = ++listVersion;
  const refresh = $("#refresh-items");
  refresh.disabled = true; refresh.textContent = "Refreshing…"; refresh.setAttribute("aria-busy", "true");
  $("#items-list").replaceChildren(loading("Loading items…"));
  $("#previous").disabled = $("#next").disabled = true;
  const params = new URLSearchParams({ q: state.query, limit: "20", offset: String(state.offset) });
  filters.appendTo(params);
  if (state.project) params.set("project_id", state.project);
  if ($("#series-filter").value) params.set("number_series", $("#series-filter").value);
  try {
    const page = await request(`/items?${params}`);
    if (version !== listVersion || !state.user) return;
    state.items = page.items; state.hasMore = page.has_more;
    renderItems();
    $("#previous").disabled = state.offset === 0; $("#next").disabled = !page.has_more;
    $("#page-number").textContent = `Page ${Math.floor(state.offset / 20) + 1}`;
    $("#list-count").textContent = `${page.items.length} on this page`;
  } catch (error) { if (version === listVersion) showError($("#items-list"), error, loadItems); }
  finally {
    if (version === listVersion) {
      refresh.disabled = false; refresh.textContent = "Refresh"; refresh.removeAttribute("aria-busy");
    }
  }
}
function renderItems() {
  const active = readRoute(location.hash).itemId;
  $("#items-list").replaceChildren(...state.items.map(item => {
    const description = item.localized_description
      ? item.localized_description.text || "No description assigned."
      : item.revision_description || item.name;
    const stock = item.material_number !== item.number && item.material_number;
    const material = [stock, item.physical_material_name].filter(Boolean).join(" · ");
    const label = [item.number, item.localized_description?.text || item.localized_name?.text
      || item.revision_description || item.name, `revision ${item.revision_label}`, item.classification, material];
    return button([
      el("span", { class: `type-icon ${item.kind}` }, icon(item.kind)),
      el("span", { class: "item-row-copy" },
        el("span", { class: "item-number" }, item.number),
        el("span", { class: "item-row-title" }, description),
        item.classification && el("span", { class: "item-row-class", title: item.classification }, item.classification),
        material && el("span", { class: "item-row-title", title: item.material_description }, material),
        el("span", { class: "item-row-bottom" }, `Revision ${item.revision_label}`, badge(item.lifecycle_state)))
    ], () => navigate(item.id), {
      class: `item-row${active === item.id ? " selected" : ""}`,
      "aria-current": active === item.id ? "true" : null,
      "aria-label": label.filter(Boolean).join(", ")
    });
  }));
  if (!state.items.length) $("#items-list").append(el("div", { class: "list-empty" }, "No items found. Try another search or project."));
}
function navigate(itemId, revisionId) {
  if (!location.hash.startsWith("#changes=")) setPage("catalog");
  const hash = routeFor(itemId, revisionId);
  if (location.hash === hash) loadDetail(); else location.hash = hash;
  if (matchMedia("(max-width:600px)").matches) $("#detail").scrollIntoView({ behavior: "smooth", block: "start" });
}
window.addEventListener("hashchange", () => { if (state.user) {if(location.hash.startsWith("#changes=")) changes.open(); else {setPage("catalog"); loadDetail();}} });
function renderEmptyDetail() {
  previewUI.reset();
  $("#detail").classList.add("detail-placeholder");
  $("#detail").replaceChildren(empty("Your product data, in context", "Select an item to explore its revisions, product structure and associated files.", "assembly"));
}
async function loadDetail({tab="overview"}={}) {
  previewUI.reset();
  drawingUI.reset();
  const version = ++detailVersion; tabVersion++;
  const { itemId, revisionId } = readRoute(location.hash);
  state.item = null; state.revision = null; state.cache = {}; state.expanded = new Set(); state.historyAll = false;
  renderItems();
  if (!itemId) { renderEmptyDetail(); return; }
  $("#detail").classList.remove("detail-placeholder");
  $("#detail").replaceChildren(loading("Loading item and revision…"));
  try {
    const [item, revisions] = await Promise.all([
      request(`/items/${encodeURIComponent(itemId)}`),
      api.allPages(`/items/${encodeURIComponent(itemId)}/revisions`, session.signal)
    ]);
    if (version !== detailVersion || !state.user) return;
    const chosen = revisionId || item.current_revision_id;
    const revision = await request(`/revisions/${encodeURIComponent(chosen)}`);
    if (version !== detailVersion || !state.user) return;
    if (revision.item_id !== item.id) throw new Error("The requested revision does not belong to this item.");
    if (!revisions.some(r => r.id === revision.id)) throw new Error("The selected revision is unavailable.");
    const localized = await request(`/items/${item.id}/localized-texts?revision_id=${revision.id}&language=${encodeURIComponent(api.language)}`);
    if (version !== detailVersion || !state.user) return;
    item.localized_name = localized.find(s=>s.field==='designation')?.resolved;
    const revisionText = localized.find(s=>s.field==='description')?.resolved;
    revision.localized_description = revisionText || null;
    state.item = item; state.revision = revision; state.revisions = revisions;
    state.tab = tab;
    document.title = `${item.number} · Revision ${revision.label} · ForgePDM`;
    renderDetail();
  } catch (error) { if (version === detailVersion) showError($("#detail"), error, loadDetail); }
}
function renderDetail() {
  previewUI.reset();
  drawingUI.reset();
  const { item, revision } = state;
  if (!item || !revision) return;
  const picker = el("select", { id: "revision-picker", "aria-label": "Selected revision", onChange: event => navigate(item.id, event.target.value) },
    ...state.revisions.map(r => el("option", { value: r.id }, `Rev ${r.label}${r.id === item.current_revision_id ? " · current" : ""}`)));
  picker.value = revision.id;
  const header = el("div", { class: "detail-header" },
    el("div", { class: "item-kicker" }, `${item.kind} / Item details`),
    el("div", { class: "detail-title-line" }, el("h2", {}, item.number),
      el("div", { class: "revision-picker" }, el("label", { for: "revision-picker" }, "Viewing"), picker)),
    el("p", { class: "detail-name" }, revision.localized_description ? (revision.localized_description.text || "No description assigned.") : revision.description_record?.description || item.name));
  const ui = { el, button, dataTable, dateLabel, request, loading, showError };
  const actions = reviewActions(state, ui);
  if (item.kind === "assembly") {
    actions.append(saveAsAction(state, { ...ui, onCreated(copy) {
      toast(`Created ${copy.number} · ${copy.name}`);
      navigate(copy.item_id, copy.revision_id);
      loadItems();
    }}));
  }
  header.append(actions);
  const notice = revision.id !== item.current_revision_id ? el("div", { class: "revision-note" },
    `Viewing recorded revision ${revision.label}. Current revision ${item.current_revision.label} is available. `,
    button(`View ${item.current_revision.label} →`, () => navigate(item.id, item.current_revision_id), { class: "text-button" })) : null;
  const tabs = el("div", { class: "tabs", role: "tablist", "aria-label": "Item information" });
  for (const [key, label] of [["overview", "Overview"], ["materials", "Description"], ["translations", "Translations"], ["bom", "Bill of materials"], ["drawings", "Drawings"], ["datasets", "Files & datasets"], ["where-used", "Where used"], ["changes","Changes"]]) {
    tabs.append(button(label, () => { state.tab = key; renderDetail(); }, {
      class: `tab${state.tab === key ? " active" : ""}`, role: "tab", id: `tab-${key}`,
      "aria-selected": String(state.tab === key), "aria-controls": "tab-content", tabindex: state.tab === key ? "0" : "-1",
      onKeydown: event => {
        if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
        event.preventDefault();
        const siblings = [...event.target.parentElement.children];
        const next = siblings[(siblings.indexOf(event.target) + (event.key === "ArrowRight" ? 1 : -1) + siblings.length) % siblings.length];
        next.click(); document.getElementById(next.id)?.focus();
      }
    }));
  }
  const content = el("div", { class: "tab-content", id: "tab-content", role: "tabpanel", "aria-labelledby": `tab-${state.tab}` });
  $("#detail").replaceChildren(header, ...(notice ? [notice] : []), tabs, content);
  loadTab(content);
}
async function loadTab(content) {
  const version = ++tabVersion;
  const revision = state.revision;
  const tab = state.tab;
  if(tab==="changes") return changes.forRevision(content,revision);
  if (tab === "translations") return localeUI.render(content, state.item, revision);
  if (tab === "materials") return materialUI.render(content, state.item, revision);
  if (tab === "overview") { renderOverview(content); return; }
  if (tab === "bom" && state.item.kind !== "assembly") {
    content.replaceChildren(empty("No assembly BOM", "Engineering BOM reports apply to assembly revisions."));
    return;
  }
  if (Object.hasOwn(state.cache, tab)) { renderTabData(content, tab, state.cache[tab]); return; }
  content.replaceChildren(loading("Loading revision data…"));
  const path = tab === "bom" ? `/revisions/${revision.id}/bom-report` :
    tab === "drawings" ? `/revisions/${revision.id}/drawings` :
    tab === "datasets" ? `/revisions/${revision.id}/datasets` : `/items/${state.item.id}/where-used`;
  try {
    const data = await request(path);
    if (version !== tabVersion || state.revision?.id !== revision.id || !state.user) return;
    state.cache[tab] = data;
    if (tab === "bom") state.expanded = new Set(data.views.indented.filter(line => line.level === 1).map(line => line.row_key));
    renderTabData(content, tab, data);
  } catch (error) { if (version === tabVersion) showError(content, error, () => loadTab(content)); }
}
function renderOverview(content) {
  const { item, revision } = state;
  const properties = [["Number series", item.number_series || item.number[0]], ["Item type", item.kind === "assembly" ? "Assembly" : "Part"],
    ["Lifecycle state", badge(revision.lifecycle_state)], ["Selected revision", `Revision ${revision.label}`],
    ["Revision created", dateLabel(revision.created_at)]];
  const info = el("dl", { class: "info-grid" }, ...properties.map(([label, value]) => el("div", {}, el("dt", {}, label), el("dd", {}, value))));
  const rows = state.historyAll ? state.revisions : state.revisions.slice(0, 8);
  const table = dataTable(["Revision", "State", "Created", ""], rows.map(r => [
    `Rev ${r.label}`, badge(r.lifecycle_state), dateLabel(r.created_at),
    r.id === revision.id ? el("span", { class: "small-muted" }, "Viewing") : button("Open →", () => navigate(item.id, r.id), { class: "text-button", "aria-label": `Open revision ${r.label}` })
  ]), "revision-table", "Revision history");
  content.replaceChildren(...[el("h3", { class: "section-caption" }, "Revision information"), el("div", { class: "info-card" }, info),
    el("div", { class: "section-header" }, el("h3", {}, "Change note")),
    el("p", { class: "description" }, revision.change_note || "No change note recorded."), el("br"),
    item.standard_specification && el("div", { class: "info-card" }, el("h3", { class: "section-caption" }, "Standard specification"), el("dl", { class: "info-grid" }, ...[...Object.entries(item.standard_specification.geometry), ...["material", "grade", "finish"].map(key => [key, item.standard_specification[key] || "Unknown"])].map(([key, value]) => el("div", {}, el("dt", {}, key.replace(/([a-z])([A-Z])/g, "$1 $2")), el("dd", {}, String(value)))))),

    el("div", { class: "section-header" }, el("h3", {}, "Revision history"), el("span", { class: "small-muted" }, `${state.revisions.length} revision${state.revisions.length === 1 ? "" : "s"}`)), table].filter(value => value != null && value !== false));
  if (state.revisions.length > 8) content.append(button(state.historyAll ? "Show recent revisions" : "Show all revisions", () => { state.historyAll = !state.historyAll; renderOverview(content); }, { class: "quiet" }));
  const preview = el("section", {class:"thumbnail-preview", "aria-label":"CAD snapshot preview"});
  content.prepend(preview);
  loadPreview(preview, revision, item.number);
}

async function loadPreview(host, revision, label, datasets) {
  host.textContent = "Loading preview…";
  try {
    const data = datasets || state.cache.datasets || await request(`/revisions/${revision.id}/datasets`);
    if (!host.isConnected || state.revision?.id !== revision.id || !state.user) return;
    state.cache.datasets = data;
    previewUI.render(host, data, `${label}, revision ${revision.label}`);
  } catch { if (host.isConnected) host.textContent = "Preview unavailable"; }
}
function dataTable(headers, rows, className = "", label = "") {
  return el("div", { class: "table-scroll", tabindex:"0", "aria-label":`${label || "Data table"} · scroll for more columns` }, el("table", { class: `data-table ${className}`, "aria-label": label },
    el("thead", {}, el("tr", {}, ...headers.map(header => el("th", { scope: "col" }, header)))),
    el("tbody", {}, ...rows.map(row => el("tr", {}, ...row.map(cell => el("td", {}, cell)))))));
}
function renderTabData(content, tab, data) {
  if (tab === "bom") renderBOM(content, data);
  else if (tab === "datasets") renderDatasets(content, data);
  else if (tab === "drawings") drawingUI.render(content, data, () => { delete state.cache.drawings; loadTab(content); });
  else renderWhereUsed(content, data);
}
function renderBOM(content, report) {
  const view = state.bomView;
  const controls = el("div", { class: "bom-controls" },
    el("div", { class: "segmented", "aria-label": "BOM view" },
      ...bomViews.map(([key, label]) => button(label, () => { state.bomView = key; renderBOM(content, report); }, {
        class: view === key ? "active" : "", "aria-pressed": String(view === key)
      }))),
    view === "indented" && el("div", { class: "compact-actions" },
      button("Expand all", () => { state.expanded = new Set(report.views.indented.map(line => line.row_key)); renderBOM(content, report); }, { class: "quiet" }),
      button("Collapse all", () => { state.expanded.clear(); renderBOM(content, report); }, { class: "quiet" })),
    button("Refresh BOM", () => { delete state.cache.bom; loadTab(content); }, { class: "quiet" }));
  const rows = reportRows(report, view, state.expanded).map(({ line, key, depth, hasChildren, expanded }) => [
    String(line.position),
    el("div", { class: `bom-cell depth-${Math.min(depth, 12)}` }, hasChildren ? button(expanded ? "▾" : "▸", () => {
      if (expanded) state.expanded.delete(key); else state.expanded.add(key); renderBOM(content, report);
    }, { class: "tree-toggle", "aria-expanded": String(expanded), "aria-label": `${expanded ? "Collapse" : "Expand"} ${line.item_number} revision ${line.revision_label}` }) : el("span", { class: "tree-spacer" }),
    el("div", {}, button(line.item_number, () => navigate(line.item_id, line.component_revision_id), { class: "text-button number" }), el("span", { class: "row-description", title: line.description || line.item_name }, line.description || line.item_name))),
    `Rev ${line.revision_label}`, line.quantity_per_parent ?? "—", line.total_quantity,
    reportMass(line, "unit_mass"), el("span", { title: line.mass_source?.reason || "" }, reportMass(line, "total_mass")), badge(line.lifecycle_state)
  ]);
  content.replaceChildren(controls,
    el("p", { class: "bom-mass" }, reportSummary(report.mass)),
    el("p", { class: "small-muted" }, "Quantities and extended masses refer to one root assembly. Qty / parent is the immediate-parent quantity. Indented parent and child masses must not be added together. Exact recorded revisions are preserved."),
    view === "flattened" && el("p", { class: "small-muted" }, "Parts only, combined by exact revision. Positions are report row numbers."),
    !report.structure_complete && el("p", { class: "inline-error", role: "status" }, "Structure incomplete: some assemblies have no stored BOM lines. Flattened results omit those unresolved assemblies."),
    ...(rows.length ? [dataTable(["Position", "Component", "Revision", "Qty / parent", "Qty / root", "Unit mass (kg)", "Mass / root (kg)", "State"], rows, "bom-table", "Revision-pinned bill of materials")]
      : [empty("No BOM lines in this view", "Review the stored assembly structure in FreeCAD.", "assembly")]),
    report.mass.issues.length > 0 && el("details", {}, el("summary", {}, `Mass unavailable for ${report.mass.issues.length} occurrence(s)`),
      ...report.mass.issues.slice(0, 30).map(issue => el("p", {}, `${issue.item_number}-${issue.revision_label} × ${issue.quantity}: ${issue.reason}`)),
      report.mass.issues.length > 30 && el("p", {}, "Showing the first 30 occurrences.")));
}
function renderDatasets(content, datasets) {
  if (!datasets.length) { content.replaceChildren(empty("No files attached", "Uploaded CAD snapshots and supporting files for this revision will appear here.")); return; }
  const cards = datasets.flatMap(dataset => dataset.files.map(file => {
    const download = button("Download ↓", event => downloadFile(file, event.currentTarget), { class: "secondary", "aria-label": `Download ${file.original_filename}` });
    return el("article", { class: "file-card" },
      el("div", { class: "file-topline" }, el("div", {}, el("p", { class: "file-name" }, file.original_filename), el("span", { class: "file-kind" }, dataset.dataset_type.replaceAll("_", " "))), download),
      el("div", { class: "file-details" }, el("span", {}, fileSize(file.byte_size)), el("span", {}, dataset.name), el("span", {}, dateLabel(dataset.created_at))),
      el("details", {}, el("summary", {}, "File integrity"), el("code", {}, `SHA-256 ${file.content_hash}`)));
  }));
  content.replaceChildren(el("div", { class: "section-header" }, el("h3", {}, `Files for revision ${state.revision.label}`), el("span", { class: "small-muted" }, `${cards.length} file${cards.length === 1 ? "" : "s"}`)), ...cards);
  const preview = el("section", {class:"thumbnail-preview", "aria-label":"CAD snapshot preview"});
  content.prepend(preview);
  loadPreview(preview, state.revision, state.item.number, datasets);
  if (state.item.kind === "assembly" || datasets.some(dataset => dataset.dataset_type === "native_cad")) {
    content.append(el("p", { class: "small-muted" }, "Downloads contain individual files. Use FreeCAD to retrieve a complete assembly with its linked components."));
  }
}
async function downloadFile(file, control) {
  control.disabled = true; control.textContent = "Downloading…";
  try {
    const blob = await request(`/files/${encodeURIComponent(file.id)}`, { binary: true });
    if (!state.user) return;
    const url = URL.createObjectURL(blob);
    const link = el("a", { href: url, download: file.original_filename.replace(/[\\/]/g, "_"), hidden: true });
    document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (error) { if (error.name !== "AbortError") toast(error.message || "Download failed."); }
  finally { control.disabled = false; control.textContent = "Download ↓"; }
}
function renderWhereUsed(content, lines) {
  if (!lines.length) { content.replaceChildren(empty("No parent assemblies found", "No accessible stored BOM currently references any revision of this item.", "assembly")); return; }
  const rows = lines.map(line => [button(line.parent_item_number, () => navigate(line.parent_item_id, line.parent_revision_id), { class: "text-button number" }),
    line.parent_item_name, `Rev ${line.parent_revision_label}`, line.quantity]);
  content.replaceChildren(el("div", { class: "section-header" }, el("h3", {}, "Parent assemblies")),
    el("p", { class: "small-muted" }, "Shows accessible parent BOMs referencing any revision of this item."),
    dataTable(["Assembly", "Name", "Parent revision", "Quantity"], rows, "", "Where this item is used"));
}

const changes=changeUI({state,request,el,button,dataTable,dateLabel,navigate,setPage,loading,showError});
$("#nav-changes").onclick=()=>changes.go("all");
management = managementUI({state, request, api, el, button, dataTable, dateLabel, toast, navigate, resetSession, loadProjects, signal:()=>session.signal});
for (const page of ["users", "project-settings", "checkouts", "activity", "account"]) document.querySelector(`#nav-${page}`).addEventListener("click",()=>setPage(page));
renderEmptyDetail();
fetch("/health", { cache: "no-store" }).then(response => {
  if (!response.ok) throw new Error();
  $("#server-status").replaceChildren(el("span", { class: "status-dot" }), "ForgePDM server online");
}).catch(() => { $("#server-status").textContent = "Server unavailable. Check your connection."; });
