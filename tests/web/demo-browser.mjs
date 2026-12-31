// Exercise a disposable local demo only. Pass the CLI password via the environment.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {pathToFileURL} from "node:url";

const [, , folder, port = "8765"] = process.argv;
assert.match(port, /^\d+$/);
const origin = "http://127.0.0.1:" + port;
const {chromium} = await import(pathToFileURL(process.env.FORGEPDM_PLAYWRIGHT));
const browser = await chromium.launch({
  executablePath: process.env.FORGEPDM_BROWSER || "/usr/bin/google-chrome",
  args: ["--enable-unsafe-swiftshader"],
});
try {
  const page = await browser.newPage({viewport: {width: 1500, height: 1000}});
  page.setDefaultTimeout(12000);
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  const button = name => page.getByRole("button", {name, exact: true});
  await page.goto(origin + "/app/");
  await page.locator("#username").fill("demo");
  await page.locator("#password").fill(process.env.FORGEPDM_DEMO_PASSWORD);
  await page.locator("#login-button").click();
  await button("My account").waitFor();
  for (const label of ["A", "B"]) {
    const {revision} = JSON.parse(await readFile(join(folder, label + "-evidence.json"), "utf8"));
    await page.goto(origin + "/app/#item=" + revision.item_id + "&revision=" + revision.revision_id);
    await button("Open 3D view").first().click();
    const tree = page.locator(".model-tree").first();
    await tree.waitFor();
    const rows = await tree.locator("button").allTextContents();
    assert.equal(rows.length, 12);
    for (const type of ["LongRail", "Post", "CrossRail"]) {
      const matches = rows.filter(row => row.includes(type));
      assert.equal(matches.length, 4);
      assert.ok(matches.every(row => row.includes("Rev " + (type === "LongRail" ? label : "A"))));
    }
    await tree.getByText(/LongRail/).first().click();
    await button("Isolate").click();
    assert.equal(await tree.locator("input:checked").count(), 1);
    await button("Show all").click();
    assert.equal(await tree.locator("input:checked").count(), 12);
    await button("Close 3D view").first().click();
    console.log(label, "12 occurrences with exact revisions, isolate and restore passed");
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
