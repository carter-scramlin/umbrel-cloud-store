import { createServer } from "node:http";
import { createHash, timingSafeEqual } from "node:crypto";

import { createServer as secureServer } from "node:https";
import { isIPv4 } from "node:net";
import { Printer, check } from "./printer.js";

async function read(req, limit = 8192) {
  let size = 0;
  const chunks = [];
  for await (const chunk of req) {
    size += chunk.length;
    check(size <= limit, "File too large.");
    chunks.push(chunk);
  }
  return Buffer.concat(chunks);
}

export function bridge(config) {
  const {
    token,
    printer,
    lapses,
    writes = false,
    tls,
    devices,
    diagnostics,
  } = config;
  check(token.length >= 32, "Use a random token of at least 32 characters.");
  const key = Buffer.from("Bearer " + token);
  let busy = false;
  const listener = async (req, res) => {
    const slicer = config.slicer;
    res.setHeader("Cache-Control", "no-store");
    const reply = (body, status = 200) => {
      res.writeHead(status, { "Content-Type": "application/json" });
      res.end(JSON.stringify(body));
    };
    try {
      const auth = Buffer.from(req.headers.authorization || "");
      const owner = auth.length === key.length && timingSafeEqual(auth, key);
      const route = req.method + " " + req.url;
      if (devices && route === "POST /pair")
        return reply(devices.redeem(JSON.parse(await read(req)).ticket));
      if (!owner && !devices?.valid(auth.toString()))
        return reply(
          { message: "Pair this phone again in Forge Bridge." },
          401,
        );
      if (owner && devices && route === "POST /invite")
        return reply(
          devices.invite(JSON.parse((await read(req)).toString() || "{}")),
        );
      if (devices && !owner && route === "POST /unpair") {
        devices.remove(auth.toString());
        return reply({ removed: true });
      }
      if (owner && diagnostics && route === "GET /diagnostics")
        return reply(await diagnostics());
      if (route === "GET /status")
        return reply({
          ...(await printer.read()),
          writes,
          timelapse: !!lapses,
          recording: !!lapses?.current,
          hosts: devices?.hosts(),
        });
      if (owner && route === "POST /transfer") {
        const data = JSON.parse(await read(req));
        check(
          !busy && data.confirm === "upload-only",
          "Confirm file transfer without printing.",
        );
        busy = true;
        try {
          return reply(await slicer.send(data.id, data.digest, printer, false));
        } finally {
          busy = false;
        }
      }
      if (route === "GET /timelapses" && lapses) return reply(lapses.list());
      const shot = /^GET \/timelapses\/([a-f0-9-]{36})\/([0-9]{1,6})$/.exec(
        route,
      );
      if (shot && lapses) {
        const bytes = await lapses.frame(shot[1], Number(shot[2]));
        res.writeHead(200, { "Content-Type": "image/jpeg" });
        return res.end(bytes);
      }
      if (route === "GET /camera") {
        const frame = await printer.camera();
        res.writeHead(200, { "Content-Type": "image/jpeg" });
        return res.end(frame);
      }
      if (route === "GET /profiles") return reply(await slicer.profiles());
      if (route === "POST /slice") {
        const settings = JSON.parse(
          Buffer.from(
            req.headers["x-forge-options"] || "",
            "base64",
          ).toString(),
        );
        return reply(
          await slicer.submit(
            settings,
            await read(req, 64 * 1024 * 1024),
            printer,
          ),
        );
      }
      if (/^GET \/slice\/[a-f0-9]{32}$/.test(route))
        return reply(await slicer.poll(req.url.slice(7)));
      const kind = ["/stored", "/filament"].includes(req.url)
        ? req.url.slice(1)
        : null;
      const principal = kind && createHash("sha256").update(auth).digest("hex");
      if (kind && req.method === "GET")
        return reply(await printer.station.review(kind, principal));
      if (
        [
          "POST /send",
          "POST /clear",
          "POST /timelapses",
          "POST /control",
          "POST /stored",
          "POST /filament",
        ].includes(route)
      ) {
        check(writes, "Printer actions disabled on Umbrel.");
        const data = JSON.parse(await read(req));
        check(!busy && data.confirm === true, "Action busy or not confirmed.");
        busy = true;
        try {
          if (route === "POST /clear") {
            check(
              data.bedClear === true,
              "Confirm the bed is physically clear.",
            );
            await printer.acknowledge(data.ticket);
            return reply({ accepted: true });
          }
          if (route === "POST /timelapses" && lapses)
            return reply(await lapses.command(data));
          if (kind || route === "POST /send") {
            const record = data.record === true && kind !== "filament";
            if (record) lapses.available();
            const device = record ? lapses.device() : null;
            const result = kind
              ? await printer.station.execute(kind, data, principal)
              : await slicer.send(data.id, data.digest, printer, true, record);
            if (record) {
              // Once accepted, a recorder error must never look like a failed print.
              try {
                lapses.begin(
                  device,
                  result.fileName || "Forge-" + data.id.slice(0, 12) + ".gcode",
                  true,
                );
              } catch {
                result.warning =
                  "Print accepted. Recording unavailable. Check Umbrel storage.";
              }
            }
            return reply(result);
          }
          check(
            ["pause", "resume", "cancel"].includes(data.action),
            "Invalid action.",
          );
          await printer.control(data.action, data.name);
          return reply({ accepted: true });
        } finally {
          busy = false;
        }
      }
      reply({ message: "Unknown operation." }, 404);
    } catch (e) {
      reply(
        {
          message:
            e instanceof RangeError
              ? e.message
              : "Could not confirm the request. Check Umbrel and AD5X.",
        },
        422,
      );
    }
  };
  const server = tls ? secureServer(tls, listener) : createServer(listener);
  server.requestTimeout = 120000;
  server.headersTimeout = 15000;
  return server;
}

export function privateAddress(ip, tailnet = false) {
  if (!isIPv4(ip)) return false;
  const [a, b] = ip.split(".").map(Number);
  return (
    a === 10 ||
    (a === 172 && b >= 16 && b < 32) ||
    (a === 192 && b === 168) ||
    (tailnet && a === 100 && b >= 64 && b <= 127)
  );
}

export function savedConnection(read) {
  const { connections } = JSON.parse(read("connections.json"));
  const matches = connections.filter((c) => c.kind === "flashforge");
  check(
    matches.length === 1,
    "Expected one Flashforge connection in PancakeSlicer.",
  );
  const [c] = matches;
  check(privateAddress(c.host), "Expected a private LAN address.");
  check(
    /^[a-f0-9]{16}$/.test(c.id) && c.serial,
    "Missing serial or invalid printer reference.",
  );
  const code = read(c.id + ".code").trim();
  check(code, "No LAN access code configured.");
  return new Printer(c.serial, code, c.host);
}
