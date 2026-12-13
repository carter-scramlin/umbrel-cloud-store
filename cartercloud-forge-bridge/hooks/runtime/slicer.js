import { copies } from "./geometry.js";
import { overrides, inspect } from "./tuning.js";
import { request } from "node:http";
import { createHash, randomUUID } from "node:crypto";
import { check, mappings } from "./printer.js";

const sha = (bytes) => createHash("sha256").update(bytes).digest("hex");
const first = (v) => (Array.isArray(v) ? v[0] : v);
const materialType = (s) =>
  String(s || "")
    .toUpperCase()
    .match(/\b(PLA|PETG|ABS|ASA|TPU|PC|PA|PVA|HIPS|PET|PCTG)\b/)?.[1] || "";
const active = (items, bad) => items.filter((x) => !x.archived && !bad[x.id]);
export function catalog({ document: d, problems = {} }) {
  const filaments = active(d.filaments, problems);
  const printers = active(d.printers, problems)
    .filter((p) => /AD5X/i.test(p.model + " " + p.name))
    .map((p) => ({
      id: p.id,
      name: p.name,
      manual: p.swap === "manual",
      nozzle: p.nozzles?.[0]?.diameter,
      process: p.process,
      slots: p.slots.flatMap((s) => {
        const f = filaments.find(
          (f) => f.id === s.filament || f.aliases?.includes(s.filament),
        );
        if (!f) return [];
        return [
          {
            id: s.id,
            filament: f.id,
            name: f.name,
            color: s.colour || "",
            material: materialType(
              first(f.settings?.filament_type) || f.name + " " + f.product,
            ),
          },
        ];
      }),
    }));
  printers.sort((a, b) => b.slots.length - a.slots.length);
  return {
    printers,
    processes: active(d.processes, problems).map(({ id, name }) => ({
      id,
      name,
    })),
    revision: d.revision,
  };
}

export function pancake(
  host = "cartercloud-pancakeslicer-mcp",
  port = 6868,
  token = "",
) {
  return (path, method = "GET", body, key) =>
    new Promise((resolve, reject) => {
      const blob = Buffer.isBuffer(body);
      const headers = {
        Host: "umbrel.local",
        "Content-Type": blob ? "application/octet-stream" : "application/json",
      };
      if (token) headers.Authorization = "Bearer " + token;
      if (key) headers["Idempotency-Key"] = key;
      const payload = blob
        ? body
        : body
          ? Buffer.from(JSON.stringify(body))
          : undefined;
      if (payload) headers["Content-Length"] = payload.length;
      const req = request(
        {
          host,
          port,
          path: "/api" + path,
          method,
          headers,
          signal: AbortSignal.timeout(60000),
        },
        async (res) => {
          try {
            check(
              res.statusCode >= 200 && res.statusCode < 300,
              "PancakeSlicer rejected " +
                path.split("/")[1] +
                " (" +
                res.statusCode +
                "). Check profiles and access.",
            );
            const data = [],
              raw = path.endsWith("/download");
            let size = 0;
            for await (const chunk of res) {
              size += chunk.length;
              check(
                size <= (raw ? 128 : 12) * 1024 * 1024,
                "PancakeSlicer response too large.",
              );
              data.push(chunk);
            }
            const bytes = Buffer.concat(data);
            resolve(raw || blob ? bytes : JSON.parse(bytes));
          } catch (e) {
            res.destroy();
            reject(e);
          }
        },
      );
      req.on("error", () =>
        reject(
          new RangeError(
            "PancakeSlicer unavailable. Check its private network.",
          ),
        ),
      );
      req.end(payload);
    });
}

