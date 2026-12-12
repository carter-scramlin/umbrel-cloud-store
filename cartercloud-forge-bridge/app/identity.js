import {
  readFileSync,
  existsSync,
  mkdtempSync,
  writeFileSync,
  rmSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  createPublicKey,
  createHash,
  generateKeyPairSync,
  createHmac,
} from "node:crypto";
import { execFileSync } from "node:child_process";

// Use separate proofs for the TLS key and the Android client. The 256-bit
// Umbrel app password is never sent on the network or placed in the certificate.
export function identity(password, root) {
  if (!/^[0-9a-f]{64}$/.test(password ?? ""))
    throw new Error("Umbrel app password missing.");
  const path = root && join(root, "bridge-key.pem");
  let key = path && existsSync(path) ? readFileSync(path) : null;
  if (!key) {
    const { privateKey } = generateKeyPairSync("ec", {
      namedCurve: "prime256v1",
    });
    key = privateKey.export({ type: "pkcs8", format: "pem" });
    if (path)
      writeFileSync(path, key, { mode: 0o600, flag: "wx", flush: true });
  }
  const spki = createPublicKey(key).export({ type: "spki", format: "der" });
  const proof = createHmac("sha256", password)
    .update("forge-server-v1:")
    .update(spki)
    .digest("hex");
  const dns = proof.slice(0, 32) + "." + proof.slice(32) + ".forge.invalid";
  const dir = mkdtempSync(join(tmpdir(), "identity-"));
  const file = join(dir, "key.pem");
  let cert;
  try {
    writeFileSync(file, key, { mode: 0o600 });
    cert = execFileSync(
      "openssl",
      [
        "req",
        "-new",
        "-x509",
        "-key",
        file,
        "-days",
        "825",
        "-sha256",
        "-subj",
        "/CN=Forge Bridge",
        "-addext",
        "subjectAltName=DNS:" + dns,
        "-addext",
        "basicConstraints=critical,CA:FALSE",
        "-addext",
        "extendedKeyUsage=serverAuth",
      ],
      { env: { PATH: process.env.PATH } },
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
  const token = createHmac("sha256", password)
    .update("forge-client-v1")
    .digest("hex");
  return {
    token,
    pin: createHash("sha256").update(spki).digest("hex"),
    tls: { key, cert, minVersion: "TLSv1.2" },
  };
}
