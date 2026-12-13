import { randomUUID } from "node:crypto";
import { Camera } from "./camera.js";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import ff from "@ghosttypes/ff-api";

// Pinned v3 parser. Upstream's public connectPrinter also takes a TCP
// control lock, which monitoring must never do.
const require = createRequire(import.meta.url);
const { MachineInfo } = require(
  join(dirname(require.resolve("@ghosttypes/ff-api")), "models/MachineInfo.js"),
);

export function check(condition, message) {
  if (!condition) throw new RangeError(message);
}

export function mappings(tools, slots) {
  check(
    tools.length >= 1 &&
      tools.length <= 4 &&
      new Set(tools.map((t) => t.slot)).size === tools.length,
    "Select a different IFS slot for each tool.",
  );
  const result = tools.map(({ slot, material, color }, toolId) => {
    const s = slots.find((s) => s.id === slot);
    check(
      s?.material && s.color,
      "IFS " + slot + " is missing filament or color data.",
    );
    check(
      material && s.material.toUpperCase() === material.toUpperCase(),
      "IFS " + slot + " needs " + material + ".",
    );
    check(
      /^#[0-9a-f]{6}$/i.test(s.color) && /^#[0-9a-f]{6}$/i.test(color),
      "Check IFS and profile colors.",
    );
    return {
      toolId,
      slotId: slot,
      materialName: s.material,
      toolMaterialColor: color,
      slotMaterialColor: s.color,
    };
  });
  ff.validateMaterialMappings(result);
  return result;
}

export class Printer {
  constructor(serial, code, host, httpPort = 8898) {
    this.host = host;
    this.serial = serial;
    this.http = new ff.HttpCore(host, serial, code, { httpPort });
    this.http.http.interceptors.request.use((config) => {
      if (config.url?.endsWith("/detail")) config.timeout = 5000;
      else if (!config.timeout) config.timeout = 65000;
      return config;
    });
    Object.assign(this.http.http.defaults, {
      maxRedirects: 0,
      proxy: false,
      maxContentLength: 2 ** 20,
    });
  }
  async read() {
    const { response, reachable } = await this.http.fetchDetail();
    check(
      response,
      reachable
        ? "Check the AD5X serial and LAN access code on Umbrel."
        : "AD5X offline. Check LAN mode and power.",
    );
    const d = response.detail;
    check(
      d.pid === 38 || /^0*26$/i.test(String(d.pid)),
      "Unexpected printer. Expected AD5X.",
    );
    for (const slot of d.matlStationInfo?.slotInfos ?? []) {
      slot.hasFilament = [1, "1", true].includes(slot.hasFilament);
    }
    const info = new MachineInfo().fromDetail(d);
    check(info, "Invalid AD5X status.");
    this.device ??= new ff.AD5XBackend(this.http, info);
    const {
      state,
      temperatures,
      job,
      materialStation: ifs,
    } = ff.snapshotFromMachineInfo(info, this.device.capabilities);
    const p = job?.progress;
    const idle =
      ["Ready", "Completed", "Cancelled"].includes(state) &&
      !Number(ifs?.stateAction ?? 0) &&
      (!d.errorCode || /^0+$/.test(d.errorCode));
    const key = idle
      ? JSON.stringify([state, d.printFileName, d.printDuration, d.printLayer])
      : null;
    if (!key || this.clearance?.key !== key)
      this.clearance = key ? { key, ticket: randomUUID() } : null;
    return {
      model: "FlashForge AD5X",
      clearTicket: this.clearance?.ticket || "",
      capabilities: {
        ifs: !!ifs,
        camera: !!d.cameraStreamUrl,
        leveling: true,
        controls: ["pause", "resume", "cancel"],
      },
      state,
      name: job?.fileName ?? "",
      progress: p?.percentage ?? 0,
      minutes: p?.timeRemainingMinutes ?? 0,
      layer: p?.currentLayer ?? 0,
      layers: p?.totalLayers ?? 0,
      nozzle: temperatures.extruder.current,
      target: temperatures.extruder.target,
      bed: temperatures.bed.current,
      bedTarget: temperatures.bed.target,
      firmware: d.firmwareVersion ?? "",
      camera: !!d.cameraStreamUrl,
      error:
        d.errorCode && !/^0+$/.test(d.errorCode) ? String(d.errorCode) : "",
      changing: Number(ifs?.stateAction ?? 0) !== 0,
      ifsAction: Number(ifs?.stateAction ?? 0),
      ifsStep: Number(ifs?.stateStep ?? 0),
      ifsSlot: Number(d.matlStationInfo?.currentLoadSlot ?? 0),
      slots: (ifs?.slots ?? []).map((s) => ({
        id: s.slotId,
        material: s.materialType ?? "",
        color: s.materialColor
          ? "#" + s.materialColor.replace(/^#/, "").slice(0, 6)
          : "",
        active: s.isActive,
        present: !s.isEmpty,
      })),
    };
  }
  async acknowledge(ticket) {
    const s = await this.read();
    check(
      ticket && s.clearTicket === ticket,
      "Printer state changed. Check the screen and bed again.",
    );
    this.clearance = null;
    check(
      await this.device.clearPlatform(),
      "Could not confirm dismissal. Check the AD5X screen.",
    );
  }
  async control(action, name) {
    const status = await this.read();
    const allowed = {
      pause: ["Printing"],
      resume: ["Paused"],
      cancel: ["Paused", "Printing", "Heating"],
    };
    check(
      name && status.name === name && allowed[action]?.includes(status.state),
      "Job changed. Refresh first.",
    );
    check(
      await this.device[action + "Job"](),
      "Command unconfirmed. Check the printer before retrying.",
    );
  }
  async send(
    id,
    data,
    tools,
    expected,
    leveling,
    start = true,
    record = false,
  ) {
    const s = await this.read();
    check(
      s.state === "Ready" && !s.error && !s.changing,
      "Wait for AD5X to be ready and clear the plate.",
    );
    const materialMappings = mappings(tools, s.slots);
    check(
      JSON.stringify(materialMappings) === JSON.stringify(expected),
      "IFS changed. Prepare again.",
    );
    const dir = await mkdtemp(join(tmpdir(), "forge-"));
    try {
      const filePath = join(dir, "Forge-" + id.slice(0, 12) + ".gcode");
      await writeFile(filePath, data, { mode: 0o600 });
      check(
        await this.device.uploadFile({
          filePath,
          startPrint: start,
          timeLapseVideo: start && record,
          levelingBeforePrint: start && leveling,
          materialMappings,
        }),
        "Upload unconfirmed. Check AD5X before retrying.",
      );
    } finally {
      await rm(dir, { recursive: true, force: true });
    }
  }
  async camera(recording = false) {
    this.feed ??= new Camera(this.host);
    if (recording) this.feed.recording = true;
    return this.feed.frame();
  }
}
