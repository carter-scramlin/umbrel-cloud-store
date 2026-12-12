import { check } from "./printer.js";

export function sample() {
  const vertices = [
    [0, 0, 0],
    [14, 0, 0],
    [14, 14, 0],
    [0, 14, 0],
    [0, 0, 6],
    [14, 0, 6],
    [14, 14, 6],
    [0, 14, 6],
  ];
  const faces = [
    [0, 3, 2, 1],
    [4, 5, 6, 7],
    [0, 1, 5, 4],
    [1, 2, 6, 5],
    [2, 3, 7, 6],
    [3, 0, 4, 7],
  ];
  const out = Buffer.alloc(84 + 600);
  out.writeUInt32LE(12, 80);
  let off = 96;
  for (const [a, b, c, d] of faces)
    for (const tri of [
      [a, b, c],
      [a, c, d],
    ]) {
      for (const i of tri)
        for (const n of vertices[i]) {
          out.writeFloatLE(n, off);
          off += 4;
        }
      off += 14;
    }
  return out;
}

// Repeat whole binary meshes as a single centered STL. Keep project geometry intact.
export function copies(bytes, n) {
  if (n === 1) return bytes;
  check(
    Number.isInteger(n) &&
      n > 1 &&
      n <= 9 &&
      bytes.length * n <= 64 * 1024 * 1024,
    "Use 1–9 copies within 64 MB.",
  );
  const count = bytes.length >= 84 ? bytes.readUInt32LE(80) : 0;
  check(
    count > 0 && 84 + 50 * count === bytes.length,
    "Copies require binary STL. Duplicate this project in PancakeSlicer.",
  );
  const lo = [Infinity, Infinity],
    hi = [-Infinity, -Infinity];
  for (let i = 96; i < bytes.length; i += 50)
    for (let j = i; j < i + 36; j += 12)
      for (let k = 0; k < 2; k++) {
        let x = bytes.readFloatLE(j + 4 * k);
        lo[k] = Math.min(lo[k], x);
        hi[k] = Math.max(hi[k], x);
      }
  const [dx, dy] = hi.map((x, i) => x - lo[i] + 20);
  const cols = Array.from({ length: n }, (_, i) => i + 1)
    .sort(
      (a, b) =>
        Math.abs(a * dx - Math.ceil(n / a) * dy) -
        Math.abs(b * dx - Math.ceil(n / b) * dy),
    )
    .find((x) => x * dx <= 220 && Math.ceil(n / x) * dy <= 220);
  check(cols, "These copies do not fit the AD5X bed with safe spacing.");
  const out = Buffer.alloc(84 + 50 * count * n);
  out.writeUInt32LE(n * count, 80);
  for (let i = 0; i < n; i++) {
    const start = 84 + i * count * 50;
    bytes.copy(out, start, 84);
    for (let a = start + 12; a < start + count * 50; a += 50)
      for (let b = a; b < a + 36; b += 12) {
        out.writeFloatLE(out.readFloatLE(b) + (i % cols) * dx, b);
        out.writeFloatLE(
          out.readFloatLE(b + 4) + Math.floor(i / cols) * dy,
          b + 4,
        );
      }
  }
  return out;
}
