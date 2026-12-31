"""Stock HTTP only. All actuating operations require a fresh preflight."""

import base64, json, ipaddress, re, math
import httpx
from engine import Invalid, need, mapping

LAN = [
    ipaddress.ip_network(n) for n in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")
]
ACTIVE = {
    "printing",
    "paused",
    "pause",
    "pausing",
    "heating",
    "calibrating",
    "preparing",
    "canceling",
}
DONE = {"completed", "complete", "finished", "finish", "done"}


def address(ip):
    try:
        val = ipaddress.IPv4Address(ip)
    except ValueError:
        raise Invalid("Enter the printer’s private IPv4 address")
    need(any(val in n for n in LAN), "Use a private IPv4 LAN address")
    return str(val)


def request(cfg, route, data=None, upload=None):
    auth = {k: cfg[k] for k in ("serialNumber", "checkCode")}
    with httpx.Client(
        base_url="http://" + address(cfg["ip"]) + ":8898", timeout=5, trust_env=False
    ) as c:
        if upload:
            name, path = upload
            headers = {
                **auth,
                **{k: json.dumps(v, separators=(",", ":")) for k, v in data.items()},
            }
            headers["fileSize"] = str(path.stat().st_size)
            headers["materialMappings"] = base64.b64encode(
                headers["materialMappings"].encode()
            ).decode()
            with path.open("rb") as f:
                r = c.post(
                    "/uploadGcode",
                    files={"gcodeFile": (name, f, "application/octet-stream")},
                    headers=headers,
                    timeout=60,
                )
        else:
            r = c.post("/" + route, json={**auth, **(data or {})})
        need(r.status_code == 200 and len(r.content) < 4000000, "Invalid LAN response")
        try:
            result = r.json()
        except ValueError:
            raise Invalid("Printer did not return JSON")
        code = result.get("code")
        need(
            type(code) == int and code == 0,
            {
                -2: "Enable LAN-only mode and restart the printer",
                -1: "Check pairing fields",
                1: "Serial or access code rejected",
                2: "Printer busy",
                3: "File not found",
            }.get(code, "Unknown printer response"),
        )
        return result


def status(cfg):
    return normalize(request(cfg, "detail")["detail"])


def normalize(d):
    need(d.get("pid") in ("0026", 38), "AD5X identity unconfirmed")
    out = {}
    for k in (
        "rightTemp",
        "rightTargetTemp",
        "platTemp",
        "platTargetTemp",
        "printLayer",
        "targetPrintLayer",
        "estimatedTime",
        "printProgress",
        "printDuration",
    ):
        v = d.get(k)
        out[k] = (
            v if type(v) in (int, float) and abs(v) < 1e9 and math.isfinite(v) else None
        )
    if not 0 <= (out["printProgress"] or 0) <= 1:
        out["printProgress"] = None
    for k in ("status", "printFileName", "firmwareVersion", "errorCode"):
        out[k] = str(d.get(k) or "")[:120]
    out["status"] = out["status"].lower()
    station = d.get("matlStationInfo") or {}
    slots = {}
    if d.get("hasMatlStation") in (True, 1):
        for item in station.get("slotInfos", []):
            i = item.get("slotId")
            need(
                type(i) == int and i in range(1, 5) and i not in slots,
                "Invalid IFS identifiers",
            )
            color = str(item.get("materialColor", "")).split(";")[0].lstrip("#").upper()
            slots[i] = dict(
                slot=i,
                loaded=item.get("hasFilament") in (True, 1),
                material=str(item.get("materialName") or "")[:24].upper(),
                color="#" + color if re.fullmatch("[0-9A-F]{6}", color) else "",
            )
    ready = (
        len(slots) == 4
        and station.get("slotCnt") == 4
        and station.get("stateAction") == 0
    )
    return dict(
        out,
        slots=[slots[i] for i in sorted(slots)],
        ifsIdle=ready,
        ifsAction=station.get("stateAction"),
        activeSlot=station.get("currentSlot"),
        mode="live",
    )


def control(cfg, action, expected):
    need(action in ("pause", "continue", "cancel"), "Unsupported command")
    state = status(cfg)
    need(
        state["printFileName"] and state["printFileName"] == expected,
        "Active file changed. Refresh.",
    )
    allowed = {
        "pause": {"printing"},
        "continue": {"paused", "pause"},
        "cancel": {"printing", "pause", "paused", "heating"},
    }
    need(state["status"] in allowed[action], "Printer state changed. Refresh.")
    if action == "continue":
        need(state["errorCode"] in ("", "0"), "Resolve printer fault first")
    request(
        cfg,
        "control",
        {"payload": {"cmd": "jobCtl_cmd", "args": {"jobID": "", "action": action}}},
    )


