"""Geometry-only model import and PancakeSlicer v1 adapter."""

import math, hashlib, struct, io, os, re, zipfile, time
from defusedxml.ElementTree import fromstring
import httpx

LIMIT = 24 * 1024 * 1024
MAX_TRI = 400000
TOOLS = {"PLA": "PLA Basic", "PETG": "HS PETG", "ABS": "ABS Basic", "ASA": "ASA Basic"}


class Invalid(ValueError):
    pass


def need(condition, msg):
    if not condition:
        raise Invalid(msg)


def triangles(name, raw):
    ext = name.lower().split(".")[-1]
    if ext == "stl":
        if len(raw) >= 84 and 84 + 50 * struct.unpack_from("<I", raw, 80)[0] == len(
            raw
        ):
            for item in struct.iter_unpack("<12x9f2x", memoryview(raw)[84:]):
                yield item
        else:
            vertices = []
            for line in io.BytesIO(raw):
                words = line.split()
                if words and words[0].lower() == b"vertex":
                    vertices.extend(map(float, words[1:]))
                    if len(vertices) == 9:
                        yield vertices
                        vertices = []
            need(not vertices, "Incomplete STL")
    elif ext == "obj":
        points = []
        for line in io.BytesIO(raw):
            words = line.partition(b"#")[0].split()
            if not words:
                continue
            if words[0] == b"v":
                need(len(points) < MAX_TRI, "Too many vertices")
                points.append(tuple(map(float, words[1:4])))
            elif words[0] == b"f":
                face = [
                    points[i - 1 if i > 0 else i]
                    for i in (int(x.split(b"/")[0]) for x in words[1:])
                ]
                for i in range(2, len(face)):
                    yield face[0] + face[i - 1] + face[i]
    elif ext == "3mf":
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            files = [
                f for f in archive.infolist() if f.filename.lower().endswith(".model")
            ]
            need(
                len(files) == 1 and files[0].file_size <= 8 * 1024 * 1024,
                "Use a single geometry-only 3MF or export each part as STL",
            )
            root = fromstring(archive.read(files[0]))
        need(root.get("unit", "millimeter") == "millimeter", "Export in millimeters")
        objects = {e.get("id"): e for e in root.findall("./{*}resources/{*}object")}
        for item in root.findall("./{*}build/{*}item"):
            obj = objects[item.get("objectid")]
            need(
                obj.find("{*}mesh") is not None,
                "Export nested parts as separate STL files",
            )
            m = list(
                map(float, item.get("transform", "1 0 0 0 1 0 0 0 1 0 0 0").split())
            )
            pts = []
            for v in obj.findall(".//{*}vertex"):
                vec = [float(v.attrib[k]) for k in "xyz"] + [1]
                pts.append(
                    tuple(
                        sum(m[j * 3 + i] * vec[j] for j in range(4)) for i in range(3)
                    )
                )
            for t in obj.findall(".//{*}triangle"):
                need(
                    not any("paint" in k or k in ("pid", "p1") for k in t.attrib),
                    "Color data detected. Export one STL per color.",
                )
                yield sum((pts[int(t.attrib[k])] for k in ("v1", "v2", "v3")), ())
    else:
        raise Invalid("Choose an STL, OBJ or geometry-only 3MF")


def mesh(name, raw):
    out = bytearray(84)
    low = [100000] * 3
    high = [-100000] * 3
    try:
        for count, tri in enumerate(triangles(name, raw), 1):
            need(count <= MAX_TRI, "Over 400,000 triangles. Simplify the mesh.")
            need(
                len(tri) == 9
                and all(math.isfinite(v) and abs(v) < 100000 for v in tri),
                "Invalid mesh coordinates",
            )
            for i, v in enumerate(tri):
                k = i % 3
                if v < low[k]:
                    low[k] = v
                if v > high[k]:
                    high[k] = v
            out.extend(struct.pack("<12x9f2x", *tri))
        need(len(out) > 84, "No triangles found")
        struct.pack_into("<I", out, 80, count)
        size = [round(b - a, 3) for a, b in zip(low, high)]
        need(min(size) > 0, "The model has no volume")
        return out, size
    except Invalid:
        raise
    except Exception as e:
        raise Invalid("Unable to read mesh. Export a clean STL.") from e


