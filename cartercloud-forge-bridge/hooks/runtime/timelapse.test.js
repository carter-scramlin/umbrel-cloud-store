import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { randomBytes } from "node:crypto";
import { once } from "node:events";
import { Timelapses } from "./timelapse.js";
import { bridge } from "./server.js";

test("private timelapse lifecycle, pause, stop on job change and confirmed deletion", async (t) => {
  const root = mkdtempSync(tmpdir() + "/reel-");
  t.after(() => rmSync(root, { recursive: true, force: true }));
  let state = "Printing",
    name = "abc.gcode";
  const p = {
    read: async () => ({ state, name, camera: true }),
    camera: async () => Buffer.from([255, 216, 1, 2, 255, 217]),
  };
  const lapses = new Timelapses(root, () => p);
  const token = randomBytes(32).toString("hex");
  const api = bridge({ printer: p, lapses, token, writes: true });
  api.listen(0, "127.0.0.1");
  await once(api, "listening");
  t.after(() => {
    api.closeAllConnections();
    api.close();
  });
  const call = (path = "", body, authenticated = true) =>
    fetch("http://127.0.0.1:" + api.address().port + "/timelapses" + path, {
      headers: authenticated ? { Authorization: "Bearer " + token } : {},
      method: body ? "POST" : "GET",
      body: body ? JSON.stringify(body) : undefined,
    });
  assert.equal((await call("", { action: "start", name })).status, 422);
  assert.equal(
    (await call("", { action: "start", name, confirm: true })).status,
    200,
  );
  const run = lapses.current;
  for (let i = 0; !run.clip.frames && i < 30; i++)
    await new Promise((r) => setTimeout(r, 5));
  clearTimeout(run.timer);
  const { items } = await (await call()).json();
  assert.equal(items[0].frames, 1);
  const id = items[0].id;
  assert.equal((await call("/" + id + "/0", null, false)).status, 401);
  assert.equal((await call("/" + id + "/1")).status, 422);
  assert.deepEqual(
    Buffer.from(await (await call("/" + id + "/0")).arrayBuffer()),
    await p.camera(),
  );
  state = "Paused";
  await lapses.tick(run);
  clearTimeout(run.timer);
  assert.equal(run.clip.frames, 1);
  state = "Printing";
  name = "new.gcode";
  await lapses.tick(run);
  assert.equal(lapses.current, null);
  const restored = new Timelapses(root, () => p);
  assert.deepEqual(await restored.frame(id, 0), await p.camera());
  assert.equal(
    (await call("", { action: "delete", id, confirm: true })).status,
    200,
  );
  assert.deepEqual((await (await call()).json()).items, []);
});