def maintenance(cfg, action, slot, expected):
    fresh = status(cfg)
    need(
        all(
            fresh.get(k) == expected.get(k)
            for k in ("status", "printFileName", "slots", "activeSlot", "ifsIdle")
        ),
        "Printer state changed. Refresh.",
    )
    need(
        fresh["errorCode"] in ("", "0") and not thermal(fresh),
        "Check the printer fault first.",
    )
    need(fresh["ifsIdle"], "Wait for the filament station to be idle.")
    if action == "clear":
        need(
            fresh["status"] in DONE | {"cancel", "canceled", "cancelled"},
            "No finished print to clear.",
        )
        payload = dict(cmd="stateCtrl_cmd", args={"action": "setClearPlatform"})
    else:
        need(
            action in ("load", "unload") and fresh["status"] == "idle",
            "Wait for an idle printer.",
        )
        target = next(
            (s for s in fresh["slots"] if s["slot"] == slot and s["loaded"]), None
        )
        need(target is not None, "No filament detected in this slot.")
        if action == "unload":
            need(fresh["activeSlot"] == slot, "Unload the active slot only.")
            minimum = {"PLA": 170, "PETG": 210, "ABS": 220, "ASA": 220}.get(
                target["material"]
            )
            need(minimum is not None, "Use the printer screen for this material.")
            need(
                (fresh["rightTemp"] or 0) >= minimum,
                "Preheat the nozzle for this filament at the printer first.",
            )
        else:
            need(fresh["activeSlot"] == 0, "Unload the active filament first.")
        payload = dict(
            cmd="ms_cmd", args=dict(slot=slot, action=int(action == "unload"))
        )
    request(cfg, "control", {"payload": payload})


def assign(tools, station, ids, use_ifs):
    if not use_ifs:
        need(len(tools) == 1 and not ids, "Use IFS for multiple tools.")
        return []
    if not ids:
        need(
            all(tool in station for tool in tools),
            "Slots changed. Review the filament selection.",
        )
    chosen = ids or [s["slot"] for s in tools]
    need(
        len(chosen) == len(tools) == len(set(chosen)),
        "Pick a different loaded slot for each tool.",
    )
    assigned = []
    for tool, slot in zip(tools, chosen):
        target = next((s for s in station if s["slot"] == slot), None)
        need(
            target
            and target["loaded"]
            and target["color"]
            and target["material"] == tool["material"],
            "Choose a loaded slot of the sliced material.",
        )
        assigned.append(target)
    return assigned


def preflight(cfg, slots):
    s = status(cfg)
    need(
        s["status"] == "idle"
        and s["errorCode"] in ("", "0")
        and s["ifsIdle"]
        and not thermal(s),
        "Printer or station is not idle",
    )
    need(
        all(x in s["slots"] for x in slots),
        "IFS has changed. Review the filament selection.",
    )
    if not slots:
        need(s["activeSlot"] == 0, "Unload IFS before using an external spool.")
    return s


def options(slots, assigned=None, leveling=True, timelapse=False):
    assigned = slots if assigned is None else assigned
    mappings = mapping(assigned)
    for entry, tool in zip(mappings, slots):
        entry["toolMaterialColor"] = tool["color"]
    return dict(
        useMatlStation=bool(assigned),
        gcodeToolCnt=len(assigned),
        materialMappings=mappings,
        levelingBeforePrint=leveling,
        flowCalibration=False,
        firstLayerInspection=False,
        timeLapseVideo=timelapse,
    )


def upload(cfg, slots, name, path, **settings):
    preflight(cfg, settings.get("assigned", slots))
    request(
        cfg,
        "uploadGcode",
        dict(options(slots, **settings), printNow=False),
        (name, path),
    )


def verify_stored(cfg, slots, name):
    listing = request(cfg, "gcodeList").get("gcodeListDetail") or []
    item = next((x for x in listing if x.get("gcodeFileName") == name), {})
    tools = item.get("gcodeToolDatas") or []
    need(
        item.get("gcodeToolCnt") == len(slots) == len(tools),
        "Cannot verify tool count on printer. Review on the touchscreen.",
    )
    for i, s in enumerate(slots):
        need(
            any(
                t.get("toolId") == i
                and t.get("materialName", "").upper() == s["material"]
                and t.get("materialColor", "").upper() == s["color"]
                for t in tools
            ),
            "Stored tool metadata differs. Start blocked.",
        )


def start(cfg, slots, name, before_send=None, **settings):
    verify_stored(cfg, slots, name)
    preflight(cfg, settings.get("assigned", slots))
    if before_send:
        before_send()
    request(cfg, "printGcode", dict(options(slots, **settings), fileName=name))


def thermal(d):
    for key, target, limit, name in [
        ("rightTemp", "rightTargetTemp", 305, "Nozzle"),
        ("platTemp", "platTargetTemp", 116, "Bed"),
    ]:
        value, want = d.get(key), d.get(target)
        if value is not None and (value >= limit or value < -5):
            return name + " reading outside expected range"
        if want and value and value > want + 20:
            return name + " overshoot"
    return ""
