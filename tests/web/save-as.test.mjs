import assert from "node:assert/strict";
import test from "node:test";
import { saveAsJournal } from "../../src/forgepdm/web/save-as.mjs";

function fixture() {
  const records = new Map();
  const storage = {
    getItem: key => records.get(key) ?? null,
    setItem: (key, value) => records.set(key, value),
    removeItem: key => records.delete(key),
  };
  const plan = { name: "Fixture", duplicate_revision_ids: ["part"], plan_id: "plan-A" };
  return { records, storage, plan };
}

test("preview never commits or persists and a lost response retries the exact plan", async () => {
  const { records, storage, plan } = fixture();
  let attempts = 0;
  const journal = () => saveAsJournal("actor", "rev", async (path, options) => {
    assert.equal(options.method, "POST");
    if (path === "/revisions/rev/save-as/preview") return { plan_id: "plan-A" };
    assert.equal(path, "/revisions/rev/save-as");
    assert.deepEqual(options.body, plan);
    if (++attempts === 1) throw new TypeError("offline");
    return { number: "A000002" };
  }, storage);
  await journal().preview({ name: plan.name, duplicate_revision_ids: ["part"] });
  assert.equal(records.size, 0);
  assert.equal(attempts, 0);
  await assert.rejects(journal().submit(plan), /offline/);
  assert.deepEqual(journal().pending(), plan);
  assert.equal(saveAsJournal("other", "rev", null, storage).pending(), null);
  assert.equal(saveAsJournal("actor", "other", null, storage).pending(), null);
  await assert.rejects(journal().submit({ ...plan, plan_id: "plan-B" }), /pending/);
  assert.equal((await journal().submit(journal().pending())).number, "A000002");
  assert.equal(attempts, 2);
  assert.equal(records.size, 0);
});

test("only definitive plan rejection clears recovery data", async () => {
  const { storage, plan } = fixture();
  for (const status of [401, 403, 500, 409, 422]) {
    const journal = saveAsJournal("actor", "rev", async () => {
      throw Object.assign(new Error("rejected"), { status });
    }, storage);
    await assert.rejects(journal.submit(plan), /rejected/);
    assert.deepEqual(journal.pending(), [409, 422].includes(status) ? null : plan);
  }
});

test("unavailable recovery storage stops submission", async () => {
  const { storage, plan } = fixture();
  storage.setItem = () => { throw new Error("storage disabled"); };
  let calls = 0;
  const journal = saveAsJournal("actor", "rev", async () => { calls++; }, storage);
  await assert.rejects(journal.submit(plan), /storage disabled/);
  assert.equal(calls, 0);
});
