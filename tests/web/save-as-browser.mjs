// Run only against a disposable tests/web/serve.py directory. Uses synthetic native bytes.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const directory = process.argv[2];
const config = JSON.parse(await readFile(join(directory, "connection.json"), "utf8"));
const driver = process.env.FORGEPDM_PLAYWRIGHT || "/tmp/forgepdm-web-qa/node_modules/playwright-core/index.mjs";
const { chromium } = await import(pathToFileURL(driver));
const browser = await chromium.launch({ executablePath: process.env.FORGEPDM_BROWSER || "/usr/bin/google-chrome" });
const page = await browser.newPage();
page.setDefaultTimeout(6000);
const errors = [], attempts = [];
page.on("pageerror", error => errors.push(error.message));
const byName = name => page.getByRole("button", { name, exact: true });
const dialog = page.getByRole("dialog");
const input = page.getByLabel("New assembly name");
const checkbox = page.getByRole("checkbox", { name: /Copy P/ });
const create = byName("Create copy");

let token;
async function login() {
  await page.locator("#username").fill("web-admin");
  await page.locator("#password").fill(config.password);
  const auth = page.waitForResponse(r => r.url().endsWith("/auth/login") && r.ok());
  await page.locator("#login-button").click();
  token = (await (await auth).json()).access_token;
  await page.locator(".item-row").first().waitFor();
}
async function api(path, options = {}) {
  const response = await page.request.fetch(config.url + "/api/v1" + path, {
    headers: { Authorization: `Bearer ${token}` }, ...options
  });
  assert.ok(response.ok(), await response.text());
  return response.json();
}
async function seed(kind, name, references = []) {
  const item = await api("/items", { method: "POST", data: { kind, name, project_id: config.projects.design } });
  const revision = item.current_revision_id;
  const fence = { expected_checkout_id: item.current_checkout.id, expected_checkout_version: item.current_checkout.version };
  const dataset = await api(`/revisions/${revision}/datasets`, { method: "POST", multipart: {
    ...fence, dataset_type: "native_cad",
    file: { name: "test.FCStd", mimeType: "application/octet-stream", buffer: Buffer.from(name) }
  } });
  await api(`/datasets/${dataset.id}/manifest`, { method: "POST",
    data: { ...fence, references, source_file_id: dataset.files[0].id } });
  return { ...item, revision, dataset_id: dataset.id, file_id: dataset.files[0].id };
}
let previews = 0, copy;
page.on("request", r => { if (r.url().endsWith("/save-as/preview")) previews++; });
await page.route("**/api/v1/revisions/*/save-as", async route => {
  attempts.push(route.request().postDataJSON());
  if (attempts.length !== 2) return route.continue();
  const response = await route.fetch();
  if (!response.ok()) return route.fulfill({ response });
  copy = await response.json();
  return route.abort();
});

try {
  await page.goto(config.url + "/app/");
  await login();
  const part = await seed("part", "<svg onload=alert(1)>");
  const root = await seed("assembly", "Positioning assembly", [{
    object_name: "Link", target_revision_id: part.revision, target_object_name: "Box",
    target_dataset_id: part.dataset_id, target_file_id: part.file_id
  }]);
  const sourceBOM = `/revisions/${root.revision}/bom`;
  await api(sourceBOM, { method: "PUT", data: { lines: [
    { component_revision_id: part.revision, quantity: "2", position: 1 },
    { component_revision_id: config.sub.revision, quantity: "1", position: 2 }
  ] } });
  const original = await api(sourceBOM);
  await page.evaluate(id => { location.hash = "item=" + id; }, root.id);
  await byName("Save As…").click();
  await checkbox.waitFor();
  assert.equal(await dialog.locator("svg").count(), 0);
  await page.keyboard.press("Escape");
  assert.equal(attempts.length, 0);
  await byName("Save As…").click();
  await checkbox.waitFor();
  await input.fill("Copy from A");
  assert.ok(await create.isDisabled());
  await checkbox.check();
  await byName("Update preview").click();
  await dialog.getByText(/2 new/).waitFor();
  // A concurrent number allocation changes the meaning of the plan.
  await seed("part", "Concurrent part");
  await create.click();
  await dialog.getByRole("alert").waitFor();
  assert.ok(await create.isDisabled());
  await byName("Update preview").click();
  await checkbox.check();
  assert.ok(await create.isDisabled());
  await byName("Update preview").click();
  await dialog.getByText(/2 new/).waitFor();
  await dialog.locator("summary").first().click();
  await dialog.getByText("File " + root.file_id).waitFor();
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 844 });
    assert.ok(await dialog.evaluate(node => node.scrollWidth <= node.clientWidth));
    await page.screenshot({ path: join(directory, `save-as-${width}.png`) });
  }
  await create.click();
  await byName("Retry same copy").waitFor();
  const before = previews;
  await page.reload();
  await login();
  await byName("Save As…").click();
  await byName("Retry same copy").click();
  await page.locator(".detail-title-line h2").filter({ hasText: copy.number }).waitFor();
  assert.equal(previews, before);
  assert.equal(attempts.length, 3);
  assert.deepEqual(attempts[1], attempts[2]);
  assert.deepEqual(attempts[1].duplicate_revision_ids, [part.revision]);
  assert.equal(attempts[1].name, "Copy from A");
  assert.equal(await page.evaluate(() => localStorage.length), 0);
  const copied = await api(`/revisions/${copy.revision_id}/bom`);
  const manifest = await api(`/datasets/${copy.dataset_id}/manifest`);
  assert.notEqual(copied[0].component_revision_id, part.revision);
  assert.equal(copied[0].component_revision_id, manifest.references[0].target_revision_id);
  assert.equal(copied[1].component_revision_id, config.sub.revision);
  assert.deepEqual(await api(sourceBOM), original);
  assert.deepEqual(errors, []);
  console.log(`Save As UI passed in Chrome ${browser.version()} using disposable native bytes and one dropped response.`);
} finally {
  await browser.close();
}
