import test from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { randomBytes } from "node:crypto";
import { once } from "node:events";

import { Printer, mappings } from "./printer.js";
import { Slicer, pancake, verifyArtifact } from "./slicer.js";
import { bridge } from "./server.js";

const pla = { slot: 1, material: "PLA", color: "#123456" };
const slots = [
  { id: 1, material: "PLA", color: "#987654" },
  { id: 2, material: "ABS", color: "#666666" },
];
const gcode = Buffer.from(
  "; filament_type = PLA\n; filament_colour = #123456\nG1 X20 E1\n",
);
const token = randomBytes(32).toString("hex");
const auth = { Authorization: "Bearer " + token };
const model = Buffer.from("solid fixture\nendsolid fixture\n");
async function start(t, s) {
  s.listen(0, "127.0.0.1");
  await once(s, "listening");
  t.after(() => {
    s.closeAllConnections();
    s.close();
  });
  return s.address().port;
}

test("material and tool validation fails closed", () => {
  assert.throws(() => mappings([], slots));
  assert.throws(() => mappings([pla, pla], slots));
  for (const slot of [0, 2, 3, 5])
    assert.throws(() => mappings([{ ...pla, slot }], slots));
  assert.throws(() => verifyArtifact(gcode, [{ ...pla, material: "PETG" }]));
  assert.throws(() =>
    verifyArtifact(Buffer.concat([gcode, Buffer.from("T3\n")]), [pla]),
  );
  const abs = { material: "ABS", slot: 2, color: "#666666" };
  assert.equal(mappings([abs, pla], slots)[1].toolId, 1);
  verifyArtifact(
    Buffer.from(
      "; filament_type = PLA;ABS\n; filament_colour = #123456;#666666\nT0\nG1 X3 E2\nT1\n",
    ),
    [pla, abs],
  );
});

test("authentication and default write lock", async (t) => {
  const port = await start(t, bridge({ token }));
  const url = "http://127.0.0.1:" + port;
  assert.equal((await fetch(url + "/status")).status, 401);
  for (const path of [
    "/send",
    "/control",
    "/stored",
    "/filament",
    "/clear",
    "/timelapses",
  ]) {
    const res = await fetch(url + path, {
      headers: auth,
      method: "POST",
      body: '{"confirm":true}',
    });
    assert.equal(res.status, 422);
    assert.match((await res.json()).message, /disabled/);
  }
});

