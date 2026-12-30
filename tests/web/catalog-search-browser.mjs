// Run only against a fresh tests/web/serve.py directory. Creates disposable records.
import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";

const dir = process.argv[2];
const c = JSON.parse(await readFile(`${dir}/connection.json`, "utf8"));
const { chromium } = await import(pathToFileURL(process.env.FORGEPDM_PLAYWRIGHT));
const browser = await chromium.launch({ executablePath: process.env.FORGEPDM_BROWSER || "/usr/bin/google-chrome",
  headless: true, args: ["--no-sandbox", "--disable-dev-shm-usage"] });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
const checks = [], errors = [];
page.on("pageerror", error => errors.push(error.message));
const button = name => page.getByRole("button", { name, exact: true });
const field = name => page.getByLabel(name, { exact: true });
const check = (label, condition) => { assert.ok(condition, label); checks.push(label); };
async function login(username) {
  await page.locator("#username").fill(username);
  await page.locator("#password").fill(c.password);
  const login = page.waitForResponse(r => r.url().endsWith("/auth/login") && r.ok());
  await page.locator("#login-button").click();
  await page.locator(".item-row").first().waitFor();
  return (await (await login).json()).access_token;
}
try {
  await page.goto(c.url + "/app/");
  const token = await login("web-admin");
  async function api(method, path, data) {
    const response = await page.request.fetch(c.url + "/api/v1" + path, {
      method, data, headers: { Authorization: `Bearer ${token}` }
    });
    assert.ok(response.ok(), await response.text());
    return response.json();
  }
  const part = await api("POST", "/items", { kind: "part", name: "QA hinge", project_id: c.projects.design });
  const material = await api("POST", "/items", { kind: "part", number_series: "M", name: "QA steel", description: "QA steel" });
  const rev = "/revisions/" + part.current_revision_id;
  const props = rev + "/engineering-properties";
  await api("PUT", props, { expected_token: (await api("GET", props)).token, specification: { attributes: { Finish: "Satin" } } });
  await api("PUT", rev + "/description", { expected_token: (await api("GET", rev + "/description")).token,
    description: "QA steel", material_revision_id: material.current_revision_id });
  const hidden = "/revisions/" + (await api("GET", "/items/" + c.private.id)).current_revision_id + "/classification";
  await api("PUT", hidden, { expected_token: (await api("GET", hidden)).token, classification: "Hidden hinge" });
  await page.evaluate(id => { location.hash = new URLSearchParams({ item: id }).toString(); }, part.id);
  await page.getByRole("tab", { name: "Description", exact: true }).click();
  await button("Edit classification").click();
  await field("Revision classification").fill("Dobradiça");
  await button("Save classification").click();
  await page.getByText("Classification: Dobradiça", { exact: true }).waitFor();
  check("Classification edit preserves engineering attributes",
    (await api("GET", props)).specification.attributes.Finish === "Satin");
  await page.locator("#advanced-search summary").click();
  await field("Classification").focus();
  await page.locator('#catalog-classes option[value="Dobradiça"]').waitFor({ state: "attached" });
  await field("Classification").fill("dobradica");
  await field("Material").fill(material.number);
  await field("Lifecycle").selectOption("working");
  await field("Revision label").fill("A");
  await field("Property name").fill("finish");
  await field("Property value").fill("sat");
  await button("Apply filters").click();
  await page.locator(".item-row-class").filter({ hasText: "Dobradiça" }).waitFor();
  check("All six filters combine on the current revision",
    await page.locator(".item-row").count() === 1 && (await page.locator(".item-row").innerText()).includes(part.number));
  await page.screenshot({ path: dir + "/search-desktop.png", fullPage: true });
  await field("Lifecycle").selectOption("released");
  await button("Apply filters").click();
  await page.locator(".list-empty").waitFor();
  check("Changing lifecycle excludes the working part", await page.locator(".item-row").count() === 0);
  await field("Lifecycle").selectOption("working");
  await button("Refresh item catalog").click();
  await page.locator(".list-empty").waitFor();
  check("Refresh retains the applied filters", (await page.locator("#filter-summary").innerText()).includes("Released"));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: dir + "/search-mobile.png", fullPage: true });
  check("Filters fit a mobile viewport", await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await button("Clear advanced filters").click();
  await page.locator(".item-row").first().waitFor();
  check("Clear restores the unfiltered first page", await page.locator(".item-row").count() === 20);
  await button("Edit classification").click();
  await field("Revision classification").fill("");
  await button("Save classification").click();
  await page.getByText("Unclassified", { exact: true }).waitFor();
  check("Blank class clears the assignment", (await api("GET", rev + "/classification")).classification === "");
  await field("Classification").fill("Hidden hinge");
  await page.locator('#catalog-classes option[value="Hidden hinge"]').waitFor({ state: "attached" });
  await button("Sign out").click();
  await page.locator("#login-screen").waitFor();
  check("Logout clears class suggestions and search fields",
    await page.locator("#catalog-classes option").count() === 0 && await field("Classification").inputValue() === "");
  await login(c.username);
  await page.locator("#advanced-search summary").click();
  const suggestions = page.waitForResponse(r => r.url().includes("/items/classifications?") && r.ok());
  await field("Classification").focus();
  check("Viewer suggestions omit restricted classes",
    !(await (await suggestions).json()).items.some(row => row.classification === "Hidden hinge"));
  await field("Classification").fill("Hidden hinge");
  await button("Apply filters").click();
  await page.locator(".list-empty").waitFor();
  check("Viewer results omit restricted classes", await page.locator("#list-count").innerText() === "0 on this page");
  assert.deepEqual(errors, []);
  await writeFile(dir + "/catalog-search-report.json", JSON.stringify({ browser: browser.version(), checks, errors }, null, 2));
  console.log("Catalog search browser checks passed", checks.length);
} catch (error) {
  console.error(errors);
  await page.screenshot({ path: dir + "/search-failure.png", fullPage: true });
  throw error;
} finally { await browser.close(); }
