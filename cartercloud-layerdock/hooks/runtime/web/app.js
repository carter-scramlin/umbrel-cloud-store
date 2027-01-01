"use strict";
const $ = (id) => document.getElementById(id),
  modal = $("modal");
const icon = (n) =>
  `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${icons[n] || ""}</svg>`;
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (x) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        x
      ],
  );
const button = (id, label, ic = "", cls = "", arg = "") =>
  `<button type="button" data-do="${id}" data-id="${esc(arg)}" class="${cls}" title="${esc(label || id)}" aria-label="${esc(label || id)}">${ic ? icon(ic) : ""}${esc(label)}</button>`;
const badge = (s, c = "") => `<span class="badge ${c}">${esc(s)}</span>`;
const brand = `<div class="brand"><svg viewBox="0 0 32 32" fill="none" stroke="#4bd7aa" stroke-width="3" stroke-linejoin="round"><path d="M2 9l14-7 14 7-14 7zM2 16l14 7 14-7M2 23l14 7 14-7"/></svg><span>Layerdock</span></div>`;
const date = (t) =>
  new Date(t * 1000).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const dur = (t) =>
  t > 0
    ? `${t >= 3600 ? Math.floor(t / 3600) + "h " : ""}${Math.floor((t % 3600) / 60)}m`
    : "—";
const fill = (p) =>
  `<div class="track"><b style="width:${100 * (p || 0)}%"></b></div>`;
const control = (name, type, value = "", attrs = "") =>
  `<input name="${name}" type="${type}" value="${esc(value)}" ${attrs}>`;
const field = (label, ...a) => `<label>${label}${control(...a)}</label>`;
const check = (label, name, yes, disabled = false) =>
  `<label class="row">${control(name, "checkbox", "1", (yes ? "checked " : "") + (disabled ? "disabled" : ""))} ${esc(label)}</label>`;
