const el = (id) => document.getElementById(id);
const say = (id, text) => {
  el(id).textContent = text;
};
async function api(op, body) {
  const res = await fetch("/" + op, {
    method: body ? "POST" : "GET",
    headers: { "X-Forge-Dashboard": "1", "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.headers.get("content-type")?.includes("json"))
    throw Error("Sign in to Umbrel and reopen Forge Bridge.");
  const out = await res.json();
  if (!res.ok) throw Error(out.message || "Reopen this page from Umbrel.");
  return out;
}
let first = true,
  timer,
  loading = false;
async function refresh() {
  if (loading) return;
  loading = true;
  try {
    const a = await api("dashboard"),
      s = a.status,
      p = a.slicer;
    if (first) {
      el("setup").open = !s;
      el("host").value = a.host || "";
      el("service").value = p.host || "";
      el("local").value = a.hosts.local;
      el("remote").value =
        a.hosts.remote ||
        (/^(100\.|.*\.ts\.net$)/.test(location.hostname)
          ? location.hostname
          : "");
      first = false;
    }
    say("state", s ? s.model + " • " + s.state : "Disconnected");
    say(
      "live",
      s
        ? [
            a.host + " • " + s.firmware,
            "Nozzle " +
              Math.round(s.nozzle) +
              "° / " +
              s.target +
              "°   •   Bed " +
              Math.round(s.bed) +
              "° / " +
              s.bedTarget +
              "°",
            s.name
              ? s.name +
                " • " +
                s.progress +
                "% • " +
                s.minutes +
                " min remaining"
              : "No active job",
            s.camera ? "Camera detected • Test camera to verify live frames" : "Camera unavailable",
            s.error ? "Printer error " + s.error : "",
          ]
            .filter(Boolean)
            .join("\n")
        : a.problem,
    );
    el("slots").replaceChildren();
    for (const slot of s?.slots || []) {
      const item = document.createElement("span"),
        swatch = document.createElement("i");
      if (/^#[a-f0-9]{6}$/i.test(slot.color))
        swatch.style.background = slot.color;
      item.append(swatch, slot.id + " · " + (slot.material || "Empty"));
      el("slots").append(item);
    }
    say("paired", a.paired + " paired via QR");
    say(
      "actions",
      a.writes
        ? "Printer actions enabled"
        : "Printer actions off. Change ENABLE_PRINTER_ACTIONS in Umbrel settings only after checking your printer.",
    );
    say(
      "engine",
      p.ready ? "Ready to slice" : p.connected ? "Check profiles" : "Offline",
    );
    say(
      "summary",
      [
        p.version && "Version " + p.version,
        p.connected && p.profiles + " AD5X profiles • " + p.engine,
        p.last && "Last connected " + new Date(p.last).toLocaleString(),
        p.error,
      ]
        .filter(Boolean)
        .join("\n"),
    );
  } catch (e) {
    say("state", "Reconnecting…");
    say("engine", "Unavailable");
    say("live", e.message);
    el("slots").replaceChildren();
    say("summary", "");
  } finally {
    loading = false;
  }
}
function clear() {
  clearTimeout(timer);
  el("qr").removeAttribute("src");
  say("expiry", "");
}
for (const button of document.querySelectorAll("button"))
  button.onclick = async () => {
    const op = button.id,
      v = (id) => el(id).value.trim();
    if (op === "revoke" && !confirm("Disconnect all phones paired by QR?"))
      return;
    button.disabled = true;
    try {
      say(
        "message",
        op === "slice-test" ? "Slicing a test model…" : "Checking…",
      );
      const args =
        {
          invite: { local: v("local"), remote: v("remote") },
          connect: { host: v("host"), code: v("code") },
          slicer: { host: v("service") },
        }[op] || {};
      const r = await api(op, args);
      if (op === "revoke" || op === "invite") clear();
      if (r.qr) {
        el("qr").src = r.qr;
        say("expiry", "Valid once for two minutes. Keep the code private.");
        timer = setTimeout(clear, 120000);
      }
      if (op === "connect") {
        el("code").value = "";
        el("setup").open = false;
      }
      say("message", r.message || "");
      await refresh();
    } catch (e) {
      say("message", e.message);
    } finally {
      button.disabled = false;
    }
  };
refresh();
setInterval(() => {
  if (!document.hidden) refresh();
}, 7000);
