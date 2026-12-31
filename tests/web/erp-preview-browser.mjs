// Run only on a fresh disposable tests/web/serve.py fixture.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";

const dir = process.argv[2];
const c = JSON.parse(await readFile(dir + "/connection.json", "utf8"));
const { chromium } = await import(pathToFileURL(process.env.FORGEPDM_PLAYWRIGHT));
const browser = await chromium.launch({ executablePath: process.env.FORGEPDM_BROWSER || "/usr/bin/google-chrome",
  headless: true, args: ["--no-sandbox", "--disable-dev-shm-usage"] });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
page.setDefaultTimeout(5500);
const errors = [];
page.on("pageerror", e => errors.push(e.message));
page.on("request", r => {
  if (/^https?:/.test(r.url()) && new URL(r.url()).origin !== c.url) errors.push("Nonlocal request");
});
const button = name => page.getByRole("button", { name, exact: true });
const field = name => page.getByLabel(name, { exact: true });
async function login(user) {
  await page.locator("#username").fill(user);
  await page.locator("#password").fill(c.password);
  const login = page.waitForResponse(r => r.url().endsWith("/auth/login") && r.ok());
  await page.locator("#login-button").click();
  await page.locator(".item-row").first().waitFor();
  return (await (await login).json()).access_token;
}
async function open() {
  await page.evaluate(id => { location.hash = new URLSearchParams({ item: id }).toString(); }, c.root.id);
  await page.locator(".detail-title-line h2").filter({hasText:c.root.number}).waitFor();
}
async function download() {
  const pending = page.waitForEvent("download");
  await button("Download JSON").click();
  const file = await pending;
  assert.equal(file.suggestedFilename(), "erp-preview-" + c.root.revision + ".json");
  return JSON.parse(await readFile(await file.path(), "utf8"));
}
try {
  await page.goto(c.url + "/app/");
  const headers = { Authorization: "Bearer " + await login("web-admin") };
  await open();
  assert.equal(await button("ERPNext preview").count(),0);
  for (const item of [c.sub, c.root]) {
    const base = c.url + "/api/v1/revisions/" + item.revision;
    const lease = await (await page.request.get(base + "/checkout", { headers })).json();
    const checked = await page.request.post(base + "/checkin/fenced", { headers,
      data: { expected_checkout_id: lease.id, expected_checkout_version: lease.version } });
    assert.ok(checked.ok(), await checked.text());
    const released = await page.request.post(base + "/lifecycle", { headers, data: { target: "released" } });
    assert.ok(released.ok(), await released.text());
  }
  await button("Sign out").click();
  await login(c.username);
  await open();
  await button("ERPNext preview").click();
  await button("Preview quantities").click();
  await page.getByRole("heading", {name:"Review findings (8)"}).waitFor();
  const missing = await download();
  assert.equal(missing.ready_for_review,false);
  assert.equal(missing.findings[0].code,"unmapped_item");
  assert.equal(await page.locator(".erp-editor fieldset").count(),3);
  for (const [item, code] of [[c.root,"PRODUCT"],[c.sub,"MODULE"],[c.part,"ROD"]]) {
    const suffix = " · " + item.number + " / A";
    await field("ERPNext Item" + suffix).fill(code);
    await field("Source unit" + suffix).fill(item===c.part?"mm":"Nos");
    await field("Target UoM" + suffix).fill(item===c.part?"Meter":"Nos");
    await field("Factor" + suffix).fill(item===c.part?"0.001":"1");
  }
  assert.ok(await button("Download JSON").isDisabled());
  await button("Preview quantities").click();
  await page.getByRole("heading", {name:"Ready for review"}).waitFor();
  const result = await download();
  assert.equal(result.ready_for_review,true);
  assert.equal(result.bom_token,missing.bom_token);
  assert.notEqual(result.mapping_token,missing.mapping_token);
  assert.deepEqual(result.rows.map(r=>r.mapped_quantity_per_root),["3","0.012","0.002"]);
  assert.equal(result.rows[1].revision_id,c.part.revision);
  assert.deepEqual(result.rows[1].path,[result.rows[0].line_id,result.rows[1].line_id]);
  await page.setViewportSize({width:390,height:844});
  assert.ok(await page.getByRole("dialog").evaluate(e => e.scrollWidth <= e.clientWidth));
  assert.deepEqual(errors,[]);
  console.log("ERPNext preview passed release visibility, viewer, findings, nested quantities, downloads and mobile checks");
} catch (error) {
  console.error((await page.locator("body").innerText()).slice(-1100), errors);
  throw error;
} finally {
  await browser.close();
}
