import { Timelapses } from "./timelapse.js";
import { station } from "./station.js";
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { setTimeout as wait } from "node:timers/promises";
import QRCode from "qrcode";
import { bridge, privateAddress, savedConnection } from "./server.js";
import { identity } from "./identity.js";
import { Slicer, pancake } from "./slicer.js";
import { sample } from "./geometry.js";
import { Printer, check } from "./printer.js";
import { addresses, storage, devices, discover } from "./state.js";

const root = "/data",
  writes = process.env.ENABLE_PRINTER_ACTIONS === "yes";
const domain = /^[a-z0-9-]+\.local$/i.test(process.env.FORGE_DOMAIN)
  ? process.env.FORGE_DOMAIN
  : "umbrel.local";
const keys = identity(process.env.FORGE_PASSWORD, root);
const store = storage(root, process.env.FORGE_PASSWORD);
delete process.env.FORGE_PASSWORD;
const phones = devices(store, keys.pin, domain);
const defaultHost = "cartercloud-pancakeslicer-mcp";
let slicer = new Slicer(pancake(store.get().slicer || defaultHost));
let cached;
function device() {
  const manual = store.get().printer;
  if (manual)
    return (cached ??= new Printer(manual.serial, manual.code, manual.host));
  let next;
  try {
    next = savedConnection((name) =>
      readFileSync("/run/pairing/" + name, "utf8"),
    );
  } catch {
    throw new RangeError("Enter your printer IP and LAN access code.");
  }
  if (
    !cached ||
    cached.serial !== next.serial ||
    cached.host !== next.host ||
    cached.http.checkCode !== next.http.checkCode
  )
    cached = next;
  return cached;
}
const printer = {
  station: station(device),
  acknowledge: (ticket) => device().acknowledge(ticket),
  read: () => device().read(),
  camera: () => device().camera(),
  control: (...args) => device().control(...args),
  send: (...args) => device().send(...args),
  key: () => device().serial,
};
function safe(e) {
  return e instanceof RangeError
    ? e.message
    : "No response. Check the LAN address, network and power.";
}
async function diagnostics() {
  const source = slicer;
  try {
    const [health, c, about] = await Promise.all([
      source.api("/healthz"),
      source.profiles(),
      source.api("/about").catch(() => ({})),
    ]);
    const ready = !!(
      c.printers.some((p) => p.slots.length) &&
      c.processes.length &&
      ["healthy", "qualified", "unqualified"].includes(health.engine_state)
    );
    if (Date.now() - (store.get().last || 0) > 60000)
      store.save({ last: Date.now() });
    return {
      connected: true,
      version:
        about.revision?.match(/^v?[0-9]+\.[0-9]+\.[0-9]+(?:[+.\w-]*)$/)?.[0] ||
        about.version ||
        health.server_revision?.slice(0, 12),
      queued: health.queued,
      running: health.running,
      engine: health.engine_state,
      profiles: c.printers.length,
      ready,
      last: store.get().last,
      host: store.get().slicer || "",
      error: ready ? "" : "Check the slicing engine and saved AD5X profiles.",
    };
  } catch (e) {
    return {
      connected: false,
      ready: false,
      last: store.get().last,
      host: store.get().slicer || "",
      error: safe(e),
    };
  }
}
async function testSlice() {
  const source = slicer,
    c = await source.profiles(),
    p = c.printers.find((x) => x.slots.length);
  check(
    p && c.processes.length,
    "Save an AD5X profile and a material in PancakeSlicer.",
  );
  const slots = (await device().read()).slots;
  const mat = p.slots.find((m) =>
    slots.some((s) => m.material === s.material && s.color),
  );
  check(mat, "Load a compatible IFS filament for the test.");
  const slot = slots.find((s) => s.material === mat.material && s.color);
  const { id } = await source.submit(
    {
      format: 21,
      printerId: p.id,
      processId: p.process || c.processes[0].id,
      revision: c.revision,
      height: 0.2,
      type: "stl",
      tools: [
        {
          profile: mat.id,
          slot: slot.id,
          color: slot.color,
          material: slot.material,
        },
      ],
    },
    sample(),
    printer,
  );
  try {
    for (let i = 0; i < 55; i++) {
      await wait(900);
      const job = await source.poll(id);
      if (job.state === "done") {
        check(!job.blocked, job.blocked);
        return {
          message:
            "Test passed • " +
            job.size +
            " bytes of verified G-code. Nothing sent to the printer.",
        };
      }
    }
    throw new RangeError("Still slicing. Check PancakeSlicer jobs.");
  } finally {
    source.jobs.delete(id);
  }
}
const api = bridge({
  ...keys,
  lapses: new Timelapses(root, device),
  printer,
  get slicer() {
    return slicer;
  },
  writes,
  devices: phones,
  diagnostics,
});
api.prependListener("connection", (s) => {
  if (!privateAddress(s.remoteAddress, true)) s.destroy();
});
api.listen(8396, "0.0.0.0");
const page = readFileSync(new URL("index.html", import.meta.url));
const script = readFileSync(new URL("dashboard.js", import.meta.url));
let testing = false;
createServer(async (req, res) => {
  res.setHeader("Cache-Control", "no-store");
  res.setHeader(
    "Content-Security-Policy",
    "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  );
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("Referrer-Policy", "no-referrer");
  const json = (v, status = 200) => {
    res.writeHead(status, { "Content-Type": "application/json" });
    res.end(JSON.stringify(v));
  };
  if (req.url === "/health") return res.end("Ready");
  if (req.method === "GET" && req.url.split("?")[0] === "/") {
    res.setHeader("Content-Type", "text/html; charset=utf-8");
    return res.end(page);
  }
  if (req.method === "GET" && req.url === "/dashboard.js") {
    res.setHeader("Content-Type", "text/javascript");
    return res.end(script);
  }
  // App Proxy provides the Umbrel login. Require a non-simple same-origin request too.
  if (
    req.headers["x-forge-dashboard"] !== "1" ||
    !["same-origin", undefined].includes(req.headers["sec-fetch-site"])
  )
    return json({}, 403);
  try {
    if (req.method === "GET" && req.url === "/dashboard") {
      let status,
        problem,
        host = store.get().printer?.host;
      try {
        host = device().host;
        status = await device().read();
      } catch (e) {
        problem = safe(e);
      }
      return json({
        host,
        status,
        problem,
        writes,
        hosts: phones.hosts(),
        paired: store.get().devices.length,
        slicer: await diagnostics(),
      });
    }
    check(req.method === "POST", "Unknown request.");
    let data = "";
    for await (const chunk of req) {
      data += chunk;
      check(data.length <= 2048, "Invalid form.");
    }
    const body = JSON.parse(data || "{}");
    switch (req.url) {
      case "/connect": {
        const { host, code } = body;
        check(
          privateAddress(host) &&
            typeof code === "string" &&
            /^[!-~]{4,64}$/.test(code),
          "Enter the printer LAN IP and access code.",
        );
        let serial;
        try {
          const old = device();
          if (old.host === host) serial = old.serial;
        } catch {}
        serial ||= await discover(host);
        const candidate = new Printer(serial, code, host);
        await candidate.read();
        store.save({ printer: { host, serial, code } });
        cached = candidate;
        return json({ message: "AD5X authenticated. Connection saved." });
      }
      case "/automatic":
        store.save({ printer: null });
        cached = null;
        return json({ message: "Using PancakeSlicer pairing." });
      case "/camera-test": {
        const frame = await device().camera();
        return json({
          message:
            "Camera responding • " +
            Math.ceil(frame.length / 1024) +
            " KB frame received.",
        });
      }
      case "/test":
        await device().read();
        return json({ message: "AD5X authenticated. Live status received." });
      case "/invite": {
        const hosts = addresses(body.local, body.remote);
        store.save({ hosts });
        const qr = await QRCode.toDataURL(
          JSON.stringify({ forge: 21, ...phones.invite() }),
          { width: 360, margin: 3 },
        );
        return json({ qr });
      }
      case "/revoke":
        store.save({ devices: [] });
        phones.invalidate();
        return json({ message: "QR pairings removed." });
      case "/slicer": {
        const host = body.host.trim();
        check(
          !host ||
            privateAddress(host) ||
            (/^[a-z0-9_-]{1,85}$/i.test(host) && !/^\d+$/.test(host)),
          "Use a private IPv4 address or a Docker service name.",
        );
        const next = new Slicer(pancake(host || defaultHost));
        await next.profiles();
        store.save({ slicer: host });
        slicer = next;
        return json({ message: "PancakeSlicer connected." });
      }
      case "/slice-test": {
        check(!testing, "A slicing test is already running.");
        testing = true;
        try {
          return json(await testSlice());
        } finally {
          testing = false;
        }
      }
      default:
        return json({}, 404);
    }
  } catch (e) {
    return json({ message: safe(e) }, 422);
  }
}).listen(8080, "0.0.0.0");
