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
page.setDefaultTimeout(6000);
const errors = [];
page.on("pageerror", e => errors.push(e.message));
const button = name => page.getByRole("button", { name, exact: true });
const field = name => page.getByLabel(name, { exact: true });
const text = name => page.getByText(name, { exact: true });
async function login(user) {
  await page.locator("#username").fill(user);
  await page.locator("#password").fill(c.password);
  const login = page.waitForResponse(r => r.url().endsWith("/auth/login") && r.ok());
  await page.locator("#login-button").click();
  await page.locator(".item-row").first().waitFor();
  return (await (await login).json()).access_token;
}
try {
  await page.goto(c.url + "/app/");
  const headers = { Authorization: "Bearer " + await login("web-admin") };
  const api = c.url + "/api/v1";
  const item = await (await page.request.post(api + "/items", { headers,
    data: { kind: "part", name: "QA plate", project_id: c.projects.design } })).json();
  const revision = api + "/revisions/" + item.current_revision_id;
  const lease = await (await page.request.get(revision + "/checkout", { headers })).json();
  async function upload(content) {
    const result = await page.request.post(revision + "/datasets", { headers, multipart: {
      expected_checkout_id: lease.id, expected_checkout_version: String(lease.version),
      dataset_type: "native_cad", file: { name: "part.FCStd", mimeType: "application/octet-stream", buffer: Buffer.from(content) }
    } });
    assert.ok(result.ok(), await result.text());
  }
  async function open() {
    await page.evaluate(id => { location.hash = new URLSearchParams({ item: id }).toString(); }, item.id);
    await text(item.number).first().waitFor();
    await button("Requirements").click();
  }
  await upload("first");
  await open();
  await button("Add requirement").click();
  await field("Requirement code").fill("BORE");
  await field("Minimum").fill("8.01");
  await field("Maximum").fill("8");
  await field("Requirement source").fill("D1");
  await field("Rationale").fill("Clearance <img src=x>");
  await button("Save requirement").click();
  await text("Minimum exceeds maximum").waitFor();
  await field("Maximum").fill("8.02");
  await button("Save requirement").click();
  await text("BORE · v1 · Unverified").waitFor();
  await text("Clearance <img src=x>").waitFor();
  await button("Verify BORE").click();
  await field("Observed value (mm)").fill("8.02");
  await field("Supporting evidence").fill("Record 01");
  await button("Record observation").click();
  await text("BORE · v1 · Pass").waitFor();
  await upload("second");
  await page.getByRole("dialog").getByRole("button", { name: "Refresh", exact: true }).click();
  await text("BORE · v1 · Stale").waitFor();
  await button("Revise BORE").click();
  await field("Maximum").fill("8.03");
  await button("Save requirement").click();
  await text("BORE · v2 · Unverified").waitFor();
  await text("Previous versions").click();
  await text("BORE · v1 · Stale").waitFor();
  await page.setViewportSize({width:390,height:844});
  await button("Verify BORE").click();
  assert.ok(await page.getByRole("dialog").evaluate(e => e.scrollWidth <= e.clientWidth));
  await field("Observed value (mm)").fill("8.1");
  await field("Supporting evidence").fill("Record 02");
  await button("Record observation").click();
  await text("BORE · v2 · Fail").waitFor();
  await button("Close").click();
  await page.setViewportSize({width:1440,height:1000});
  await button("Sign out").click();
  await login(c.username);
  await open();
  await text("BORE · v2 · Fail").waitFor();
  for (const name of ["Add requirement","Verify BORE","Revise BORE"]) assert.equal(await button(name).count(),0);
  assert.deepEqual(errors,[]);
  console.log("Requirements browser passed validation, exact pin staleness, history, mobile and viewer checks");
} catch (error) {
  console.error((await page.locator("body").innerText()).slice(-1000), errors);
  throw error;
} finally {
  await browser.close();
}