export function verifyArtifact(bytes, tools) {
  const text = bytes.toString("utf8");
  check(
    !text.includes("\0") && /^G[01] .*E[\d.]+/m.test(text),
    "Expected plain extrusion G-code.",
  );
  check(
    !/^\s*(?:M25|M600|PAUSE|ZMOD|START_PRINT|PRINT_START)\b/im.test(text),
    "Manual pause or firmware-specific macro found. Review in PancakeSlicer.",
  );
  const field = (name) =>
    text
      .match(new RegExp("^; " + name + " = (.+)$", "m"))?.[1]
      .split(";")
      .map((x) => x.trim()) || [];
  const types = field("filament_type"),
    colors = field("filament_colour");
  const used = new Set(
    [...text.matchAll(/^\s*T(\d+)\b/gm)].map((m) => Number(m[1])),
  );
  check(
    types.length === tools.length &&
      colors.length === tools.length &&
      tools.every(
        ({ material, color }, i) =>
          types[i].toUpperCase() === material.toUpperCase() &&
          color.toUpperCase() === colors[i].slice(0, 7).toUpperCase() &&
          (tools.length === 1 || used.has(i)),
      ) &&
      [...used].every((i) => i < tools.length),
    "G-code materials or tools differ from your selection. Review in PancakeSlicer.",
  );
  return (
    text.match(
      /^; (?:model printing time|estimated printing time[^=]*) = ([^;\r\n]+)/m,
    )?.[1] || ""
  );
}

