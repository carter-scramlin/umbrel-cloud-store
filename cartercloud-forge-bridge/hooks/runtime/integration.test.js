import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { randomBytes } from "node:crypto";
import { tmpdir } from "node:os";
import { identity } from "./identity.js";
import { devices, addresses, storage } from "./state.js";
import { copies, sample } from "./geometry.js";
import { inspect, overrides } from "./tuning.js";
test("Invitation is single-use, credentials survive restart, revocation and expiry work", (t) => {
  const root = mkdtempSync(tmpdir() + "/forge-test-");
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const pass = randomBytes(32).toString("hex");
  const a = storage(root, pass),
    pin = identity(pass, root).pin,
    d = devices(a, pin, "bridge.local");
  const q = d.invite();
  assert.throws(() => d.redeem("wrong"));
  const r = d.redeem(q.ticket);
  assert.throws(() => d.redeem(q.ticket));
  assert.equal(identity(pass, root).pin, pin);
  const b = storage(root, pass),
    again = devices(b, pin, "bridge.local");
  assert(again.valid("Bearer " + r.token));
  assert(!readFileSync(root + "/configuration.v1").includes(r.token));
  const other = again.redeem(again.invite().ticket);
  again.remove("Bearer " + r.token);
  assert(again.valid("Bearer " + other.token));
  assert(!again.valid("Bearer " + r.token));
  const exp = again.invite();
  t.mock.method(Date, "now", () => exp.time || Number.MAX_SAFE_INTEGER);
  assert.throws(() => again.redeem(exp.ticket));
  assert.throws(() => addresses("example.org"));
  assert.throws(() => addresses("bridge.local", "100.128.1.2"));
});
test("Only supported process choices reach Pancake; output must confirm exact values", () => {
  const options = overrides({
    walls: 3,
    infill: 20,
    texture: "fine",
    brim: true,
    support: "tree",
  });
  assert.equal(options.support_type, "tree(auto)");
  assert.equal(options.sparse_infill_density, "20%");
  const text = Buffer.from(
    Object.entries(options)
      .map(([k, v]) => "; " + k + " = " + v)
      .join("\n"),
  );
  assert.deepEqual(inspect(text, options).actual, options);
  assert(inspect(text, { wall_loops: "4" }).problem);
  assert.throws(() => overrides({ texture: "bad" }));
  assert.throws(() => overrides({ walls: -1 }));
  assert.equal(copies(sample(), 3).readUInt32LE(80), 36);
  assert.throws(() => copies(sample(), 20));
});