def validate_plate(parts, slots):
    need(1 <= len(parts) <= 8, "Choose one to eight parts")
    assigned = []
    for i, p in enumerate(parts):
        s = next((s for s in slots if s["slot"] == p["slot"]), None)
        need(
            s and s["loaded"] and s["color"] and s["material"].upper() in TOOLS,
            "Select a loaded PLA, PETG, ABS or ASA slot",
        )
        if s not in assigned:
            assigned.append(s)
        x, y = p["x"], p["y"]
        w, h, z = p["size"]
        need(
            w / 2 + 2 <= x <= 218 - w / 2
            and h / 2 + 2 <= y <= 218 - h / 2
            and z <= 220,
            "Part extends beyond the 220 mm build volume",
        )
        for q in parts[:i]:
            need(
                abs(x - q["x"]) >= (w + q["size"][0]) / 2 + 1
                or abs(y - q["y"]) >= (h + q["size"][1]) / 2 + 1,
                "Move parts apart by at least 1 mm",
            )
    need(
        len({s["material"].upper() for s in assigned}) == 1,
        "Use the same material for this multi-color plate",
    )
    return assigned


def mapping(slots):
    return [
        dict(
            toolId=i,
            slotId=s["slot"],
            materialName=s["material"],
            toolMaterialColor=s["color"],
            slotMaterialColor=s["color"],
        )
        for i, s in enumerate(slots)
    ]


def umbrel_url():
    return os.getenv("UMBREL_PANCAKE_URL", "").rstrip("/")


def api(external=False):
    headers = {}
    if base := umbrel_url():
        # Route directly over Umbrel's Docker network. The service name is
        # not an HTTP host accepted by PancakeSlicer's default allowlist.
        headers["Host"] = "umbrel.local:6868"
        token = os.getenv("PANCAKE_TOKEN", "")
    elif external:
        base = os.getenv("PANCAKE_URL", "")
        token = os.getenv("PANCAKE_TOKEN", "")
    else:
        base = os.getenv("ENGINE_URL", "http://slicer:6868")
        token = os.getenv("ENGINE_TOKEN", "")
    need(base.startswith(("http://", "https://")), "Check the PancakeSlicer URL")
    if token:
        headers["Authorization"] = "Bearer " + token
    return httpx.Client(
        base_url=base.rstrip("/") + "/api/v1/",
        timeout=65,
        trust_env=False,
        headers=headers,
    )


def unpack(r):
    if umbrel_url() and r.status_code in (401, 403):
        raise Invalid(
            "Check the PancakeSlicer API token in Layerdock’s Umbrel settings."
        )
    if umbrel_url() and r.status_code == 421:
        raise Invalid("Keep umbrel.local in PancakeSlicer’s allowed hosts on Umbrel.")
    if r.status_code == 429:
        raise Invalid("PancakeSlicer is busy. Wait for a free slot and slice again.")
    need(
        r.is_success,
        "Slicer rejected the request. Check profile, placement and engine permissions.",
    )
    return r.json()


def check_service():
    """Probe the required Umbrel service independently of printer polling."""
    try:
        with api() as client:
            r = client.get("healthz", timeout=4)
            if r.status_code in (401, 403):
                return "Check the PancakeSlicer API token in Umbrel"
            if r.status_code == 421:
                return "Allow umbrel.local in PancakeSlicer settings"
            state = unpack(r)
            if state.get("status") != "ok":
                return "PancakeSlicer is starting"
            if state.get("access_required"):
                if not os.getenv("PANCAKE_TOKEN"):
                    return "Set PANCAKE_TOKEN in Layerdock’s Umbrel settings"
                probe = client.get("slices?limit=1", timeout=4)
                if not probe.is_success:
                    return "Check the PancakeSlicer API token in Umbrel"
            return "Connected"
    except (httpx.HTTPError, ValueError, AttributeError):
        return "Waiting for PancakeSlicer on Umbrel"


def wait_for_slice(client, job, report=None):
    key = job.get("id", "")
    need(re.fullmatch("[a-zA-Z0-9-]{1,80}", key), "Invalid slicer response")
    deadline = time.monotonic() + 1800
    pending = {
        "idle",
        "queued",
        "preparing",
        "slicing",
        "running",
        "storing",
        "canceling",
    }
    while True:
        state = job.get("lifecycle_state") or job.get("state")
        if state == "done":
            return key
        if state not in pending:
            if state in ("cancelled", "canceled", "stale", "interrupted"):
                raise Invalid(
                    "PancakeSlicer job " + state + ". Check its queue before retrying."
                )
            # Never expose engine logs, uploaded paths, or the entire request.
            reason = job.get("error") or job.get("error_code")
            if isinstance(reason, str) and reason.strip():
                raise Invalid("PancakeSlicer: " + " ".join(reason.split())[:240])
            raise Invalid(
                "PancakeSlicer stopped the job. Check its job details and free memory."
            )
        if report:
            value = job.get("progress")
            report(
                state,
                int(value)
                if isinstance(value, (int, float)) and 0 <= value <= 100
                else None,
            )
        need(
            time.monotonic() < deadline,
            "PancakeSlicer is still busy after 30 minutes. Check its queue.",
        )
        time.sleep(2)
        job = unpack(client.get("slices/" + key))
        need(job.get("id") == key, "Unexpected PancakeSlicer job")


