import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { bridge, privateAddress, savedConnection } from "./server.js";
import { identity } from "./identity.js";
import { Slicer, pancake } from "./slicer.js";

const writes = process.env.ENABLE_PRINTER_ACTIONS === "yes";
const domain = /^[a-z0-9-]+\.local$/i.test(process.env.FORGE_DOMAIN)
  ? process.env.FORGE_DOMAIN
  : "umbrel.local";
const keys = identity(process.env.FORGE_PASSWORD);
delete process.env.FORGE_PASSWORD;
const slicer = new Slicer(pancake());
let paired;
function device() {
  if (!paired) {
    try {
      paired = savedConnection((name) =>
        readFileSync("/run/pairing/" + name, "utf8"),
      );
    } catch {
      throw new RangeError(
        "Save one Flashforge LAN printer with serial and access code in PancakeSlicer.",
      );
    }
  }
  return paired;
}
const printer = {
  read: () => device().read(),
  camera: () => device().camera(),
  control: (...args) => device().control(...args),
  send: (...args) => device().send(...args),
};
const api = bridge({ ...keys, printer, slicer, writes });
api.prependListener("connection", (socket) => {
  if (!privateAddress(socket.remoteAddress, true)) socket.destroy();
});
api.listen(8396, "0.0.0.0");

// The Umbrel gateway serves instructions only. No mobile tokens, passwords,
// printer names or control routes are available from this listener.
const page = readFileSync(new URL("index.html", import.meta.url), "utf8");
createServer(async (req, res) => {
  res.setHeader("Cache-Control", "no-store");
  res.setHeader(
    "Content-Security-Policy",
    "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'",
  );
  res.setHeader("X-Content-Type-Options", "nosniff");
  if (req.method !== "GET" && req.method !== "HEAD") {
    res.writeHead(405);
    return res.end();
  }
  if (req.url === "/health") return res.end("Ready");
  if (req.url.split("?")[0] !== "/") {
    res.writeHead(404);
    return res.end();
  }
  let status =
    "Save one Flashforge LAN connection with its serial and access code in PancakeSlicer.";
  try {
    device();
    status = "Saved LAN credentials found";
  } catch {}
  res.setHeader("Content-Type", "text/html; charset=utf-8");
  res.end(
    page
      .replaceAll("{{domain}}", domain)
      .replace("{{pairing}}", status)
      .replace(
        "{{actions}}",
        writes ? "Enabled" : "Off • monitoring and slicing only",
      ),
  );
}).listen(8080, "0.0.0.0");
