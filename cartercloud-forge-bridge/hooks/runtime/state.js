import fs from "node:fs";
import {
  createCipheriv,
  createDecipheriv,
  randomBytes,
  createHash,
  scryptSync,
  timingSafeEqual,
} from "node:crypto";
import { check } from "./printer.js";
import { privateAddress } from "./server.js";
import { createConnection } from "node:net";
import { createSocket } from "node:dgram";
const digest = (str) => createHash("sha256").update(str).digest();
export function storage(root, password) {
  const file = root + "/configuration.v1";
  const key = scryptSync(password, "forge/storage/1", 32);
  function read() {
    if (!fs.existsSync(file)) return { devices: [] };
    const b = fs.readFileSync(file);
    const d = createDecipheriv("aes-256-gcm", key, b.subarray(0, 12));
    d.setAuthTag(b.subarray(12, 28));
    return JSON.parse(Buffer.concat([d.update(b.subarray(28)), d.final()]));
  }
  let state = read();
  return {
    get: () => state,
    save(delta) {
      const next = { ...state, ...delta };
      const iv = randomBytes(12),
        c = createCipheriv("aes-256-gcm", key, iv);
      const body = Buffer.concat([c.update(JSON.stringify(next)), c.final()]);
      fs.writeFileSync(
        file + ".tmp",
        Buffer.concat([iv, c.getAuthTag(), body]),
        { mode: 0o600, flush: true },
      );
      fs.renameSync(file + ".tmp", file);
      state = next;
    },
  };
}
export function addresses(local, remote = "") {
  const l = local.trim().toLowerCase(),
    r = remote.trim().toLowerCase();
  check(
    privateAddress(l) || /^[a-z0-9-]+\.local$/.test(l),
    "Enter a private LAN address or .local name.",
  );
  check(
    !r ||
      (/^100\./.test(r) && privateAddress(r, true)) ||
      /^[a-z0-9-]+(?:\.[a-z0-9-]+)*\.ts\.net$/.test(r),
    "Enter the Umbrel Tailscale IP or full .ts.net name.",
  );
  return { local: l, remote: r };
}
export function devices(store, pin, domain) {
  let pending;
  const hosts = () => store.get().hosts || addresses(domain);
  return {
    hosts,
    invalidate() {
      pending = null;
    },
    remove(auth) {
      const key = digest(auth.slice(7)).toString("hex");
      store.save({ devices: store.get().devices.filter((x) => x !== key) });
    },
    invite(settings) {
      if (settings?.local)
        store.save({ hosts: addresses(settings.local, settings.remote) });

      const ticket = randomBytes(24).toString("hex");
      pending = { hash: digest(ticket), expires: Date.now() + 120000 };
      return { ticket, pin, ...hosts() };
    },
    redeem(ticket) {
      check(
        pending &&
          pending.expires > Date.now() &&
          typeof ticket === "string" &&
          timingSafeEqual(pending.hash, digest(ticket)),
        "Pairing expired. Create a new QR code on Umbrel.",
      );
      pending = null;
      const token = randomBytes(32).toString("hex");
      const list = store.get().devices;
      check(list.length < 32, "Remove previous phone pairings on Umbrel.");
      store.save({ devices: [...list, digest(token).toString("hex")] });
      return { token, ...hosts() };
    },
    valid(auth) {
      if (!/^Bearer [a-f0-9]{64}$/.test(auth)) return false;
      const h = digest(auth.slice(7));
      return store
        .get()
        .devices.some((x) => timingSafeEqual(h, Buffer.from(x, "hex")));
    },
  };
}
// Targeted LAN discovery. Only accept the modern 276-byte reply from the requested IP.
export async function discover(host) {
  check(privateAddress(host), "Enter a private printer IP.");
  // Stock M115 is informational and does not require taking a control lock.
  const serial = await new Promise((resolve) => {
    const sock = createConnection({ host, port: 8899 }, () =>
      sock.write("~M115\r\n"),
    );
    let bytes = "";
    const timer = setTimeout(() => finish(), 2000);
    function finish(value) {
      clearTimeout(timer);
      sock.destroy();
      resolve(value);
    }
    sock
      .on("error", () => finish())
      .on("end", () => finish())
      .on("data", (chunk) => {
        bytes += chunk;
        const m = bytes.match(/\bSN\s*:\s*([A-Za-z0-9_-]{5,80})[\r\n\s]/i);
        if (m || bytes.length > 4096) finish(m?.[1]);
      });
  });
  if (serial) return serial;
  return new Promise((resolve, reject) => {
    const socket = createSocket("udp4");
    let done = false;
    function finish(serial) {
      if (done) return;
      done = true;
      clearTimeout(timer);
      socket.close();
      if (serial) resolve(serial);
      else
        reject(
          new RangeError(
            "No AD5X discovery reply. Check the IP and LAN mode, or save the connection in PancakeSlicer.",
          ),
        );
    }
    const timer = setTimeout(() => finish(), 3500);
    socket.on("error", () => finish());
    socket.on("message", (bytes, peer) => {
      if (peer.address !== host || bytes.length !== 276) return;
      const serial = bytes.subarray(146, 274).toString().split("\0")[0].trim();
      if (/^[A-Za-z0-9_-]{5,80}$/.test(serial)) finish(serial);
    });
    for (const port of [48899, 19000, 8899])
      socket.send(Buffer.alloc(0), port, host);
  });
}