test("stock HTTP and Pancake workflow use loopback fixtures exclusively", async (t) => {
  let file,
    upload,
    controls = [],
    polls = 0,
    state = "ready",
    artifact = gcode,
    sub;
  const port = await start(
    t,
    createServer(async (req, res) => {
      const chunks = [];
      for await (const chunk of req) chunks.push(chunk);
      const data = Buffer.concat(chunks);
      const json = (x) => {
        res.setHeader("Content-Type", "application/json");
        res.end(JSON.stringify(x));
      };
      if (req.url === "/detail")
        return json({
          code: 0,
          message: "Success",
          detail: {
            pid: "0026",
            status: state,
            printFileName: "test.gcode",
            printProgress: 0.37,
            estimatedTime: 600,
            printLayer: 37,
            targetPrintLayer: 100,
            rightTemp: 210,
            platTemp: 63,
            matlStationInfo: {
              slotCnt: 4,
              slotInfos: [
                {
                  slotId: 1,
                  hasFilament: 1,
                  materialName: "PLA",
                  materialColor: "#987654",
                },
              ],
            },
          },
        });
      if (req.url === "/control") {
        controls.push(JSON.parse(data).payload.args.action);
        return json({ code: 0, message: "Success" });
      }
      if (req.url === "/uploadGcode") {
        upload = req.headers;
        state = "printing";
        return json({ code: 0, message: "Success" });
      }
      if (req.url === "/api/library")
        return json({
          document: {
            revision: 12,
            printers: [
              {
                name: "Flashforge AD5X",
                id: "p",
                slots: [{ id: "a", filament: "f" }],
              },
            ],
            filaments: [{ id: "f", name: "Generic PLA" }],
            processes: [{ name: "Normal", id: "q" }],
          },
        });
      if (req.url === "/api/resolve") {
        const status = { ok: true };
        return json({
          printer: { status },
          print: { status },
          filaments: [
            {
              status,
              values: { filament_type: ["PLA"], filament_colour: ["#123456"] },
            },
          ],
        });
      }
      if (req.url.startsWith("/api/blobs/")) {
        file = data;
        return res.end();
      }
      if (req.url === "/api/jobs") {
        sub = JSON.parse(data);
        return json({ id: "j" });
      }
      if (req.url === "/api/jobs/j")
        return json({ state: polls++ ? "done" : "slicing" });
      if (req.url === "/api/jobs/j/download") return res.end(artifact);
      res.writeHead(404);
      res.end();
    }),
  );
  const printer = new Printer("mock", "mock", "127.0.0.1", port);
  const slicer = new Slicer(pancake("127.0.0.1", port));
  const api = await start(t, bridge({ token, printer, slicer, writes: true }));
  async function call(path, body, headers = {}, code = 200) {
    const res = await fetch("http://127.0.0.1:" + api + path, {
      headers: { ...auth, ...headers },
      method: body ? "POST" : "GET",
      body: Buffer.isBuffer(body) ? body : JSON.stringify(body),
    });
    const result = await res.json();
    assert.equal(res.status, code, JSON.stringify(result));
    return result;
  }
  const options = {
    "X-Forge-Options": Buffer.from(
      JSON.stringify({
        type: "stl",
        revision: 12,
        printerId: "p",
        processId: "q",
        tools: [{ profile: "a", slot: 1 }],
        height: 0.2,
        leveling: true,
      }),
    ).toString("base64"),
  };
  const { id } = await call("/slice", model, options);
  assert.deepEqual(file, model);
  assert.deepEqual(sub.library, {
    printer: "p",
    print: "q",
    filaments: ["f"],
    slots: ["a"],
    layerHeight: 0.2,
  });
  assert.equal((await call("/slice/" + id)).state, "slicing");
  const { digest } = await call("/slice/" + id);
  await call("/send", { id, digest }, {}, 422);
  assert.equal(upload, undefined);
  await call("/send", { id, digest, confirm: true });
  assert.equal(upload.printnow, "true");
  assert.equal(upload.timelapsevideo, "false");
  assert.equal(upload.levelingbeforeprint, "true");
  assert.deepEqual(
    JSON.parse(Buffer.from(upload.materialmappings, "base64")),
    mappings([pla], slots),
  );
  await call("/send", { id, digest, confirm: true }, {}, 422);
  const status = await call("/status");
  assert.equal(status.progress, 37);
  assert.equal(status.minutes, 10);
  assert.equal(status.nozzle, 210);
  assert.equal(status.layer, 37);
  const control = { name: "test.gcode", action: "pause", confirm: true };
  await call("/control", control);
  state = "pause";
  await call("/control", { ...control, action: "resume" });
  await call(
    "/control",
    { ...control, action: "cancel", name: "other.gcode" },
    {},
    422,
  );
  await call("/control", { ...control, action: "cancel" });
  assert.deepEqual(controls, ["pause", "continue", "cancel"]);
  await call(
    "/clear",
    { confirm: true, bedClear: true, ticket: "stale" },
    {},
    422,
  );
  state = "cancel";
  const cancelled = await call("/status");
  assert.equal(cancelled.state, "Cancelled");
  const clear = {
    confirm: true,
    bedClear: true,
    ticket: cancelled.clearTicket,
  };
  await call("/clear", { ...clear, bedClear: false }, {}, 422);
  await call("/clear", clear);
  assert.equal(controls.at(-1), "setClearPlatform");
  await call("/clear", clear, {}, 422);
  state = "completed";
  const finished = await call("/status");
  state = "printing";
  await call("/clear", { ...clear, ticket: finished.clearTicket }, {}, 422);
  state = "ready";
  const next = await call("/slice", model, options);
  await call("/slice/" + next.id);
  artifact = Buffer.from("changed");
  await call("/send", { id: next.id, digest, confirm: true }, {}, 422);
});