const select = (label, name, values, value) =>
  `<label>${label}<select name="${name}">${values.map(([k, v]) => `<option value="${esc(k)}" ${String(k) === String(value) ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></label>`;
const submit = (label, ic = "Check") =>
  `<button class="primary">${icon(ic)}${label}</button>`;
const nav = [
  ["Monitor", "LayoutDashboard"],
  ["Prepare", "Layers3"],
  ["Library", "Library"],
  ["Filament", "Disc3"],
  ["History", "History"],
];
const titles = {
  Monitor: "Home",
  Prepare: "Slice",
  Library: "Models",
  Filament: "Filament",
  History: "Jobs",
  Settings: "Settings",
};
let key = sessionStorage.getItem("owner") || "",
  guest = location.hash.startsWith("#watch=") ? location.hash.slice(7) : "",
  state,
  page = "Monitor",
  signature = "",
  busy = false,
  toastTimer,
  camURL,
  query = "",
  parts = [],
  manual = false,
  slicing = { layer: "0.20", infill: 15 },
  fileCache = new Map(),
  viewKey = "",
  watching = false;
if (guest) history.replaceState(null, "", location.pathname);
function toast(s) {
  clearTimeout(toastTimer);
  $("notice").textContent = s;
  toastTimer = setTimeout(() => ($("notice").textContent = ""), 4200);
}
async function api(path, method = "GET", body, format = "json") {
  let headers = { Authorization: "Bearer " + (guest || key) };
  if (body && !(body instanceof File) && !(body instanceof Blob)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const r = await fetch(guest ? "/guest" : "/api/" + path, {
    method,
    headers,
    body,
    signal: AbortSignal.timeout(90000),
  });
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    if (r.status === 401) {
      sessionStorage.removeItem("owner");
      key = "";
      login();
    }
    throw Error(
      typeof d.detail === "string"
        ? d.detail
        : "Check the fields and try again.",
    );
  }
  return r[format]();
}
const post = (path, body = {}) => api(path, "POST", body);
const form = (id, body, action) =>
  `<form id="${id}" class="stack">${body}<div class="err" role="alert"></div>${action ? submit(action) : ""}</form>`;
function login() {
  $("layout").innerHTML =
    `<div class="login"><div class="card">${brand}<h1>Open your studio</h1><p class="sub">Sign in with your Layerdock password.</p>${form("login", field("Password", "key", "password", "", 'required autofocus autocomplete="current-password"'), "Unlock studio")}<details class="block"><summary>First time here?</summary><p class="sub">Use the default app password shown in Umbrel or your standalone server’s owner key. Change it in Settings after signing in.</p></details></div></div>`;
}
function dialog(title, content) {
  modal.innerHTML = `<div class="spread"><h2>${esc(title)}</h2>${button("Close", "", "X", "flat")}</div>${content}`;
  if (!modal.open) modal.showModal();
}
function go(name) {
  page = name;
  signature = "";
  viewKey = "";
  window.showModels(null);
  render();
  scrollTo(0, 0);
}
function shell() {
  const d = state.printer;
  $("layout").innerHTML =
    `<aside>${brand}<nav>${nav.map(([n, i]) => `<button class="nav ${n === page ? "selected" : ""}" data-do="go" data-id="${n}" title="${titles[n]}" aria-label="${titles[n]}">${icon(i)}<span>${titles[n]}</span></button>`).join("")}</nav><div class="machine"><div class="row">${icon("Printer")}<div><b>FlashForge AD5X</b><br><small>${d.mode === "demo" ? "Demo workspace" : d.mode === "live" ? "Connected via LAN" : "Offline"}</small></div></div></div></aside>
 <main><header class="spread"><div><h1>${titles[page]}</h1></div><div class="group">${d.mode === "demo" && page === "Monitor" ? button("connect", "Connect AD5X", "Wifi", "") : ""}${button("alerts", "", "Bell", "round")}<button class="round" data-do="go" data-id="Settings" title="Settings" aria-label="Settings">${icon("Settings")}</button></div></header><div class="page" id="page"></div></main>`;
}
function slots() {
  const d = state.printer;
  const phase = {
    1: "Loading filament…",
    2: "Unloading filament…",
    3: "Stopping…",
  }[d.ifsAction];
  return `<div class="card"><div class="spread"><h2>Filament station</h2>${phase ? badge(phase) : ""}${page === "Monitor" ? button("go", "Manage", "ArrowUpRight", "link", "Filament") : badge("IFS · " + d.slots.filter((s) => s.loaded).length + " / 4 loaded")}</div>${
    d.slots.length
      ? `<div class="slots">${d.slots
          .map((s) => {
            const active = d.activeSlot === s.slot && s.loaded,
              bin = state.spools.find(
                (b) =>
                  b.slot === s.slot &&
                  b.material === s.material &&
                  b.color === s.color,
              );
            const color =
              /^#[0-9A-F]{6}$/.test(s.color) && s.loaded ? s.color : "#87949c";
            if (page === "Monitor")
              return `<div class="miniSlot ${active ? "inUse" : ""}"><span class="swatch" style="--swatch:${color}"></span><b>${s.slot} · ${s.loaded ? esc(s.material || "?") : "Empty"}</b>${active ? "<small>In use</small>" : bin?.grams != null ? `<small>${bin.estimated ? "≈ " : ""}${bin.grams} g</small>` : ""}${stationButton(s, active)}</div>`;
            return `<div class="slot ${active ? "active" : ""}"><div class="spread"><span class="num">${s.slot}</span>${active ? badge("In use") : `<small>${s.loaded ? "Loaded" : "Empty"}</small>`}</div>${spool(color, s.slot)}<div class="spread"><b><i class="color" style="--swatch:${color}"></i>${s.loaded ? esc(s.material || "Unknown") : "Empty"}</b><small>${bin?.grams != null ? (bin.estimated ? "≈ " : "") + bin.grams + " g" : s.loaded ? esc(s.color) : "—"}</small></div>${stationButton(s, active)}${page === "Filament" && s.loaded ? button("weight", bin ? "Edit spool" : "Set weight", "Pencil", "link", s.slot) : ""}</div>`;
          })
          .join("")}</div>`
      : '<p class="empty">No current IFS report.</p>'
  }</div>`;
}
function stats(d) {
  const p = d.printProgress;
  return `<div class="spread"><div class="big">${p == null ? "—" : Math.round(p * 100) + "%"}</div><span class="row sub">${icon("Clock3")}${dur(d.estimatedTime)} left</span></div>${fill(p)}<div class="spread sub"><span>Layer ${d.printLayer ?? "—"} / ${d.targetPrintLayer ?? "—"}</span><span>${esc(d.status || "Unknown")}</span></div>`;
}
function monitor() {
  return `<div class="two"><div class="view" id="monitorView"></div><div class="card progress" id="metrics">${metrics()}</div></div><div id="station">${slots()}</div><div id="queue">${queueCard()}</div>`;
}
function temperature(value, target = false) {
  if (!Number.isFinite(value)) return "—";
  const reading = (Math.abs(value) < 0.05 ? 0 : value).toFixed(1);
  return (target ? reading.replace(/\.0$/, "") : reading) + "°C";
}
function metrics() {
  const d = state.printer,
    demo = d.mode === "demo",
    live = d.mode === "live",
    paused = ["paused", "pause"].includes(d.status);
  const metric = (ic, label, current, target) =>
    `<div class="metric">${icon(ic)}<div><small>${label}</small><b>${temperature(current)}</b><small>Target ${temperature(target, true)}</small></div></div>`;
  const finished = [
    "completed",
    "complete",
    "finished",
    "finish",
    "done",
    "cancel",
    "canceled",
    "cancelled",
  ].includes(d.status);
  const active = state.active || (demo && d.printFileName);
  const latest = state.jobs[0];
  const ready =
    live &&
    !active &&
    !parts.length &&
    d.status === "idle" &&
    latest?.state === "ready" &&
    latest.printer !== "demo";
  const heading = ready
    ? latest.name
    : active
      ? d.printFileName || d.status
      : !live && !demo
        ? d.reason || "Printer offline"
        : finished
          ? "Print ended"
          : d.status === "idle" || demo
            ? "Ready to print"
            : d.status || "Waiting for printer";
  return `<div><div class="spread"><b>FlashForge AD5X</b>${badge(demo ? "Sample data" : live ? "LAN connected" : "Offline", demo ? "warn" : live ? "good" : "bad")}</div><h2>${esc(heading)}</h2></div>${active ? `<div>${stats(d)}</div>` : ""}<div class="metrics">${metric("Thermometer", "Nozzle", d.rightTemp, d.rightTargetTemp)}${metric("Heater", "Print bed", d.platTemp, d.platTargetTemp)}</div>
 <div class="group">${ready ? jobActions(latest) + button("go", "Jobs", "History", "", "History") : demo && !parts.length ? button("sample", "Try sample", "Box", "primary grow") + button("go", "Slice", "Layers3", "", "Prepare") : !live && !demo ? button("go", "Connection settings", "Settings", "", "Settings") : live && !state.policy.controls && (state.active || finished) ? button("go", "Unlock controls", "ShieldCheck", "grow", "Settings") : live && state.active ? button("action", paused ? "Resume" : "Pause", paused ? "Play" : "Pause", "primary grow", paused ? "continue" : "pause") + button("action", "Cancel", "Square", "danger", "cancel") : finished ? button("clear", "Clear printer screen", "Check", "primary grow") : button("go", parts.length ? "Continue plate" : "Prepare a print", "Layers3", "primary grow", "Prepare") + button("go", "Models", "Library", "", "Library")}${live && state.active ? button("share", "", "Share2", "round") : ""}</div>`;
}
function renderView() {
  const demo = state.printer.mode === "demo";
  const sig = JSON.stringify([
    demo,
    state.camera.online,
    state.camera.configured,
    state.printer.slots,
  ]);
  if (viewKey === sig) return;
  viewKey = sig;
  const container = $("monitorView");
  const view = state.camera.online
    ? '<img class="feed" id="feed" alt="AD5X live camera">'
    : demo
      ? '<div class="scene" id="scene"></div>'
      : `<div class="scene machineArt"><svg viewBox="0 0 430 270" aria-hidden="true">
 <defs><linearGradient id="case"><stop stop-color="#45505c"/><stop offset="1" stop-color="#202b35"/></linearGradient><linearGradient id="glass" x2=".8" y2="1"><stop stop-color="#233543"/><stop offset="1" stop-color="#10191f"/></linearGradient><linearGradient id="bed" x2=".15" y2="1"><stop stop-color="#bccac9"/><stop offset="1" stop-color="#7f9192"/></linearGradient></defs>
 <ellipse cx="219" cy="238" rx="142" ry="13" fill="#254447" opacity=".12"/>
 <path fill="#75828b" d="M94 38l60-23h163l-48 23z"/><path fill="#1b232d" d="M269 38l48-23v189l-48 33z"/>
 <rect x="94" y="37" width="176" height="200" rx="5" fill="url(#case)"/><rect x="105" y="61" width="154" height="156" rx="4" fill="url(#glass)"/>
 <path d="M117 74v130m130-130v130" stroke="#607584" stroke-width="4"/><path d="M110 90h144" stroke="#899a9c" stroke-width="7"/>
 <path d="M112 191l21-23h100l20 23v6H112z" fill="#506372"/><path d="M112 191l21-23h100l20 23z" fill="url(#bed)"/>
 <path d="M150 90Q152 47 207 69" stroke="#81969d" stroke-width="4" fill="none"/><rect x="141" y="78" width="37" height="43" rx="4" fill="#657582"/><rect x="141" y="80" width="34" height="40" rx="3" fill="#323e49"/><circle cx="158" cy="100" r="10" fill="#121c25" stroke="#80929b" stroke-width="2"/><path d="M155 121h8l-4 7z" fill="#dda967"/>
 <path d="M115 64h60l-68 105v-92zM190 64h20L108 215v-23z" fill="white" opacity=".045"/>
 <rect x="214" y="42" width="43" height="26" rx="3" fill="#101c26"/><rect x="218" y="46" width="35" height="18" rx="2" fill="#245556"/><path d="M223 52h22m-22 5h13" stroke="#6bdeb6" stroke-width="2"/>
 <g transform="matrix(.95 -.51 0 1 281 93)">${state.printer.slots.map((slot, i) => `<g transform="translate(${(i % 2) * 35} ${Math.floor(i / 2) * 70})"><rect width="29" height="58" rx="8" fill="#202932"/><rect x="4" y="4" width="21" height="50" rx="5" fill="${slot.loaded && /^#[0-9a-f]{6}$/i.test(slot.color) ? slot.color : "#657582"}"/><path d="M4 16h21" stroke="#fff" opacity=".32" stroke-width="9"/></g>`).join("")}</g></svg></div>`;
  container.classList.toggle("illustration", !state.camera.online && !demo);
  container.innerHTML =
    view +
    `<div class="overlay">${icon(state.camera.online ? "Camera" : "Box")} ${state.camera.online ? "Live camera" : demo ? "3D preview" : "AD5X"}</div><div class="overlay bottom" id="vision"></div>`;
  if ($("scene"))
    showModels($("scene"), [
      {
        data: fetch("/Helix.stl").then((r) => r.arrayBuffer()),
        color: "#F77939",
      },
    ]);
}
async function cameraTick() {
  if ($("feed") && !watching) {
    watching = true;
    try {
      const data = await api("frame", "GET", null, "blob");
      if ($("feed")) {
        const old = camURL;
        camURL = URL.createObjectURL(data);
        $("feed").src = camURL;
        if (old) URL.revokeObjectURL(old);
      }
    } catch {
    } finally {
      watching = false;
    }
  }
}
function engineLabel() {
  if (!state.umbrelSlicer) return "";
  const ready = state.slicerStatus === "Connected";
  return `<div class="engineLine"><b>PancakeSlicer on Umbrel</b>${ready ? badge("Connected", "good") : `<small>${esc(state.slicerStatus)}</small>`}</div>`;
}
function jobStatus(j) {
  if (j.state !== "slicing") return j.state;
  return (
    (j.sliceStage || "slicing") +
    (j.slicePercent ? " · " + j.slicePercent + "%" : "")
  );
}
function jobActions(j) {
  if (j.state === "failed" && j.parts?.length)
    return button("retry", "Review & retry", "Layers3", "", j.id);
  if (!["ready", "stored"].includes(j.state) || j.printer === "demo") return "";
  return button(
    "dispatch",
    j.state === "ready" ? "Send to printer" : "Print stored file",
    "Printer",
    "primary",
    j.id,
  );
}
function stationButton(s, active) {
  const d = state.printer;
  if (
    !s.loaded ||
    d.mode !== "live" ||
    !state.policy.controls ||
    state.active ||
    !d.ifsIdle ||
    d.status !== "idle" ||
    (d.errorCode && d.errorCode !== "0")
  )
    return "";
  if (!active && d.activeSlot !== 0) return "";
  return button(
    active ? "unload" : "load",
    active ? "Unload" : "Load",
    "",
    "feedButton",
    s.slot,
  );
}
async function maintenance(action, slot) {
  const d = state.printer,
    identity = state.identity;
  const message =
    action === "clear"
      ? "Have you removed the print and cleared the build plate? This dismisses the printer’s finished screen."
      : action === "load"
        ? "Load IFS slot " +
          slot +
          " into the nozzle? Keep clear of the hot end."
        : "Unload the active filament to slot " +
          slot +
          "? Preheat for this material at the printer first.";
  if (!confirm(message)) return;
  await post("action", {
    action,
    slot: Number(slot) || 0,
    identity,
    confirmed: true,
    requestId: requestId(),
  });
  toast("Request sent. Check the printer for confirmation.");
  await refresh(true);
}
function requestId() {
  return Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-");
}
function sendDialog(j) {
  const d = state.printer,
    stored = j.state === "stored";
  if (!state.dispatch || !state.policy.controls) {
    dialog(
      "Enable supervised printing",
      `<div class="stack">${!state.dispatch ? "<p>In Umbrel, open Layerdock’s app settings and set ENABLE_DISPATCH to 1. Change this only while idle.</p>" : ""}${!state.policy.controls ? "<p>In Layerdock Settings, turn on supervised printer controls and save.</p>" + button("unlockHelp", "Open settings", "Settings", "primary") : ""}<small>Check your nozzle, materials and G-code before printing.</small></div>`,
    );
    return;
  }
  if (d.mode !== "live" || state.active || !d.ifsIdle || d.status !== "idle")
    return toast(
      "Wait for an idle AD5X and IFS. Clear any finished print first.",
    );
  const stem =
    j.name
      .replace(/\.(stl|3mf|obj).*$/i, "")
      .replace(/[^A-Za-z0-9 _-]/g, "_")
      .replace(/^[^A-Za-z0-9]+/, "")
      .slice(0, 40)
      .trim() || "Layerdock";
  const used = new Set();
  const tools = j.slots
    .map((tool, i) => {
      const compatible = d.slots.filter(
        (s) => s.loaded && s.color && s.material === tool.material,
      );
      const old = j.assigned?.[i] || tool;
      const preferred =
        compatible.find(
          (s) =>
            s.slot === old.slot && s.color === old.color && !used.has(s.slot),
        ) ||
        compatible.find((s) => s.color === tool.color && !used.has(s.slot));
      if (preferred) used.add(preferred.slot);
      return `<fieldset class="tool"><legend><i class="color" style="--swatch:${tool.color}"></i>T${i} · ${esc(tool.material)} <small>Choose a slot</small></legend>
      <div class="slotPick">${d.slots
        .map((s) => {
          const valid = compatible.includes(s);
          return `<label><input type="radio" name="tool${i}" value="${s.slot}" ${valid ? "" : "disabled"} ${preferred === s ? "checked" : ""}><span><i class="color" style="--swatch:${s.loaded && s.color ? s.color : "#e5eaf1"}"></i>Slot ${s.slot}<small>${s.loaded ? esc(s.material) : "Empty"}</small></span></label>`;
        })
        .join("")}</div></fieldset>`;
    })
    .join("");
  dialog(
    "Send to AD5X",
    `<form id="sendJob" class="stack" data-id="${esc(j.id)}" data-identity="${esc(state.identity)}">
    ${stored ? `<b>${esc(j.remote)}</b>` : field("File name", "filename", "text", stem, 'required maxlength="40" autocomplete="off"')}
    <small>${stored ? "Already uploaded" : "A unique ID and .gcode are added automatically"} · ${esc(j.eta)}</small>
    <div class="sendChoices">${check("Level bed before printing", "level", j.leveling ?? true)}${check("Printer timelapse", "timelapse", !!j.timelapse)}${check("Open Monitor after sending", "monitor", true)}</div>
    <div class="spread">${check("Use IFS", "useIFS", j.assigned?.length !== 0, j.slots.length > 1)}<small>${d.slots.filter((s) => s.loaded).length} of 4 loaded</small></div>
    <div id="toolPicks">${tools}</div><p class="muted issue" id="manualFeed" hidden>Unload the IFS and fit an external ${esc(j.slots[0].material)} spool before printing.</p>
    <div class="err" role="alert"></div>
    <div class="group sendActions">${button("Close", "Cancel", "", "flat")}${stored ? "" : button("sendNow", "Upload", "", "", "upload")}${button("sendNow", stored ? "Start print" : "Upload and Print", "Printer", "primary", stored ? "start" : "upload_print")}</div></form>`,
  );
  const f = $("sendJob");
  const toggle = () => {
    $("toolPicks").hidden = !f.elements.useIFS.checked;
    $("manualFeed").hidden = f.elements.useIFS.checked;
  };
  f.elements.useIFS.onchange = toggle;
  toggle();
  f.onsubmit = (e) => {
    e.preventDefault();
    e.stopPropagation();
  };
}
async function sendNow(action) {
  const f = $("sendJob"),
    j = state.jobs.find((j) => j.id === f.dataset.id);
  const error = f.querySelector(".err");
  if (!f.reportValidity()) return;
  const useIFS = f.elements.useIFS.checked,
    slots = useIFS
      ? j.slots.map((_, i) => Number(f.elements["tool" + i].value))
      : [];
  if (slots.includes(0) || new Set(slots).size !== slots.length) {
    error.textContent = "Choose a different compatible slot for each tool.";
    return;
  }
  const filename = f.elements.filename?.value.trim() || "";
  if (
    action !== "start" &&
    !/^[a-zA-Z0-9][a-zA-Z0-9 _-]{0,39}$/.test(filename)
  ) {
    error.textContent =
      "Start with a letter or number. Use letters, numbers, spaces, dashes or underscores.";
    return;
  }
  if (
    action !== "upload" &&
    !confirm(
      "Start a physical print? Confirm the bed is clear, the 0.4 mm nozzle and filament are correct, and you reviewed the G-code.",
    )
  )
    return;
  f.querySelectorAll("button").forEach((b) => (b.disabled = true));
  error.textContent = "";
  const monitor = f.elements.monitor.checked;
  try {
    await post("action", {
      action,
      job: j.id,
      identity: f.dataset.identity,
      requestId: requestId(),
      confirmed: true,
      filename,
      slots,
      useIFS,
      leveling: f.elements.level.checked,
      timelapse: f.elements.timelapse.checked,
    });
  } catch (ex) {
    error.textContent = ex.message;
    f.querySelectorAll("button").forEach((b) => (b.disabled = false));
    return;
  }
  modal.close();
  await refresh(true);
  if (monitor) go("Monitor");
  toast(
    action === "upload"
      ? "File uploaded. Printer has not started."
      : "Start requested. Check the printer.",
  );
}

function queueCard(all = false) {
  const jobs = state.jobs.filter(
    (j) =>
      all ||
      (!["completed", "cancelled"].includes(j.state) &&
        !(j.state === "failed" && sessionStorage.getItem("dismissed:" + j.id))),
  );
  if (!all && !jobs.length) return "";
  const visible = all ? jobs : jobs.slice(0, page === "Prepare" ? 1 : 3);
  return `<section class="card"><div class="spread"><h2>${all ? "Job history" : "Print queue"} · ${jobs.length}</h2>${!all && jobs.some((j) => j.state === "failed") ? button("hideFailed", "Hide failed jobs", "X", "link") : !all ? button("go", "All jobs", "ArrowUpRight", "link", "History") : ""}</div><div class="block">${
    visible
      .map((j) => {
        const ready = j.state === "ready",
          removable = [
            "queued",
            "completed",
            "ready",
            "failed",
            "cancelled",
            "unknown",
          ].includes(j.state);
        return `<div class="entry"><span class="thumb">${icon(j.source ? "Printer" : "Layers3")}</span><div class="grow"><b>${esc(j.name)}</b><br><small>${date(j.created || j.started)} ${j.printer === "demo" ? "· Sample slots" : ""} ${j.eta ? "· " + esc(j.eta) + " · " + j.grams.reduce((a, b) => a + b, 0).toFixed(1) + " g" : ""}</small>${j.reason ? `<div class="err">${esc(j.reason)}</div>` : ""}<div class="sub">${(j.assigned ?? j.slots ?? []).map((s, i) => `<i class="color" style="--swatch:${s.color}"></i>T${i} → ${s.slot} ${j.grams ? j.grams[i] + "g" : ""}`).join(" &nbsp; ")}</div></div>${badge(jobStatus(j), ready || j.state === "completed" ? "good" : j.state === "failed" ? "bad" : "")}<div class="group">${j.hash ? button("file", "G-code", "Download", "", j.id) : ""}${j.video ? button("video", "MP4", "Download", "", j.id) : ""}${jobActions(j)}${removable ? button("deleteJob", "", "Trash2", "flat", j.id) : ""}</div></div>`;
      })
      .join("") ||
    '<div class="empty">No jobs yet. Add a model to prepare your first plate.</div>'
  }</div></section>`;
}
function eventLog() {
  return `<section class="card"><h2>Activity</h2><div class="block" id="log">${state.events.map((e) => `<div class="entry"><span class="grow">${esc(e.message)}</span><small>${date(e.at)}</small></div>`).join("") || "<p>No activity yet.</p>"}</div></section>`;
}
function filament() {
  return (
    slots() +
    `<div class="card"><div class="spread"><h2>Spools on hand</h2>${button("spool", "Add spool", "Plus", "primary")}</div><p class="sub">Remaining grams are entered manually. A confirmed completed job deducts its slicer estimate for linked spools.</p>${state.spools.map((b) => `<div class="entry"><i class="color" style="--swatch:${b.color}"></i><div class="grow"><b>${esc(b.material)}</b> · ${b.color}<br><small>${b.grams ?? "Unknown"} g ${b.estimated ? "estimated" : ""}</small></div>${badge(b.slot ? "Linked to slot " + b.slot : "On hand", "grey")}${button("spool", "Edit", "Pencil", "", b.id)}${button("delSpool", "", "Trash2", "flat", b.id)}</div>`).join("") || '<div class="empty">No spools saved.</div>'}</div>`
  );
}
function editSpool(id, slot) {
  const s = state.printer.slots.find((t) => t.slot === +slot);
  const b =
    state.spools.find((t) =>
      slot
        ? t.slot === +slot && t.color === s.color && t.material === s.material
        : t.id === id,
    ) ||
    s ||
    {};
  dialog(
    "Filament spool",
    form(
      "spool",
      control("id", "hidden", b.id) +
        field(
          "Material",
          "material",
          "text",
          b.material || "PLA",
          "required maxlength=24",
        ) +
        field("Color", "color", "color", b.color || "#68c8a3") +
        field("Remaining grams", "grams", "number", b.grams, "min=0 step=0.1") +
        select(
          "Location",
          "slot",
          [
            [0, "On hand"],
            ...state.printer.slots
              .filter((t) => t.loaded)
              .map((t) => [
                t.slot,
                "Slot " + t.slot + " · " + t.material + " " + t.color,
              ]),
          ],
          b.slot || 0,
        ) +
        "<small>Linking changes inventory only. Match the filament on the printer first.</small>",
      "Save spool",
    ),
  );
}

function library() {
  return `<section class="card"><div class="spread"><h2>My models</h2><div class="group">${button("source", "Import link", "Link2")}${button("picker", "Upload model", "Upload", "primary")}</div></div>
 <div class="block">${control("search", "search", query, 'id="search" maxlength="150" placeholder="Find a model, collection or saved file"')}</div><div class="spread block"><small>Find more models on</small><div class="group" id="providers"></div></div><div id="libraryRows" class="block"></div></section><section class="card block"><div class="spread"><h2>Discover models</h2><small id="matchCount"></small></div><div class="group block">${["Gridfinity", "NASA", "Robotics", "Voron"].map((x) => button("topic", x, "", "", x)).join("")}</div><div id="discover" class="block"></div></section>`;
}
let searchTimer,
  searchSeq = 0,
  found = [];
async function discover(start = 0) {
  const seq = ++searchSeq;
  try {
    const r = await api(
      "discover?q=" + encodeURIComponent(query) + "&start=" + start,
    );
    if (seq !== searchSeq || !$("discover")) return;
    found = r.items;
    $("matchCount").textContent = r.total + " available";
    $("discover").innerHTML =
      '<div class="results">' +
      (found
        .map(
          (m) =>
            `<div class="result"><small>${esc(m.collection)} · ${(m.bytes / 1048576).toFixed(2)} MB</small><b>${esc(m.name)}</b><a href="${esc(m.source)}" target="_blank" rel="noreferrer">Source · ${esc(m.license)}</a><div class="group">${button("inspect", "Preview", "Box", "", m.id)}${button("collect", "Save", "Download", "primary", m.id)}</div></div>`,
        )
        .join("") ||
        "<p>No matches in the directory. Try another keyword.</p>") +
      '</div><div class="group block">' +
      (start ? button("more", "Previous", "", "", start - 12) : "") +
      (start + 12 < r.total ? button("more", "Next", "", "", start + 12) : "") +
      "</div>";
  } catch (e) {
    if ($("discover")) $("discover").textContent = e.message;
  }
}
function filter() {
  clearTimeout(searchTimer);
  searchSeq++;
  searchTimer = setTimeout(() => discover(), 240);
  const q = encodeURIComponent(query);
  $("providers").innerHTML =
    `<a class="btn" href="https://www.printables.com/search/models?q=${q}" target="_blank" rel="noreferrer">Printables ${icon("ExternalLink")}</a><a class="btn" href="https://makerworld.com/en/search/models?keyword=${q}" target="_blank" rel="noreferrer">MakerWorld ${icon("ExternalLink")}</a>`;
  $("libraryRows").innerHTML =
    [
      ...state.models,
      { name: "Helix · Desk planter", id: "sample", size: [66, 66, 84] },
    ]
      .filter((m) =>
        (m.name + " " + (m.source || ""))
          .toLowerCase()
          .includes(query.toLowerCase()),
      )
      .map(
        (m) =>
          `<div class="entry"><span class="thumb">${icon(m.bookmark ? "Bookmark" : "FileBox")}</span><div class="grow"><b>${esc(m.name)}</b><br><small>${m.size ? m.size.join(" × ") + " mm" : "Saved link"}${m.source ? " · " + esc(new URL(m.source).hostname) : ""}</small></div><div class="group">${m.bookmark ? `<a class="btn" href="${esc(m.source)}" target="_blank" rel="noreferrer">Open</a>` + button("source", "Import", "Link2", "", m.id) : button("preview", "Preview", "Box", "", m.id) + button(m.id === "sample" ? "sample" : "prepare", parts.length ? "Add to plate" : "Slice", "Plus", "primary", m.id)}${m.id === "sample" ? "" : button("delModel", "", "Trash2", "flat", m.id)}</div></div>`,
      )
      .join("") ||
    "<p>No local matches. Try a source above or upload a file.</p>";
}
function model(id) {
  return state.models.find((m) => m.id === id);
}
function geometry(id) {
  if (id === "sample") return fetch("/Helix.stl").then((r) => r.arrayBuffer());
  if (!fileCache.has(id)) {
    if (fileCache.size >= 5) fileCache.clear();
    fileCache.set(id, api("model/" + id, "GET", null, "arrayBuffer"));
  }
  return fileCache.get(id);
}
function addPart(id) {
  if (parts.length >= 8) return toast("Maximum 8 parts");
  const d = state.printer,
    first = d.slots.find((s) => s.slot === parts[0]?.slot);
  const available = d.slots.filter(
    (s) => eligible(s) && (!eligible(first) || s.material === first.material),
  );
  const choice =
    (!parts.length && available.find((s) => s.slot === d.activeSlot)) ||
    available.find((s) => !parts.some((p) => p.slot === s.slot)) ||
    available[0];
  const part = { id, slot: choice?.slot || 0, x: 110, y: 110 };
  if (!parts.length) manual = false;
  if (manual && !placeNext(part))
    return toast("No space found. Try Auto arrange before adding the model.");
  parts.push(part);
  if (!manual && !arrange())
    toast("Adjust part positions or remove a part to fit the plate.");
  go("Prepare");
}
function fits(p, others) {
  const [w, h, z] = model(p.id).size;
  if (
    p.x < w / 2 + 2 ||
    p.x > 218 - w / 2 ||
    p.y < h / 2 + 2 ||
    p.y > 218 - h / 2 ||
    z > 220
  )
    return false;
  return others.every((q) => {
    const [qw, qh] = model(q.id).size;
    return (
      Math.abs(p.x - q.x) >= (w + qw) / 2 + 1 ||
      Math.abs(p.y - q.y) >= (h + qh) / 2 + 1
    );
  });
}
function placeNext(p) {
  const edges = (axis, k) => {
    const half = model(p.id).size[k] / 2;
    return [
      110,
      2.1 + half,
      217.9 - half,
      ...parts.flatMap((q) => {
        const distance = model(q.id).size[k] / 2 + half + 1.1;
        return [q[axis] + distance, q[axis] - distance];
      }),
    ];
  };
  for (const x of edges("x", 0))
    for (const y of edges("y", 1)) {
      p.x = +x.toFixed(1);
      p.y = +y.toFixed(1);
      if (fits(p, parts)) return true;
    }
  return false;
}
function eligible(s) {
  return (
    s?.loaded &&
    /^#[a-f0-9]{6}$/i.test(s.color) &&
    ["PLA", "PETG", "ABS", "ASA"].includes(s.material)
  );
}
// At most eight parts. Try every row break and center the most compact fit.
function arrange() {
  let best = Infinity,
    layout;
  const size = (p) => model(p.id).size;
  for (let mask = 0; mask < 1 << (parts.length - 1); mask++) {
    const rows = [];
    for (const [i, p] of parts.entries()) {
      if (!i || mask & (1 << (i - 1))) rows.push({ w: 0, h: 0, items: [] });
      const row = rows.at(-1);
      row.w += size(p)[0] + (row.items.length ? 4 : 0);
      row.h = Math.max(row.h, size(p)[1]);
      row.items.push(p);
    }
    const width = Math.max(...rows.map((r) => r.w)),
      height = rows.reduce((n, r) => n + r.h + 4, -4);
    const score = Math.max(width, height);
    if (score > 216 || score >= best) continue;
    best = score;
    layout = { height, rows };
  }
  if (!layout) return false;
  manual = false;
  let y = (220 - layout.height) / 2;
  for (const r of layout.rows) {
    let x = (220 - r.w) / 2;
    for (const p of r.items) {
      p.x = +(x + size(p)[0] / 2).toFixed(1);
      p.y = +(y + r.h / 2).toFixed(1);
      x += size(p)[0] + 4;
    }
    y += r.h + 4;
  }
  return true;
}
const extra = [
  [
    "pattern",
    "Infill pattern",
    [
      "gyroid",
      "grid",
      "rectilinear",
      "honeycomb",
      "cubic",
      "adaptivecubic",
      "crosshatch",
    ],
  ],
  ["seam", "Seam", ["aligned", "nearest", "back", "random"]],
  ["walls", "Wall loops", 3, 1, 10],
  ["outerSpeed", "Outer wall (mm/s)", 80, 20, 150],
  ["top", "Top layers", 5, 0, 15],
  ["bottom", "Bottom layers", 4, 1, 15],
  ["brim", "Brim width (mm)", 0, 0, 12],
  ["supportStyle", "Support style", ["normal(auto)", "tree(auto)"]],
];
function advanced() {
  return extra
    .map(([k, title, v, min, max]) =>
      Array.isArray(v)
        ? select(
            title,
            k,
            v.map((x) => [
              x,
              x.replace("(auto)", "").replace(/^./, (c) => c.toUpperCase()),
            ]),
            slicing[k] || v[0],
          )
        : field(
            title,
            k,
            "number",
            slicing[k] ?? v,
            `required min="${min}" max="${max}"`,
          ),
    )
    .join("");
}
function prepare() {
  const recent = state.models.filter((m) => m.size).slice(0, 4);
  const queue = '<div id="queue">' + queueCard() + "</div>";
  const engine = '<div id="slicerLink">' + engineLabel() + "</div>";
  if (!parts.length)
    return (
      queue +
      `<div class="two half"><section class="card choose">${icon("Layers3")}<h2>Choose a model</h2><small>STL, OBJ or 3MF · FlashForge AD5X</small>${button("picker", "Import file", "Upload", "primary")}${button("go", "Browse models", "Library", "", "Library")}</section><section class="card"><h2>Recent models</h2><div class="block">${recent.map((m) => `<button class="recent" data-do="prepare" data-id="${esc(m.id)}">${icon("FileBox")}<span class="grow">${esc(m.name)}<small>${m.size.join(" × ")} mm</small></span>${icon("Plus")}</button>`).join("")}${button("sample", "Try the Helix planter", "Box", "link")}</div></section></div>${engine}`
    );
  const slots = state.printer.slots;
  const sample = state.printer.mode === "demo";
  const cards = parts
    .map(
      (p, i) =>
        `<div class="part"><div class="spread"><b>${esc(model(p.id)?.name)}</b><button type="button" class="flat" data-do="removePart" data-id="${i}" aria-label="Remove part ${i + 1}">${icon("X")}</button></div><fieldset class="tool"><legend>${sample ? "Sample filament" : "Filament"}</legend><div class="slotPick">${slots.map((s) => `<label>${control("slot" + i, "radio", s.slot, !eligible(s) ? "disabled" : "required" + (p.slot === s.slot ? " checked" : ""))}<span><i class="color" style="--swatch:${eligible(s) ? s.color : "#cad3d5"}"></i>Slot ${s.slot}<small>${esc(s.loaded ? s.material : "Empty")}</small></span></label>`).join("")}</div></fieldset></div>`,
    )
    .join("");
  const quality = `<fieldset class="tool"><legend>Quality</legend><div class="slotPick quality">${[
    ["Draft", "0.24"],
    ["Standard", "0.20"],
    ["Fine", "0.16"],
  ]
    .map(
      ([name, v]) =>
        `<label>${control("layer", "radio", v, slicing.layer === v ? "checked" : "required")}<span>${name}<small>${v} mm</small></span></label>`,
    )
    .join("")}</div></fieldset>`;
  const positions = parts
    .map(
      (p, i) =>
        `<b>${esc(model(p.id)?.name)}</b><div class="fields">${["x", "y"].map((k) => field(k.toUpperCase() + " (mm)", k + i, "number", p[k], 'step="0.1" min="0" max="220" required')).join("")}</div>`,
    )
    .join("");
  return `<div class="two workspace"><div><div class="view large"><div id="scene" class="scene"></div><div class="overlay">${icon("Box")}AD5X · 220 × 220 mm</div><div class="overlay bottom">Drag to orbit</div></div><div class="spread plateTools">${button("go", "Add model", "Plus", "link", "Library")}${button("arrange", "Auto arrange", "LayoutDashboard", "link")}</div>${engine}</div>
 <section class="card">${form(
   "plate",
   cards +
     quality +
     check("Generate supports", "supports", slicing.supports) +
     `<details class="advanced"><summary>Advanced settings</summary><div class="stack block"><div class="fields">${field("Infill (%)", "infill", "number", slicing.infill, "required min=0 max=100")}${advanced()}</div>${check("Support on build plate only", "buildPlateOnly", slicing.buildPlateOnly ?? true)}${state.bridge ? check("Use external PancakeSlicer", "external", slicing.external) : ""}<h3>Part positions</h3>${positions}<small>Check purge tower clearance and toolpaths in the exported G-code.</small></div></details>
 ${sample ? "<small>Connect your AD5X and slice again to print.</small>" : ""}
 <div id="slotHint" role="status"></div>`,
   "Slice plate",
 )}</section></div>`;
}
function checkSlots() {
  const selection = parts.map((p) =>
    state.printer.slots.find((s) => s.slot === p.slot),
  );
  const warning =
    state.printer.mode === "offline"
      ? "Waiting for your printer to reconnect."
      : selection.some((s) => !eligible(s))
        ? "Select a loaded PLA, PETG, ABS or ASA slot for each part."
        : selection.some((s) => s.material !== selection[0].material)
          ? "Use the same material for all parts."
          : parts.some((p, i) => !fits(p, parts.slice(0, i)))
            ? "Check plate bounds and leave at least 1 mm between parts. Try Auto arrange."
            : "";
  $("slotHint").textContent = warning;
  $("plate").querySelector(".primary").disabled = !!warning;
  return !warning;
}
function plateView() {
  if (!$("plate")) return;
  checkSlots();
  const all = parts.map((p) => ({
    ...p,
    color:
      state.printer.slots.find((s) => s.slot === p.slot)?.color || "#f78442",
    data: geometry(p.id),
  }));
  showModels($("scene"), all, true);
}
function settings() {
  const d = state.printer,
    p = state.policy;
  return `<div class="two half"><div class="stack"><div class="card"><h2>Printer</h2><p class="sub">FlashForge AD5X · ${esc(d.firmwareVersion || "Unknown")} · ${d.mode}</p>${d.mode === "demo" ? button("connect", "Pair printer", "Wifi", "primary") : button("disconnect", "Disconnect", "Unplug", "danger")}</div>
 <details class="card"><summary>Camera</summary><p class="sub">Private LAN JPEG or MJPEG feed. ${state.camera.configured ? "A camera is configured." : "No camera configured."}</p>${form("camera", field("Camera IPv4 address", "ip", "text", "", 'required placeholder="192.168.1.20"') + field("Port", "port", "number", 8080, "min=1 max=65535") + field("Path", "path", "text", "/?action=stream"), "Connect camera")}${state.camera.configured ? button("checkVision", "Test detection", "Camera") + button("clearCam", "Remove camera", "X", "flat") : ""}</details>
 <div class="card"><h2>Layerdock for Android</h2><p class="sub">Install the signed Android 8+ app, then pair over private HTTPS or Tailscale.</p><div class="group">${button("apk", "Download APK · 0.6.0", "Download", "primary")}${button("phone", "Pair phone", "Plus")}</div></div><div class="card"><h2>Sign-in</h2>${button("password", "Change password", "ShieldCheck")}${button("logout", "Lock studio", "ShieldCheck")}</div></div>
 <div class="stack"><div class="card"><h2>Monitoring & safety</h2>${form(
   "settings",
   check("Enable supervised printer controls", "controls", p.controls) +
     check("Capture timelapses", "record", p.record) +
     check("Local failure detection", "vision", p.vision) +
     '<div class="muted issue">Vision is experimental. Verify detection on your camera before enabling automation. A network pause is not a thermal safety interlock.</div>' +
     check("Pause on repeated AI alerts", "pause", p.pause, !state.automation) +
     check(
       "Pause on thermal anomalies",
       "thermal",
       p.thermal,
       !state.automation,
     ) +
     check(
       "Turn off heaters after automatic pause",
       "cooldown",
       p.cooldown,
       !state.automation,
     ) +
     `<small>${state.automation ? "Cooling may ruin the print. Inspect the machine locally." : "Automatic actions are locked on this host."} ${state.dispatch ? "File dispatch enabled on host." : "File dispatch is locked on this host."}</small>`,
   "Save settings",
 )}</div>
 <div class="card"><h2>Notifications</h2><p class="sub">${state.push ? "Push configured" : "Configure ntfy on the host or register a UnifiedPush distributor on Android."}</p>${button("test", "Test alert", "Bell")}</div><div class="card"><h2>Guest access</h2><p class="sub">A guest can see only the active job’s progress for up to an hour.</p>${state.sharing ? button("revoke", "Revoke guest link", "X", "danger") : state.active ? button("share", "Create guest link", "Share2") : "<small>No active job.</small>"}</div></div></div>`;
}
function render() {
  if (!state) return;
  let sig = JSON.stringify([
    page,
    state.printer.mode,
    state.printer.activeSlot,
    state.printer.status,
    state.printer.ifsAction,
    state.printer.ifsIdle,
    state.printer.errorCode,
    state.active,
    state.policy,
    state.models.map((m) => m.id),
    state.spools,
    state.jobs.map((j) => [
      j.id,
      j.state,
      j.video,
      j.sliceStage,
      j.slicePercent,
    ]),
    state.printer.slots,
    state.events[0]?.id,
    state.sharing,
    state.camera.configured,
  ]);
  if (
    (page === "Prepare" || page === "Library" || page === "Settings") &&
    signature
  ) {
    if (
      $("plate") &&
      $("plate").dataset.slots !==
        JSON.stringify([state.printer.mode, state.printer.slots])
    ) {
      readPlate();
      go("Prepare");
      toast("IFS changed. Check your filament selection.");
      return;
    }
    if ($("slicerLink")) $("slicerLink").innerHTML = engineLabel();
    if ($("queue") && signature !== sig) {
      $("queue").innerHTML = queueCard();
      signature = sig;
    }
    return;
  }
  if (signature !== sig) {
    signature = sig;
    shell();
    viewKey = "";
    $("page").innerHTML = {
      Monitor: monitor,
      Library: library,
      Filament: filament,
      Prepare: prepare,
      History: () => queueCard(true) + eventLog(),
      Settings: settings,
    }[page]();
    if (page === "Library") filter();
    if ($("plate")) {
      $("plate").dataset.slots = JSON.stringify([
        state.printer.mode,
        state.printer.slots,
      ]);
      plateView();
    }
  }
  if (page === "Monitor") {
    renderView();
    $("metrics").innerHTML = metrics();
    $("station").innerHTML = slots();
    $("vision").textContent = state.camera.online
      ? "Vision · " +
        state.camera.vision +
        (state.camera.score != null
          ? " · " + Math.round(state.camera.score * 100) + "% failure score"
          : "")
      : state.printer.mode === "demo"
        ? "Drag to orbit · Scroll to zoom"
        : state.camera.configured
          ? "Waiting for camera"
          : "";
    if (!state.camera.online && state.printer.mode !== "demo")
      $("vision").innerHTML = button(
        "cameraSetup",
        state.camera.configured ? "Camera offline" : "Add camera",
        "Camera",
        "link",
      );
  }
}
async function refresh(force = false) {
  if (!key && !guest) return;
  const d = await api("state");
  if (guest) {
    $("layout").innerHTML =
      `<div class="login"><div class="card">${brand}<h2>Shared print progress</h2><p>FlashForge AD5X · Read only</p>${stats(d)}</div></div>`;
    return;
  }
  state = d;
  if (parts.some((p) => !model(p.id))) {
    parts = parts.filter((p) => model(p.id));
    toast("A model was removed from the library. Check your plate.");
    force = true;
  }
  if (force) signature = "";
  render();
}
async function sync() {
  if (!busy && (key || guest))
    try {
      await refresh();
    } catch (e) {
      if (guest)
        $("layout").innerHTML =
          '<div class="login">Guest access ended or unavailable</div>';
      else if (key) {
        if ($("metrics"))
          $("metrics").innerHTML =
            "<h2>Server disconnected</h2><p>Check the printer locally.</p>";
        toast("Server unavailable. Telemetry may be stale.");
      }
    }
  setTimeout(sync, 2400);
}
function connect() {
  dialog(
    "Connect your AD5X",
    form(
      "pair",
      '<p class="sub">Enable LAN-only mode on your printer. The four IFS slots will be detected automatically.</p>' +
        field(
          "Printer IP address",
          "ip",
          "text",
          "",
          'required placeholder="192.168.1.42"',
        ) +
        field(
          "Serial number",
          "serialNumber",
          "text",
          "",
          'required autocomplete="off"',
        ) +
        field(
          "LAN access code",
          "checkCode",
          "password",
          "",
          'required autocomplete="off"',
        ) +
        "<small>Use only a trusted LAN. Stock firmware uses plaintext HTTP.</small>",
      "Verify & connect",
    ),
  );
}
function source(id) {
  dialog(
    "Import from a link",
    form(
      "source",
      field(
        "Printables or MakerWorld URL",
        "url",
        "url",
        model(id)?.source,
        "required",
      ) +
        check("Save bookmark only", "save", false) +
        "<small>Use public files you have permission to download. If a login is required, open the provider and upload the downloaded file.</small>",
      "Check link",
    ),
  );
}
async function dispatch(action, job = "") {
  const prompts = {
    cancel: "Cancel this print? This cannot be undone.",
    pause: "Pause the current print?",
    continue: "Is the machine clear and safe to resume?",
  };
  if (!confirm(prompts[action])) return;
  await post("action", {
    action,
    job,
    identity: state.identity,
    confirmed: true,
    requestId: requestId(),
  });
  toast("Request accepted. Verify printer state.");
}
async function act(a, id) {
  if (a === "Close") {
    modal.close();
    return;
  }
  if (a === "hideFailed") {
    state.jobs
      .filter((j) => j.state === "failed")
      .forEach((j) => sessionStorage.setItem("dismissed:" + j.id, "1"));
    $("queue").innerHTML = queueCard();
    return toast("Failed jobs are still in Jobs.");
  }
  if (a === "go") return go(id);
  if (a === "cameraSetup") {
    go("Settings");
    const c = $("camera").closest("details");
    c.open = true;
    c.scrollIntoView();
    return;
  }

  if (a === "connect") return connect();
  if (a === "spool" || a === "weight")
    return editSpool(id, a === "weight" ? id : 0);
  if (a === "source") return source(id);
  if (a === "alerts") return dialog("Notifications", eventLog());
  if (a === "password")
    return dialog(
      "Change password",
      form(
        "password",
        field(
          "Current password",
          "current",
          "password",
          "",
          "required autocomplete=current-password",
        ) +
          field(
            "New password",
            "password",
            "password",
            "",
            "required minlength=12 maxlength=128 autocomplete=new-password",
          ) +
          field(
            "Confirm password",
            "confirm",
            "password",
            "",
            "required autocomplete=new-password",
          ) +
          "<small>Use 12 or more characters. This signs out all devices and revokes active guest links.</small>",
        "Save and sign out",
      ),
    );
  if (a === "phone")
    return dialog(
      "Pair an Android phone",
      form(
        "pairPhone",
        field(
          "Layerdock address",
          "origin",
          "url",
          localStorage.getItem("mobileOrigin") || location.origin,
          "required",
        ) +
          "<small>Use your private HTTPS address or http://100.x.x.x:8400 over Tailscale. Verify the address before pairing.</small>",
        "Create QR code",
      ),
    );
  if (a === "apk") {
    const blob = await api("android", "GET", null, "blob");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "Layerdock-0.6.0.apk";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    return;
  }
  if (a === "checkVision") {
    const res = await post("vision/check");
    return dialog(
      "Camera test",
      "<p>Inference succeeded. Failure score " +
        Math.round(res.score * 100) +
        "% on this frame.</p><small>This test does not trigger printer actions. Check that the whole print is centered and well lit.</small>",
    );
  }
  if (a === "logout") {
    await post("account/logout").catch(() => {});
    sessionStorage.clear();
    location.reload();
    return;
  }
  if (a === "picker") return $("picker").click();
  if (a === "arrange") {
    if (manual && !confirm("Replace manual positions?")) return;
    if (!arrange())
      return toast("No fit found. Adjust positions in Advanced settings.");
    return go("Prepare");
  }
  if (a === "removePart") {
    parts.splice(+id, 1);
    if (parts.length && !manual) arrange();
    return go("Prepare");
  }
  if (a === "prepare") {
    modal.close();
    return addPart(id);
  }
  if (a === "sample") {
    let m = state.models.find((m) => m.name === "Helix.stl");
    if (!m) {
      m = await post(
        "models?name=Helix.stl",
        await (await fetch("/Helix.stl")).blob(),
      );
      state.models.unshift(m);
    }
    return addPart(m.id);
  }
  if (a === "topic") {
    query = id;
    $("search").value = id;
    filter();
    return;
  }
  if (a === "more") {
    await discover(Number(id));
    $("matchCount").scrollIntoView({ block: "center" });
    return;
  }
  if (a === "inspect") {
    const row = found.find((m) => m.id === id);
    dialog(row.name, "<p>Loading verified STL…</p>");
    const bytes = await api("discover/" + id, "GET", null, "arrayBuffer");
    if (!modal.open) return;
    dialog(
      row.name,
      `<div class="view block"><div class="scene" id="preview"></div></div><p>Drag to orbit. Preserve dimensions for mechanical parts. Space models may use non-millimeter units.</p><div class="group">${button("collect", "Save original", "Download", "primary", id)}${button("fit", "Fit longest side to 150 mm", "Box", "", id)}</div>`,
    );
    await showModels($("preview"), [
      { data: Promise.resolve(bytes), color: "#588ae6" },
    ]);
    return;
  }
  if (a === "collect" || a === "fit") {
    toast("Downloading and checking mesh…");
    const item = await post(
      "discover/" + id + (a === "fit" ? "?fit=true" : ""),
    );
    modal.close();
    query = "";
    await refresh(true);
    dialog(
      "Saved to your library",
      `<p>${esc(item.name)} · ${item.size.join(" × ")} mm</p>${button("prepare", parts.length ? "Add to plate" : "Slice", "Layers3", "primary", item.id)}`,
    );
    return;
  }
  if (a === "preview") {
    dialog(
      model(id)?.name || "Helix",
      `<div class="view block"><div class="scene" id="preview"></div></div><p>Drag to orbit. Scroll to zoom.</p>${button(id === "sample" ? "sample" : "prepare", parts.length ? "Add to plate" : "Slice", "Layers3", "primary", id)}`,
    );
    await showModels($("preview"), [{ data: geometry(id), color: "#F77939" }]);
    return;
  }
  if (a === "action") return dispatch(id);
  if (a === "dispatch") return sendDialog(state.jobs.find((j) => j.id === id));
  if (a === "sendNow") return sendNow(id);
  if (a === "unlockHelp") {
    modal.close();
    return go("Settings");
  }
  if (["load", "unload", "clear"].includes(a)) return maintenance(a, id);
  if (a === "retry") {
    const job = state.jobs.find((j) => j.id === id);
    if (parts.length && !confirm("Replace the current plate with this job?"))
      return;
    if (job.parts.some((p) => !model(p.id)))
      return toast("Import the missing model first.");
    manual = true;
    parts = job.parts.map(({ id, slot, x, y }) => ({ id, slot, x, y }));
    slicing = Object.fromEntries(
      [
        "layer",
        "infill",
        "supports",
        "buildPlateOnly",
        "external",
        ...extra.map(([k]) => k),
      ].map((k) => [k, job[k]]),
    );
    return go("Prepare");
  }
  if (a === "video" || a === "file") {
    const data = await api(a + "/" + id, "GET", null, "blob"),
      link = document.createElement("a");
    link.href = URL.createObjectURL(data);
    link.download = "Layerdock-" + id + (a === "video" ? ".mp4" : ".gcode");
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    return;
  }
  if (
    a === "disconnect" &&
    confirm("Disconnect monitoring? This does not stop the printer.")
  )
    await post("disconnect");
  if (a === "clearCam") await post("camera");
  if (a === "test") {
    await post("test-alert");
    toast("Test event recorded");
  }
  if (a === "share") {
    const data = await post("share");
    dialog(
      "Read-only link",
      `<p>Works for one hour or until this print ends. Recipients need network access. Creating a new link revokes the old one.</p>${control("share", "text", location.origin + "/#watch=" + data.token, 'readonly id="shareURL"')}<div class="spread block">${button("copy", "Copy link", "Link2", "primary")}${button("revoke", "Revoke", "X", "danger")}</div>`,
    );
    return;
  }
  if (a === "copy") {
    $("shareURL").select();
    if (navigator.clipboard)
      await navigator.clipboard.writeText($("shareURL").value);
    else document.execCommand("copy");
    toast("Link copied");
    return;
  }
  if (a === "revoke") {
    await api("share", "DELETE");
    modal.close();
  }
  const route = { deleteJob: "job", delSpool: "spools", delModel: "model" }[a];
  if (route && confirm("Delete this item and its saved files?")) {
    await api(route + "/" + id, "DELETE");
    parts = parts.filter((p) => p.id !== id);
  }
  await refresh(true);
}

function readPlate() {
  const f = new FormData($("plate"));
  slicing = {
    ...Object.fromEntries(
      extra.map(([k, , v]) => [
        k,
        Array.isArray(v) ? f.get(k) : Number(f.get(k)),
      ]),
    ),
    buildPlateOnly: f.has("buildPlateOnly"),
    layer: f.get("layer"),
    infill: Number(f.get("infill")),
    supports: f.has("supports"),
    external: f.has("external"),
  };
  parts.forEach((p, i) => {
    for (let k of ["x", "y", "slot"]) p[k] = Number(f.get(k + i));
  });
}
async function save(f) {
  const data = Object.fromEntries(new FormData(f));
  if (f.getAttribute("id") === "login") {
    const reply = await fetch("/unlock", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: data.key }),
    });
    if (!reply.ok)
      throw Error(
        reply.status === 429
          ? "Wait a minute before trying again."
          : "Check your Layerdock password.",
      );
    key = (await reply.json()).key;
    await refresh(true);
    sessionStorage.setItem("owner", key);
    return;
  }
  if (f.getAttribute("id") === "plate") {
    readPlate();
    if (!checkSlots()) return;
    await post("slices", { parts, ...slicing });
    toast("Plate queued for slicing");
    parts = [];
    await refresh(true);
    $("queue")?.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  if (f.id === "password") {
    if (data.password !== data.confirm) throw Error("Passwords must match.");
    await post("account/password", {
      current: data.current,
      password: data.password,
    });
    sessionStorage.clear();
    location.reload();
    return;
  }
  if (f.id === "pairPhone") {
    const result = await post("account/qr", data);
    localStorage.setItem("mobileOrigin", data.origin);
    dialog(
      "Scan in Layerdock",
      `<img id="mobileQR" style="display:block;width:100%;max-width:330px;margin:auto" alt="One-time phone pairing code" src="${esc(result.image)}"><p>Open the Android app and tap Scan pairing QR. This code grants printer access once and expires after two minutes.</p>`,
    );
    const image = $("mobileQR");
    setTimeout(() => {
      if (image.isConnected)
        dialog(
          "Pairing code expired",
          button("phone", "Create another code", "Plus"),
        );
    }, 120000);
    return;
  }
  if (f.getAttribute("id") === "settings") {
    for (const n of [
      "controls",
      "vision",
      "record",
      "pause",
      "thermal",
      "cooldown",
    ])
      data[n] = !!data[n];
  }
  if (f.getAttribute("id") === "spool") {
    if (!data.grams) data.grams = null;
  }
  if (f.getAttribute("id") === "source") {
    data.save = !!data.save;
    const r = await post("import", data);
    if (!data.save) {
      if (!r.files.length)
        throw Error(
          "No public files found. Save a bookmark or import a local file.",
        );
      dialog(
        "Choose a source file",
        form(
          "choose",
          control("url", "hidden", data.url) +
            select(
              "File",
              "file",
              r.files.map((t) => [t.url, t.name]),
            ),
          "Import model",
        ),
      );
      return;
    }
  } else if (f.getAttribute("id") === "choose") {
    await post("import", data);
  } else
    await post(
      f.getAttribute("id") === "spool" ? "spools" : f.getAttribute("id"),
      data,
    );
  modal.close();
  await refresh(true);
  toast(f.getAttribute("id") === "pair" ? "AD5X connected" : "Saved");
}
document.addEventListener(
  "invalid",
  (e) => {
    const advanced = e.target.closest("#plate details");
    if (advanced) advanced.open = true;
  },
  true,
);
document.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (busy) return;
  busy = true;
  const f = e.target,
    b = f.querySelector("button:not([type=button])"),
    error = f.querySelector(".err");
  if (b) b.disabled = true;
  try {
    await save(f);
  } catch (ex) {
    if (error?.isConnected) error.textContent = ex.message;
    else if ($("login"))
      $("login").querySelector(".err").textContent = ex.message;
    else toast(ex.message);
  } finally {
    busy = false;
    if (b) b.disabled = false;
    if ($("plate")) checkSlots();
  }
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-do]");
  if (!b || busy) return;
  busy = true;
  if (b.closest("#modal") && ["sample", "prepare"].includes(b.dataset.do))
    modal.close();
  try {
    await act(b.dataset.do, b.dataset.id);
  } catch (ex) {
    toast(ex.message);
  } finally {
    busy = false;
  }
});
document.addEventListener("change", (e) => {
  if (e.target.closest("#plate")) {
    if (/^[xy]\d+$/.test(e.target.name)) manual = true;
    readPlate();
    if (/^(x|y|slot)\d+$/.test(e.target.name)) plateView();
  }
});
document.addEventListener("input", (e) => {
  if (e.target.id === "search") {
    query = e.target.value;
    filter();
  }
});
$("picker").onchange = async (e) => {
  if (!e.target.files.length) return;
  busy = true;
  try {
    const imported = [];
    for (const file of e.target.files) {
      toast("Importing " + file.name);
      imported.push(
        await post("models?name=" + encodeURIComponent(file.name), file),
      );
    }
    await refresh(true);
    toast("Models imported");
    if (page === "Prepare") for (const m of imported) addPart(m.id);
  } catch (e) {
    toast(e.message);
  } finally {
    $("picker").value = "";
    busy = false;
  }
};
modal.addEventListener("close", () => {
  if (page === "Library" && modal.querySelector("#preview")) showModels(null);
});
if (!key && !guest) login();
sync();
setInterval(cameraTick, 250);
