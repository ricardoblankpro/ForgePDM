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
  const auth = page.waitForResponse(
    (r) => r.url().endsWith("/auth/login") && r.ok(),
  );
  await page.locator("#login-button").click();
  const headers = {
    Authorization: "Bearer " + (await (await auth).json()).access_token,
  };
  const item = await (
    await page.request.post(config.url + "/api/v1/items", {
      headers,
      data: {
        kind: "part",
        name: "Fixture test",
        project_id: config.projects.tools,
      },
    })
  ).json();
  assert.ok(
    (
      await page.request.post(
        config.url +
          "/api/v1/revisions/" +
          item.current_revision_id +
          "/checkout/release",
        { headers },
      )
    ).ok(),
  );
  const click = (label) => byName(label).click();
  await click("Engineering changes");
  assert.equal(
    await page.getByLabel("Responsible engineer", { exact: true }).inputValue(),
    "",
  );
  await click("New request");
  await page
    .getByRole("heading", { name: "New engineering change request" })
    .waitFor();
  const fill = (label, value) =>
    page.getByLabel(label, { exact: true }).fill(value);
  const choose = (label, value) =>
    page.getByLabel(label, { exact: true }).selectOption(value);
  await choose("Project", config.projects.tools);
  await fill("Title", "Fixture update");
  await fill("Reason for change", "New fixture needed");
  await click("Create draft");
  await click("Submit request");
  await click("Start review");
  await byName("Accept").waitFor();
  await fill("Decision reason", "Confirmed");
  await click("Accept");
  await click("Create order from request");
  await choose("Production cut-in", "immediate");
  await click("Create draft");
  await click("Add revision");
  await choose("Action", "introduce");
  await choose("Stock disposition", "not_applicable");
  await fill("Find affected revision", item.number);
  await click("Find revisions");
  await click(item.number);
  await page.getByRole("button", { name: /\/ A · working/ }).click();
  await click("Save disposition");
  await click("Authorize");
  await click("Start work");
  await byName("Start work").waitFor({ state: "detached" });
  await click("Submit for review");
  await click("Approve");
  page.once("dialog", (d) => d.accept());
  await click("Release ECO");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: /Download ECN-/ }).click();
  assert.match((await download).suggestedFilename(), /ECN-.*pdf/);
  await click(item.number + " / A");
  await page.getByRole("tab", { name: "Changes", exact: true }).click();
  await page
    .locator("#tab-content")
    .getByRole("button", { name: /ECO-/ })
    .first()
    .waitFor();
  await click("New order");
  await page
    .getByText("Includes " + item.number + " / A", { exact: false })
    .waitFor();
  assert.equal(
    await page.getByLabel("Project", { exact: true }).inputValue(),
    config.projects.tools,
  );
  assert.deepEqual(errors, []);
  console.log("Request, order, scope, review, release and notice passed");
} catch (e) {
  console.log(errors, await page.locator("#changes-panel").innerText());
  throw e;
} finally {
  await browser.close();
}