test("saved pairing selects only the configured LAN printer", async () => {
  const { savedConnection } = await import("./server.js");
  const connection = {
    host: "192.168.1.20",
    id: "0123456789abcdef",
    kind: "flashforge",
    serial: "mock",
  };
  const reader = (connections) => (name) =>
    name === "connections.json" ? JSON.stringify({ connections }) : "dummy";
  assert.throws(() => savedConnection(reader([])));
  assert.throws(() => savedConnection(reader([connection, connection])));
  assert.throws(() =>
    savedConnection(reader([{ ...connection, id: "../other" }])),
  );
  assert.equal(savedConnection(reader([connection])).http.serialNumber, "mock");
});

test("manual swap review never authorizes a physical print", async () => {
  const slot = { filament: "f", id: "s" };
  const ok = { status: { ok: true } };
  const api = async (path) => {
    if (path === "/library")
      return {
        document: {
          revision: 1,
          printers: [
            {
              name: "AD5X",
              id: "a",
              swap: "manual",
              slots: [slot, { ...slot, id: "t" }],
            },
          ],
          processes: [{ id: "q" }],
          filaments: [{ id: "f", name: "PLA" }],
        },
      };
    if (path === "/resolve")
      return {
        printer: {
          ...ok,
          values: { manual_filament_change: "1", change_filament_gcode: "M25" },
        },
        print: ok,
        filaments: [
          {
            ...ok,
            values: { filament_type: ["PLA"], filament_colour: ["#123456"] },
          },
          {
            ...ok,
            values: { filament_type: ["ABS"], filament_colour: ["#666666"] },
          },
        ],
      };
    if (path === "/jobs") return { id: "j" };
    if (path === "/jobs/j") return { state: "done" };
    if (path.endsWith("download"))
      return Buffer.from(
        "; filament_type = PLA;ABS\n; filament_colour = #123456;#666666\nT0\nG1 X3 E2\nT1\n",
      );
  };
  const s = new Slicer(api);
  const { id } = await s.submit(
    {
      type: "3mf",
      printerId: "a",
      processId: "q",
      height: 0.2,
      revision: 1,
      tools: [
        { profile: "s", slot: 1 },
        { profile: "t", slot: 2 },
      ],
    },
    Buffer.from("mock"),
    { read: () => ({ slots }) },
  );
  const review = await s.poll(id);
  assert.match(review.blocked, /manual filament/);
  await assert.rejects(s.send(id, review.digest, {}), /manual filament/);
  assert.throws(() =>
    verifyArtifact(Buffer.concat([gcode, Buffer.from("M25\n")]), [pla]),
  );
});

test("only private printer and phone networks are accepted", async () => {
  const { privateAddress } = await import("./server.js");
  for (const host of ["10.1.1.2", "172.31.255.255", "192.168.1.2"])
    assert.ok(privateAddress(host));
  for (const host of [
    "172.32.0.1",
    "127.0.0.1",
    "169.254.169.254",
    "example.org",
    "0.0.0.0",
    "100.128.0.1",
    "203.0.113.1",
  ])
    assert.ok(!privateAddress(host, true));
  assert.ok(!privateAddress("100.64.0.1"));
  assert.ok(privateAddress("100.64.0.1", true));
});

test("TLS certificates rotate without changing the independent client credential", async () => {
  const { identity } = await import("./identity.js");
  const { X509Certificate, createHmac } = await import("node:crypto");
  const password = randomBytes(32).toString("hex");
  const a = identity(password),
    b = identity(password);
  assert.notEqual(a.tls.key, b.tls.key);
  assert.equal(a.token, b.token);
  assert.notEqual(a.token, password);
  const cert = new X509Certificate(a.tls.cert);
  const proof = createHmac("sha256", password)
    .update("forge-server-v1:")
    .update(cert.publicKey.export({ format: "der", type: "spki" }))
    .digest("hex");
  assert.ok(
    cert.checkHost(
      proof.slice(0, 32) + "." + proof.slice(32) + ".forge.invalid",
    ),
  );
  assert.ok(cert.verify(cert.publicKey));
  assert.throws(() => identity(""));
});