def slice_plate(spec, root, path, report=None):
    try:
        return _slice_plate(spec, root, path, report)
    except httpx.RequestError as exc:
        if not umbrel_url():
            raise
        raise Invalid(
            "Cannot reach PancakeSlicer. Check that it is running on Umbrel, "
            "then check its jobs before retrying."
        ) from exc


def _slice_plate(spec, root, path, report):
    files = []
    objects = []
    slots = spec["slots"]
    with api(spec["external"]) as c:
        for i, p in enumerate(spec["parts"]):
            name = f"part{i}.stl"
            data = (root / (p["id"] + ".stl")).read_bytes()
            key = unpack(c.post("files", content=data))["sha256"]
            need(key == hashlib.sha256(data).hexdigest(), "Corrupt upload")
            files.append(dict(name=name, sha256=key))
            tool = next(i + 1 for i, s in enumerate(slots) if s["slot"] == p["slot"])
            objects.append(
                dict(
                    file=name,
                    name=name,
                    extruder=tool,
                    instances=[dict(x=p["x"], y=p["y"], rot=0)],
                )
            )
        layer = spec["layer"]
        quality = "Draft" if layer == "0.24" else "Standard"
        req = dict(
            files=files,
            printer="Flashforge AD5X 0.4 nozzle",
            process=f"{layer}mm {quality} @FF AD5X",
            filaments=[
                "Flashforge " + TOOLS[s["material"].upper()] + " @FF AD5X"
                for s in slots
            ],
            settings={
                "filament_colour": [s["color"] for s in slots],
                "sparse_infill_density": str(spec["infill"]) + "%",
                "sparse_infill_pattern": spec.get("pattern", "gyroid"),
                "wall_loops": str(spec.get("walls", 3)),
                "top_shell_layers": str(spec.get("top", 5)),
                "bottom_shell_layers": str(spec.get("bottom", 4)),
                "brim_type": "outer_only" if spec.get("brim") else "no_brim",
                "brim_width": str(spec.get("brim", 0)),
                "seam_position": spec.get("seam", "aligned"),
                "outer_wall_speed": str(spec.get("outerSpeed", 80)),
                "support_type": spec.get("supportStyle", "normal(auto)"),
                "support_on_build_plate_only": "1"
                if spec.get("buildPlateOnly", True)
                else "0",
                "enable_support": "1" if spec["supports"] else "0",
            },
            force_planar=True,
            output="gcode",
            plate={"objects": objects},
        )
        j = unpack(c.post("slices?wait=1", json=req))
        key = wait_for_slice(c, j, report)
        with (
            c.stream("GET", "slices/" + key + "/gcode") as stream,
            path.open("wb") as f,
        ):
            need(stream.is_success, "Could not download G-code")
            for b in stream.iter_bytes():
                need(f.tell() + len(b) <= 200 * 1024 * 1024, "Output over 200 MiB")
                f.write(b)
    return inspect(path, slots)


def inspect(path, slots):
    meta = {}
    tools = set()
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for line in f:
            need(len(line) < 2**20, "Invalid G-code line")
            digest.update(line)
            if line.startswith(b"; ") and b" = " in line:
                k, v = line[2:].decode(errors="replace").rstrip("\r\n").split(" = ", 1)
                if k in (
                    "printer_settings_id",
                    "filament_colour",
                    "filament_type",
                    "filament used [g]",
                    "estimated printing time (normal mode)",
                ):
                    meta[k] = v
            m = re.match(rb"^T(\d+)\b", line)
            if m:
                tools.add(int(m[1]))
    need(
        meta.get("printer_settings_id") == "Flashforge AD5X 0.4 nozzle",
        "Incorrect machine profile",
    )
    need(
        tools == set(range(len(slots))) or (len(slots) == 1 and not tools),
        "Tool table mismatch",
    )
    need(
        meta.get("filament_colour", "").upper().split(";")
        == [s["color"] for s in slots],
        "Color mismatch",
    )
    need(
        meta.get("filament_type", "").upper().split(";")
        == [s["material"].upper() for s in slots],
        "Material mismatch",
    )
    grams = list(map(float, meta.get("filament used [g]", "").split(",")))
    need(
        len(grams) == len(slots) and all(0 <= g < 10000 for g in grams),
        "Invalid consumption estimate",
    )
    return dict(
        hash=digest.hexdigest(),
        grams=grams,
        eta=meta.get("estimated printing time (normal mode)", "Unknown"),
        size=path.stat().st_size,
    )