export class Slicer {
  constructor(api) {
    this.api = api;
    this.jobs = new Map();
  }
  async profiles() {
    return catalog(await this.api("/library"));
  }
  async submit(options, data, printer) {
    const { printerId, processId, tools, type, height, leveling, revision } =
      options;
    check(
      ["stl", "3mf"].includes(type) && data.length > 0,
      "Choose STL or 3MF.",
    );
    check([0.12, 0.16, 0.2, 0.24].includes(height), "Invalid layer height.");
    check(
      Array.isArray(tools) &&
        tools.length > 0 &&
        tools.length <= (type === "stl" ? 1 : 4),
      "Invalid tool count.",
    );
    const c = await this.profiles();
    const p = c.printers.find((p) => p.id === printerId);
    check(
      c.revision === revision &&
        p &&
        c.processes.some((x) => x.id === processId),
      "Profiles changed. Reopen preparation.",
    );
    const profiles = tools.map((t) => p.slots.find((s) => s.id === t.profile));
    check(profiles.every(Boolean), "Saved filament profile is missing.");
    const library = {
      printer: p.id,
      print: processId,
      filaments: profiles.map((s) => s.filament),
      slots: profiles.map((s) => s.id),
      layerHeight: height,
    };
    const settings = overrides(options);
    const live = await printer.read();
    const selected = tools.map((t) => live.slots.find((s) => s.id === t.slot));
    if (options.format === 21) {
      check(
        selected.every(
          (s, i) =>
            s && s.color === tools[i].color && s.material === tools[i].material,
        ),
        "IFS changed. Review your colors again.",
      );
      library.project = {
        filaments: selected.map((s) => ({ filament_colour: [s.color] })),
      };
    }
    if (Object.keys(settings).length)
      library.project = { ...library.project, process: settings };
    // Orca defaults to Y=220, exactly on the edge of this 220 mm bed.
    // Pass a project-local position. Pancake still enforces collision and plate checks.
    if (tools.length > 1) {
      library.project = {
        ...library.project,
        // Keep the tower at print height to avoid downward travel beside printed objects.
        process: {
          ...settings,
          wipe_tower_x: [15],
          wipe_tower_y: [155],
          wipe_tower_no_sparse_layers: "0",
        },
      };
    }
    const a = await this.api("/resolve", "POST", library);
    check(
      a.printer.status.ok &&
        a.print.status.ok &&
        a.filaments.length === tools.length &&
        a.filaments.every((f) => f.status.ok),
      "PancakeSlicer cannot resolve these profiles.",
    );
    check(
      a.revision === undefined || a.revision === revision,
      "Profiles changed. Reopen preparation.",
    );
    const manual =
      tools.length > 1 &&
      (p.manual ||
        String(a.printer.values?.manual_filament_change) === "1" ||
        /^(M25|M600|PAUSE)$/i.test(
          String(a.printer.values?.change_filament_gcode).trim(),
        ));
    const blocked = manual
      ? "This profile pauses for manual filament changes. Automatic IFS start is unavailable. Review the project in PancakeSlicer."
      : "";
    const planned = a.filaments.map((f, i) => ({
      slot: tools[i].slot,
      material: first(f.values.filament_type),
      color: first(f.values.filament_colour)?.slice(0, 7) || profiles[i].color,
    }));
    const expected = mappings(planned, live.slots);
    const count = options.copies ?? 1;
    check(count === 1 || type === "stl", "Use a single copy for 3MF.");
    data = copies(data, count);
    const plate = options.plate;
    if (plate != null)
      check(
        type === "3mf" && Number.isInteger(plate) && plate > 0 && plate <= 999,
        "Invalid plate selection.",
      );
    if (options.format === 21)
      check(
        expected.every(
          (m) =>
            m.slotMaterialColor.toUpperCase() ===
            m.toolMaterialColor.toUpperCase(),
        ),
        "The slicer profile did not accept your selected colors.",
      );
    const sha256 = sha(data);
    await this.api("/blobs/" + sha256, "PUT", data);
    const id = randomUUID().replaceAll("-", "");
    const job = await this.api(
      "/jobs",
      "POST",
      {
        library,
        files: [{ name: "model." + type, sha256 }],
        output: "gcode",
        force_planar: true,
        ...(plate ? { plate_index: plate } : {}),
        ...(Object.keys(settings).length ? { settings } : {}),
        filename: "forge-" + id,
      },
      id,
    );
    check(/^[\w-]{1,100}$/.test(job.id), "Invalid slice ID.");
    for (const [k, v] of this.jobs)
      if (v.expires < Date.now()) this.jobs.delete(k);
    this.jobs.set(id, {
      remote: job.id,
      settings:
        options.format === 21
          ? { layer_height: height, ...settings }
          : settings,
      copies: count,
      plate,
      printerKey: printer.key?.(),
      blocked,
      expires: Date.now() + 3600000,
      planned,
      expected,
      leveling: leveling === true,
    });
    return { id };
  }
  job(id) {
    const j = this.jobs.get(id);
    check(j && j.expires > Date.now(), "Slice expired. Prepare again.");
    return j;
  }
  async poll(id) {
    const j = this.job(id),
      path = "/jobs/" + j.remote;
    const { state, stage, error, error_code } = await this.api(path);
    if (
      [
        "idle",
        "storing",
        "queued",
        "running",
        "pending",
        "slicing",
        "preparing",
      ].includes(state)
    )
      return { state, stage };
    check(
      state === "done",
      "Slice " +
        state +
        ". " +
        String(
          error ||
            error_code ||
            "Check the model, plate and profiles in PancakeSlicer.",
        )
          .replace(/https?:\/\/\S+|[a-f0-9]{32,}/gi, "…")
          .replace(/[\r\n]+/g, " ")
          .slice(0, 165),
    );
    if (!j.digest) {
      const data = await this.api(path + "/download");
      try {
        j.time = verifyArtifact(data, j.planned);
      } catch (error) {
        if (!(error instanceof RangeError)) throw error;
        j.blocked ||= error.message;
      }
      const audit = inspect(data, j.settings);
      j.actual = audit.actual;
      j.blocked ||= audit.problem || "";
      j.size = data.length;
      j.digest = sha(data);
    }
    return {
      state,
      blocked: j.blocked,
      size: j.size,
      time: j.time,
      digest: j.digest,
      mappings: j.expected,
      actual: j.actual,
      copies: j.copies,
      plate: j.plate,
    };
  }
  async send(id, digest, printer, start = true, record = false) {
    const j = this.job(id);
    check(!j.blocked, j.blocked);
    check(
      j.digest && digest === j.digest && !j.used,
      "Already sent or stale preview. Check AD5X.",
    );
    j.used = true; // Never retry an ambiguous physical action.
    const data = await this.api("/jobs/" + j.remote + "/download");
    check(sha(data) === j.digest, "The artifact changed. Slice again.");
    check(printer.key?.() === j.printerKey, "Printer changed. Prepare again.");
    await printer.send(
      id,
      data,
      j.planned,
      j.expected,
      j.leveling,
      start,
      record,
    );
    return { accepted: true };
  }
}
