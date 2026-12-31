// Run only against a disposable tests/web/serve.py directory. Uses synthetic native bytes.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const directory = process.argv[2];
const config = JSON.parse(
  await readFile(join(directory, "connection.json"), "utf8"),
);
const driver =
  process.env.FORGEPDM_PLAYWRIGHT ||
  "/tmp/forgepdm-web-qa/node_modules/playwright-core/index.mjs";
const { chromium } = await import(pathToFileURL(driver));
const browser = await chromium.launch({
  executablePath: process.env.FORGEPDM_BROWSER || "/usr/bin/google-chrome",
});
const page = await browser.newPage();
page.setDefaultTimeout(6000);
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));
const byName = (name) => page.getByRole("button", { name, exact: true });
try {
  await page.goto(config.url + "/app/");
  await page.locator("#username").fill("web-admin");
  await page.locator("#password").fill(config.password);
  await page.locator("#login-button").click();
  await byName("My account").click();
  await page.getByLabel("Agent name").fill("Fixture analyst");
  await byName("Issue credential").click();
  const field = page.getByLabel("One-time credential");
  const token = await field.inputValue();
  const headers = {Authorization:"Bearer "+token};
  const path = config.url + "/api/v1/items";
  assert.equal((await page.request.get(path,{headers})).status(),200);
  assert.equal((await page.request.post(path,{headers,data:{}})).status(),403);
  await page.locator("#nav-catalog").click();
  await field.waitFor({state:"detached"});
  await byName("My account").click();
  assert.equal(await field.count(),0);
  await byName("Revoke").click();
  await page.getByText("No active agent credentials.",{exact:true}).waitFor();
  await field.waitFor({state:"detached"});
  assert.equal((await page.request.get(path,{headers})).status(),401);
  assert.deepEqual(errors,[]);
  console.log("Browser issue, scoped read, denied write and revoke passed");
} finally {
  await browser.close();
}
