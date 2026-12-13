// Private, opt-in JPEG sequences. No camera port or file path is sent to a phone.
import {
  mkdirSync,
  readFileSync,
  renameSync,
  rmSync,
  writeFileSync,
  statfsSync,
} from "node:fs";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { randomUUID } from "node:crypto";
import { check } from "./printer.js";

const MB = 1024 * 1024,
  activeStates = ["Printing", "Heating", "Paused", "Pausing"];
const same = (a, b) =>
  a.replace(/^.*[\\/]/, "").toLowerCase() ===
  b.replace(/^.*[\\/]/, "").toLowerCase();
export class Timelapses {
  constructor(root, device, interval = 10000) {
    this.device = device;
    this.interval = interval;
    this.folder = join(root, "timelapses");
    mkdirSync(this.folder, { recursive: true, mode: 0o700 });
    this.index = join(this.folder, "library.json");
    try {
      this.clips = JSON.parse(readFileSync(this.index, "utf8"));
    } catch (e) {
      if (e.code !== "ENOENT") throw e;
      this.clips = [];
    }
    // Never resume capture across a restart without a fresh confirmation.
    for (const clip of this.clips)
      if (clip.active) {
        clip.active = false;
        clip.status = "Interrupted by bridge restart";
        this.save();
      }
  }
  save() {
    writeFileSync(this.index + ".tmp", JSON.stringify(this.clips), {
      mode: 0o600,
    });
    renameSync(this.index + ".tmp", this.index);
  }
  list() {
    return { items: this.clips };
  }
  get(id) {
    const c = this.clips.find((x) => x.id === id);
    check(c && /^[a-f0-9-]{36}$/.test(id), "Recording not found.");
    return c;
  }
  async frame(id, n) {
    const c = this.get(id);
    check(Number.isInteger(n) && n >= 0 && n < c.frames, "Frame unavailable.");
    return readFile(join(this.folder, c.id, n + ".jpg"));
  }
  remove(id) {
    const c = this.get(id);
    check(!c.active, "Stop the recording first.");
    rmSync(join(this.folder, c.id), { recursive: true, force: true });
    this.clips = this.clips.filter((x) => x !== c);
    this.save();
  }
  hasSpace() {
    const stats = statfsSync(this.folder);
    return (
      stats.bavail * stats.bsize > 128 * MB &&
      this.clips.reduce((n, c) => n + c.bytes, 0) < 510 * MB
    );
  }
  available() {
    check(!this.current, "A recording is already active.");
    check(
      this.clips.length < 80 && this.hasSpace(),
      "Free space in Timelapses before recording.",
    );
  }
  begin(p, name, waiting = false) {
    this.available();
    const clip = {
      id: randomUUID(),
      name,
      created: Date.now(),
      frames: 0,
      bytes: 0,
      active: true,
      status: waiting ? "Waiting for print" : "Starting",
    };
    mkdirSync(join(this.folder, clip.id), { mode: 0o700 });
    this.clips.unshift(clip);
    try {
      this.save();
    } catch (e) {
      this.clips.shift();
      throw e;
    }
    const run = (this.current = { clip, p, waiting, failures: 0 });
    this.schedule(run, 0);
    return clip.id;
  }
  schedule(run, ms) {
    run.timer = setTimeout(
      () =>
        this.tick(run).catch(() => {
          try {
            this.finish(run, "Storage unavailable");
          } catch {}
        }),
      ms,
    );
    run.timer.unref();
  }
  finish(run, status) {
    if (this.current !== run) return;
    clearTimeout(run.timer);
    this.current = null;
    if (run.p.feed) run.p.feed.recording = false;
    run.clip.active = false;
    run.clip.status = status;
    this.save();
  }
  async command(data) {
    if (data.action === "delete") this.remove(data.id);
    else if (data.action === "stop") {
      check(
        this.current && this.current.clip.id === data.id,
        "Recording changed.",
      );
      this.finish(this.current, "Stopped");
    } else {
      check(data.action === "start", "Unknown recording action.");
      const p = this.device(),
        s = await p.read();
      check(
        s.camera &&
          s.name &&
          s.name === data.name &&
          s.state === "Printing" &&
          this.device() === p,
        "Check the live job and camera.",
      );
      this.begin(p, s.name);
    }
    return { accepted: true };
  }
  async tick(run) {
    if (this.current !== run) return;
    const { clip, p } = run;
    if (Date.now() - clip.created > 48 * 3600000)
      return this.finish(run, "Duration limit reached");
    if (!this.hasSpace() || clip.bytes >= 254 * MB)
      return this.finish(run, "Storage limit reached");
    let s;
    try {
      if (this.device() !== p) return this.finish(run, "Printer changed");
      s = await p.read();
    } catch {}
    if (this.current !== run) return;
    if (!s) {
      if (++run.failures >= 6) return this.finish(run, "Printer disconnected");
      clip.status = "Reconnecting";
    } else if (
      run.waiting &&
      ["Ready", "Busy"].includes(s.state) &&
      Date.now() - clip.created < 90000
    ) {
      clip.status = "Waiting for print";
    } else if (
      !activeStates.includes(s.state) ||
      !s.name ||
      !same(clip.name, s.name)
    ) {
      return this.finish(
        run,
        s.state === "Cancelled"
          ? "Cancelled"
          : clip.frames
            ? "Finished"
            : "Job not detected",
      );
    } else {
      run.waiting = false;
      run.failures = 0;
      if (s.state === "Printing") {
        let frame;
        try {
          frame = await p.camera(true);
        } catch {}
        if (this.current !== run) return;
        if (frame) {
          const target = join(this.folder, clip.id, clip.frames + ".jpg");
          writeFileSync(target, frame, { mode: 0o600 });
          clip.frames++;
          clip.bytes += frame.length;
          clip.status = "Recording";
          this.save();
        } else clip.status = "Waiting for camera";
      } else clip.status = s.state;
    }
    if (this.current === run) this.schedule(run, this.interval);
  }
}
