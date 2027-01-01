"""Layerdock single-printer service. Run exactly one process."""

import os, json, sqlite3, threading, secrets, shutil, time, re, hashlib, queue
from pathlib import Path
from typing import Literal
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor
import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from cryptography.fernet import Fernet
from pydantic import BaseModel, Field
import engine, printer, media, catalog, base64, access, discover
from engine import need, Invalid

root = Path(os.getenv("DATA", "./data"))
os.umask(0o077)
root.mkdir(exist_ok=True, parents=True)
web = Path(__file__).parent / "web"


def secret(name, default):
    f = root / name
    if not f.exists():
        f.write_bytes(default)
    return f.read_bytes().strip()


key = secret("owner.key", secrets.token_urlsafe(24).encode())
cipher = Fernet(secret("vault.key", Fernet.generate_key()))
db = sqlite3.connect(root / "studio.db", check_same_thread=False, isolation_level=None)
db.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS docs(kind TEXT,id TEXT,body TEXT,PRIMARY KEY(kind,id));
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,at INTEGER,message TEXT);
CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY);
""")
storage = threading.RLock()
device = threading.RLock()


def put(kind, id, body):
    with storage:
        db.execute(
            "INSERT INTO docs VALUES(?,?,?) ON CONFLICT(kind,id) DO UPDATE SET body=excluded.body",
            (kind, id, json.dumps(body)),
        )
    return body


def get(kind, id, default=None):
    with storage:
        r = db.execute(
            "SELECT body FROM docs WHERE kind=? AND id=?", (kind, id)
        ).fetchone()
    return json.loads(r[0]) if r else default


def remove(kind, id):
    with storage:
        db.execute("DELETE FROM docs WHERE kind=? AND id=?", (kind, id))


def items(kind, n=200):
    with storage:
        rows = db.execute(
            "SELECT body FROM docs WHERE kind=? ORDER BY rowid DESC LIMIT ?", (kind, n)
        ).fetchall()
    return [json.loads(r[0]) for r in rows]


def uid():
    return secrets.token_hex(12)


def now():
    return int(time.time())


def vault(k, value=None):
    if value is not None:
        put("vault", k, cipher.encrypt(json.dumps(value).encode()).decode())
    v = get("vault", k)
    return json.loads(cipher.decrypt(v)) if v else {}


def notify(msg):
    # Private ntfy topic, configured only by the host operator.
    try:
        addr = os.getenv("NTFY_URL", "")
        if addr:
            headers = {"Title": "Layerdock AD5X", "Priority": "high"}
            if os.getenv("NTFY_TOKEN"):
                headers["Authorization"] = "Bearer " + os.environ["NTFY_TOKEN"]
            httpx.post(
                addr, headers=headers, content=msg.encode(), trust_env=False, timeout=6
            ).raise_for_status()
        up = vault("push")
        if up:
            import http_ece
            from cryptography.hazmat.primitives.asymmetric import ec

            encrypted = http_ece.encrypt(
                b"refresh",
                private_key=ec.generate_private_key(ec.SECP256R1()),
                dh=base64.b64decode(up["publicKey"]),
                auth_secret=base64.b64decode(up["auth"]),
                version="aes128gcm",
            )
            httpx.post(
                up["url"],
                content=encrypted,
                headers={
                    "TTL": "120",
                    "Urgency": "high",
                    "Content-Encoding": "aes128gcm",
                    "Content-Type": "application/octet-stream",
                },
                trust_env=False,
                timeout=5,
            ).raise_for_status()
    except Exception:
        event("Push delivery failed")


def event(msg, push=False):
    with storage:
        db.execute("INSERT INTO events(at,message) VALUES(?,?)", (now(), msg))
    if push:
        workers.submit(notify, msg)


def events():
    with storage:
        return [
            dict(id=i, at=t, message=m)
            for i, t, m in db.execute("SELECT * FROM events ORDER BY id DESC LIMIT 30")
        ]


def background(f):
    threading.Thread(target=f, daemon=True).start()


workers = ThreadPoolExecutor(max_workers=2)
jobs = queue.Queue()
cam = media.Camera()
cfg = vault("printer")
seen = 0
live = {}
fault = ""
active = get("settings", "active")
sample = dict(
    mode="demo",
    status="printing",
    printFileName="Helix · Desk planter",
    printProgress=0.64,
    estimatedTime=3120,
    printLayer=192,
    targetPrintLayer=300,
    rightTemp=209.6,
    rightTargetTemp=210,
    platTemp=59.9,
    platTargetTemp=60,
    firmwareVersion="Sample",
    activeSlot=2,
    slots=[
        dict(slot=i + 1, loaded=True, material="PLA", color=c)
        for i, c in enumerate(["#75C9AE", "#F48347", "#E6DBC4", "#9183D3"])
    ],
)
policy = get(
    "settings",
    "policy",
    dict(
        controls=False,
        vision=False,
        pause=False,
        record=True,
        thermal=False,
        cooldown=False,
    ),
)
automation = os.getenv("ENABLE_AUTOMATION") == "1"
dispatch = os.getenv("ENABLE_DISPATCH") == "1"
camera = vault("camera")
cam.url = camera.get("url", "")


def snapshot():
    if not cfg:
        return sample
    if time.monotonic() - seen > 8:
        return dict(
            mode="offline",
            status="offline",
            slots=[],
            reason=fault or "Waiting for fresh telemetry",
        )
    return live


def save_job(j):
    j["updated"] = now()
    return put("job", j["id"], j)


def load_job(id):
    j = get("job", id)
    need(j, "Job not found")
    return j


def update(id, **fields):
    with storage:
        return save_job({**load_job(id), **fields})


def state_id(d):
    return (
        str(d.get("printFileName", ""))
        + "|"
        + str(d.get("status", ""))
        + "|"
        + str(active or "")
        + "|"
        + hashlib.sha256(
            json.dumps(
                [
                    bound(),
                    d.get("slots"),
                    d.get("activeSlot"),
                    d.get("ifsIdle"),
                    d.get("errorCode"),
                ],
                sort_keys=True,
            ).encode()
        ).hexdigest()[:20]
    )


def bound():
    return hashlib.sha256(
        (cfg.get("serialNumber", "") + "|" + str(cfg.get("ip", ""))).encode()
    ).hexdigest()


def finish(j, outcome):
    global active
    with storage:
        db.execute("BEGIN IMMEDIATE")
        try:
            if outcome == "completed" and j.get("grams") and not j.get("debited"):
                for s, g in zip(j.get("assigned", j["slots"]), j["grams"]):
                    spool = get("spool", j.get("spools", {}).get(str(s["slot"]), ""))
                    if (
                        spool
                        and spool["slot"] == s["slot"]
                        and spool["grams"] is not None
                        and spool["color"] == s["color"]
                        and spool["material"] == s["material"]
                    ):
                        put(
                            "spool",
                            spool["id"],
                            dict(
                                spool,
                                grams=round(max(0, spool["grams"] - g), 1),
                                estimated=True,
                            ),
                        )
                j["debited"] = True
            save_job(dict(j, state=outcome, ended=now()))
            remove("settings", "active")
            remove("settings", "guest")
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise
    active = None
    event("Print " + outcome, True)
    if outcome == "completed":
        workers.submit(movie, j["id"])


def movie(id):
    folder = root / "timelapses" / id
    if not (folder / "00000000.jpg").exists():
        return
    try:
        media.encode(folder)
        update(id, video=True)
    except Exception:
        event("Video encoding failed. Source frames retained.")


def reconcile(d):
    global active
    name = d["printFileName"]
    st = d["status"]
    pending = get("settings", "pending")
    if pending:
        match = name == pending["file"] and st in printer.ACTIVE
        if match or now() - pending["at"] > 90:
            if not match:
                update(
                    pending["id"],
                    state="unknown",
                    reason="Start unconfirmed. Inspect the printer locally.",
                )
                event("Start unconfirmed. Inspect the printer.", True)
            remove("settings", "pending")
    if active:
        j = load_job(active)
        if st in printer.DONE and name == j.get("remote"):
            finish(j, "completed")
        elif st in (
            "cancel",
            "cancelled",
            "canceled",
            "failed",
            "error",
        ) and name == j.get("remote"):
            finish(j, "failed" if st in ("error", "failed") else "cancelled")
        elif st == "idle" or (name and name != j.get("remote")):
            finish(j, "unknown")
        elif st in printer.ACTIVE and name == j.get("remote") and st != j["state"]:
            update(active, state=st)
            event("Print " + st, True)
    if not active and name and st in printer.ACTIVE:
        j = next(
            (
                j
                for j in items("job")
                if j.get("remote") == name
                and j["state"] == "starting"
                and j.get("printer") == bound()
            ),
            None,
        )
        if not j:
            j = {
                "id": uid(),
                "name": name,
                "remote": name,
                "source": "printer",
                "printer": bound(),
            }
        active = j["id"]
        save_job(dict(j, state=st, started=now()))
        put("settings", "active", active)
        event("Tracking active print", True)


def auto_pause(job, reason, kind):
    event(reason, True)
    with device:
        if not (
            active == job
            and job
            and cfg
            and automation
            and policy["controls"]
            and policy[kind]
        ):
            return
        name = load_job(job)["remote"]
        try:
            printer.control(cfg, "pause", name)
            for _ in range(5):
                time.sleep(1)
                check = printer.status(cfg)
                need(check["printFileName"] == name, "Job changed")
                if check["status"] in ("pause", "paused"):
                    break
            else:
                raise Invalid("Pause unconfirmed")
            event("Automatic pause confirmed. Inspect locally.", True)
            if policy["cooldown"]:
                update(job, locked=True)
                printer.request(
                    cfg,
                    "control",
                    {
                        "payload": {
                            "cmd": "temperatureCtl_cmd",
                            "args": {"rightNozzle": 0, "platform": 0},
                        }
                    },
                )
                time.sleep(2)
                check = printer.status(cfg)
                need(
                    check["rightTargetTemp"] == 0 and check["platTargetTemp"] == 0,
                    "Check heaters",
                )
                event("Heater targets off. Verify cooling at the printer.", True)
        except Exception:
            event("Intervention unconfirmed. Check the printer now.", True)


def poll():
    global seen, live, fault
    failures = 0
    over = 0
    last = ""
    alarm = ""
    while True:
        wait = 1
        try:
            with device:
                if cfg:
                    d = printer.status(cfg)
                    if failures >= 2:
                        event("LAN link restored")
                    failures = 0
                    seen = time.monotonic()
                    live = dict(d, at=now())
                    fault = ""
                    reconcile(d)
                    if d["errorCode"] not in ("", "0") and last != d["errorCode"]:
                        event("Printer error " + d["errorCode"], True)
                    last = d["errorCode"]
                    anomaly = printer.thermal(d)
                    over = over + 1 if anomaly else 0
                    if not over:
                        alarm = ""
                    if over >= 2 and anomaly != alarm:
                        alarm = anomaly
                        auto_pause(active, alarm, "thermal")
                    wait = 2 if active else 5
        except Exception as exc:
            failures += 1
            fault = str(exc) if isinstance(exc, Invalid) else "Check LAN connection"
            seen = 0
            over = 0
            if failures == 2:
                event("Printer disconnected. State unknown.", True)
            wait = min(30, 2 ** min(failures, 5))
        wake.wait(wait)
        wake.clear()


wake = threading.Event()


def watch():
    last_job = None
    last_frame = None
    last_capture = 0
    last_alert = 0
    count = 0
    votes = media.Evidence()
    while True:
        time.sleep(1)
        try:
            raw = cam.frame()
            job = active
            if job != last_job:
                last_job = job
                last_capture = 0
                last_alert = 0
                votes.clear()
                last_frame = None
                if job:
                    folder = root / "timelapses" / job
                    count = len(list(folder.glob("????????.jpg")))
            if not raw or not job or snapshot().get("status") != "printing":
                votes.clear()
                cam.score = None
                cam.label = "Ready" if raw else "No frames"
                continue
            t = time.monotonic()
            if policy["record"] and t - last_capture >= int(
                os.getenv("FRAME_SECONDS", "15")
            ):
                last_capture = t
                if count < 20000 and shutil.disk_usage(root).free > 350 * 1024**2:
                    folder.mkdir(exist_ok=True, parents=True)
                    (folder / f"{count:08d}.jpg").write_bytes(raw)
                    count += 1
                else:
                    event("Capture skipped. Check storage.")
            if not policy["vision"]:
                votes.clear()
                cam.label = "Disabled"
                cam.score = None
                continue
            if raw == last_frame:
                votes.clear()
                cam.label = "Repeated frame"
                cam.score = None
                continue
            last_frame = raw
            score = cam.predict(raw)
            if (
                job != active
                or raw is None
                or not cam.frame()
                or snapshot().get("status") != "printing"
            ):
                votes.clear()
                continue
            cam.score = score
            cam.label = "Analyzing" if score is not None else "Check lighting"
            if score is None:
                votes.clear()
            else:
                confirmed = votes.observe(raw, score, t)
                cam.label = votes.label
                if (
                    confirmed
                    and (not last_alert or t - last_alert > 300)
                    and job == active
                    and policy["vision"]
                ):
                    last_alert = t
                    votes.clear()
                    auto_pause(
                        job, "Possible print failure. Inspect the camera.", "pause"
                    )
            time.sleep(max(0, float(os.getenv("SAMPLE_SECONDS", "4")) - 1))
        except Exception:
            cam.label = "Inference or storage unavailable"
            cam.score = None
            votes.clear()
            time.sleep(5)


slicer_status = "Connecting"


def watch_slicer():
    global slicer_status
    while True:
        slicer_status = engine.check_service()
        time.sleep(30 if slicer_status == "Connected" else 5)


def slicing():
    while True:
        id = jobs.get()
        while (
            os.getenv("DEFER_SLICE") == "1"
            and active
            and get("job", id, {}).get("state") == "queued"
        ):
            time.sleep(3)
        try:
            with storage:
                j = get("job", id)
                if not j or j["state"] != "queued":
                    continue
                update(id, state="slicing")
            need(
                shutil.disk_usage(root).free > 350 * 1024**2,
                "Free up space before slicing",
            )

            def progress(stage, percent):
                update(id, sliceStage=stage, slicePercent=percent)

            result = engine.slice_plate(j, root, root / (id + ".gcode"), progress)
            update(id, state="ready", **result)
            event("Slice ready")
        except Exception as exc:
            update(
                id,
                state="failed",
                reason=str(exc)
                if isinstance(exc, Invalid)
                else "Engine unavailable or invalid response. Check the slicer connection.",
            )
            event("Slice failed")
        finally:
            jobs.task_done()


@asynccontextmanager
async def lifespan(app):
    for j in reversed(items("job", 10000)):
        if j["state"] == "queued":
            jobs.put(j["id"])
        if j["state"] in ("uploading", "starting", "slicing"):
            update(
                j["id"],
                state="unknown",
                reason="Interrupted. Check device before retrying.",
            )
    if engine.umbrel_url():
        background(watch_slicer)
    for f in (poll, slicing, cam.capture, watch):
        background(f)
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


auth = access.Access(key, get, put)


def bearer(req):
    value = req.headers.get("authorization", "")
    return value[7:] if value.startswith("Bearer ") else ""


@app.middleware("http")
async def protect(req: Request, next):
    path = req.url.path
    if path.startswith("/api/") and path != "/api/mobile/claim":
        from starlette.concurrency import run_in_threadpool

        if not await run_in_threadpool(
            auth.accepts, bearer(req), path.startswith("/api/account/")
        ):
            return JSONResponse({"detail": "Enter your owner key"}, 401)
    if req.method == "POST" and int(req.headers.get("content-length") or "0") > (
        engine.LIMIT if path == "/api/models" else 65536
    ):
        return JSONResponse({"detail": "File too large"}, 413)
    response = await next(req)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(Invalid)
async def invalid(req, exc):
    return JSONResponse({"detail": str(exc)}, 409)


@app.exception_handler(httpx.HTTPError)
async def unavailable(req, exc):
    return JSONResponse(
        {"detail": "Connection failed. Check the device before retrying."}, 502
    )


class Credentials(BaseModel):
    password: str = Field(max_length=128)
    current: str = Field(default="", max_length=128)


@app.post("/unlock")
def unlock(data: Credentials):
    return auth.login(data.password)


@app.post("/api/account/password")
def password(data: Credentials):
    result = auth.change(data.current, data.password)
    remove("settings", "guest")
    remove("vault", "push")
    return result


@app.post("/api/account/logout")
def logout(req: Request):
    with auth.lock:
        auth.sessions.pop(access.digest(bearer(req)), None)
        auth.ticket = None
    return {}


class Mobile(BaseModel):
    origin: str = Field(max_length=220)


@app.post("/api/account/qr")
def qr(data: Mobile, req: Request):
    return auth.issue(data.origin, bearer(req))


@app.post("/api/mobile/claim")
def claim(req: Request):
    return auth.claim(bearer(req))


@app.get("/api/android")
def android():
    apk = web.parent / "Layerdock.apk"
    need(apk.is_file(), "APK missing from this deployment")
    return FileResponse(
        apk,
        filename="Layerdock-0.6.0.apk",
        media_type="application/vnd.android.package-archive",
    )


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/state")
def dashboard():
    current = snapshot()
    return dict(
        printer=current,
        spools=items("spool"),
        jobs=items("job"),
        models=items("model", 1000),
        events=events(),
        active=active,
        policy=policy,
        identity=state_id(current),
        camera=dict(
            configured=bool(cam.url),
            online=bool(cam.frame()),
            vision=cam.label,
            score=cam.score,
        ),
        automation=automation,
        dispatch=dispatch,
        umbrelSlicer=bool(engine.umbrel_url()),
        slicerStatus=slicer_status if engine.umbrel_url() else "",
        bridge=bool(os.getenv("PANCAKE_URL")) and not engine.umbrel_url(),
        sharing=bool(get("settings", "guest", {}).get("expires", 0) > now()),
        push=bool(vault("push") or os.getenv("NTFY_URL")),
    )


class Pair(BaseModel):
    ip: str
    serialNumber: str = Field(pattern="^[a-zA-Z0-9_-]{1,70}$")
    checkCode: str = Field(pattern="^[!-~]{1,80}$")


@app.post("/api/pair")
def pair(data: Pair):
    global cfg, seen, live, fault
    with device:
        need(not cfg, "Disconnect the current printer first")
        test = data.model_dump()
        printer.request(test, "checkCode")
        d = printer.status(test)
        vault("printer", test)
        seen = time.monotonic()
        fault = ""
        live = dict(d, at=now())
        cfg = test
        event("Printer paired")
        wake.set()
    return d


@app.post("/api/disconnect")
def disconnect():
    global cfg, seen, cam
    with device:
        if active:
            finish(load_job(active), "unknown")
        remove("settings", "pending")
        cfg = {}
        seen = 0
        cam.url = ""
        cam.latest = (0, None)
        remove("vault", "printer")
        remove("vault", "camera")
        remove("settings", "guest")
        for k in ("controls", "pause", "thermal", "cooldown"):
            policy[k] = False
        put("settings", "policy", policy)
        event("Monitoring disconnected. Printer unchanged.")
    return {}


class Policy(BaseModel):
    controls: bool = False
    vision: bool = False
    record: bool = True
    pause: bool = False
    thermal: bool = False
    cooldown: bool = False


@app.post("/api/settings")
def settings(data: Policy):
    global policy
    with device:
        need(
            not data.controls or (cfg and snapshot()["mode"] == "live"),
            "Connect the printer first",
        )
        need(
            not (data.pause or data.thermal or data.cooldown)
            or (automation and data.controls),
            "Automatic actions are locked on this host",
        )
        need(not data.pause or data.vision, "Enable vision first")
        policy = put("settings", "policy", data.model_dump())
        event("Monitoring settings updated")
        return policy


class Camera(BaseModel):
    ip: str = ""
    port: int = 8080
    path: str = "/?action=stream"


@app.post("/api/camera")
def setup_camera(data: Camera):
    need(not policy["pause"], "Disable AI auto-pause before changing the camera")
    url = media.camera_url(data.ip, data.port, data.path) if data.ip else ""
    cam.url = ""
    cam.latest = (0, None)
    vault("camera", dict(url=url))
    cam.url = url
    return {}


@app.post("/api/vision/check")
def check_frame():
    raw = cam.frame()
    need(raw, "Connect a camera and check its live feed first")
    try:
        score = cam.predict(raw)
    except Exception:
        raise Invalid("Inference unavailable. Verify the ONNX package and model.")
    need(score is not None, "Image too dark, bright or flat. Adjust the camera.")
    return dict(score=score)


@app.get("/api/frame")
def frame():
    raw = cam.frame()
    need(raw, "Camera unavailable")
    return Response(raw, media_type="image/jpeg")


class Spool(BaseModel):
    id: str = ""
    material: str = Field(pattern="^[A-Za-z0-9 +.-]{1,24}$")
    color: str = Field(pattern="^#[0-9A-Fa-f]{6}$")
    grams: float | None = Field(default=None, ge=0, le=50000)
    slot: int = Field(default=0, ge=0, le=4)


@app.post("/api/spools")
def spool(data: Spool):
    s = dict(
        data.model_dump(),
        color=data.color.upper(),
        material=data.material.upper(),
        id=data.id or uid(),
        estimated=False,
    )
    with storage:
        need(not data.id or get("spool", data.id), "Spool not found")
        if data.slot:
            reported = next(
                (
                    t
                    for t in snapshot()["slots"]
                    if t["slot"] == data.slot and t["loaded"]
                ),
                {},
            )
            need(
                reported.get("material") == s["material"]
                and reported.get("color") == s["color"],
                "Match the loaded IFS material and color first",
            )
            for old in items("spool", 10000):
                if old["slot"] == data.slot:
                    put("spool", old["id"], dict(old, slot=0))
        return put("spool", s["id"], s)


@app.delete("/api/spools/{id}")
def discard_spool(id: str):
    remove("spool", id)
    return {}


def add_model(name, raw, source=""):
    need(len(raw) <= engine.LIMIT, "Limit 24 MiB per model")
    data, size = engine.mesh(name, raw)
    id = uid()
    (root / (id + ".stl")).write_bytes(data)
    return put(
        "model",
        id,
        dict(
            id=id,
            name=Path(name).name[:100],
            size=size,
            source=source,
            created=now(),
            triangles=(len(data) - 84) // 50,
        ),
    )


@app.get("/api/discover")
def search(q: str = "", start: int = 0):
    need(0 <= start <= 100000 and len(q) <= 160, "Check your search")
    return discover.search(q, start)


@app.get("/api/discover/{id}")
def preview(id: str):
    data, _ = engine.mesh("preview.stl", discover.download(id))
    return Response(bytes(data), media_type="model/stl")


@app.post("/api/discover/{id}")
def collect(id: str, fit: bool = False):
    record = discover.entry(id)
    source = record["source"] + ("#fit-150" if fit else "")
    for m in items("model", 1000):
        if m.get("source") == source and m.get("size"):
            return m
    raw = discover.download(id)
    name = record["name"]
    if fit:
        import struct

        raw, size = engine.mesh("source.stl", raw)
        factor = 150 / max(size)
        for pos in range(96, len(raw), 50):
            xyz = struct.unpack_from("<9f", raw, pos)
            struct.pack_into("<9f", raw, pos, *(v * factor for v in xyz))
        name += " (150 mm)"
    return add_model(name + ".stl", raw, source)


@app.post("/api/models")
async def upload_model(name: str, request: Request):
    from starlette.concurrency import run_in_threadpool

    raw = bytearray()
    async for b in request.stream():
        raw.extend(b)
        need(len(raw) <= engine.LIMIT, "24 MiB maximum")
    return await run_in_threadpool(add_model, name, raw)


@app.get("/api/model/{id}")
def mesh_file(id: str):
    need(get("model", id), "Model missing")
    return FileResponse(root / (id + ".stl"), media_type="model/stl")


@app.delete("/api/model/{id}")
def delete_model(id: str):
    with storage:
        need(get("model", id), "Unknown model")
        need(
            not any(
                j["state"] in ("queued", "slicing")
                and any(p["id"] == id for p in j["parts"])
                for j in items("job", 10000)
            ),
            "A queued slice needs this model",
        )
        remove("model", id)
        (root / (id + ".stl")).unlink(missing_ok=True)
    return {}


class Link(BaseModel):
    url: str = Field(max_length=1500)
    name: str = Field(default="", max_length=140)
    file: str = Field(default="", max_length=1500)
    save: bool = False


@app.post("/api/import")
def import_url(data: Link):
    url = urlsplit(data.url)
    need(
        url.scheme == "https"
        and url.netloc
        in (
            "www.printables.com",
            "printables.com",
            "makerworld.com",
            "www.makerworld.com",
        )
        and "/model" in url.path,
        "Use a public Printables or MakerWorld model link",
    )
    if data.save:
        id = uid()
        return put(
            "model",
            id,
            dict(
                id=id,
                name=data.name or url.path.split("/")[-1],
                source=data.url,
                created=now(),
                bookmark=True,
            ),
        )
    links = catalog.links(data.url)
    if not data.file:
        return {"files": [{"name": v, "url": k} for k, v in links.items()]}
    need(data.file in links, "Model link expired. Reopen source.")
    return add_model(links[data.file], catalog.read(data.file), data.url)


class Part(BaseModel):
    id: str
    slot: int = Field(ge=1, le=4)
    x: float = Field(default=110, ge=0, le=220)
    y: float = Field(default=110, ge=0, le=220)


class Plate(BaseModel):
    parts: list[Part] = Field(min_length=1, max_length=8)
    layer: str = Field(default="0.20", pattern=r"^0\.(16|20|24)$")
    infill: int = Field(default=15, ge=0, le=100)
    pattern: Literal[
        "gyroid",
        "grid",
        "rectilinear",
        "honeycomb",
        "cubic",
        "adaptivecubic",
        "crosshatch",
    ] = "gyroid"
    walls: int = Field(default=3, ge=1, le=10)
    top: int = Field(default=5, ge=0, le=15)
    bottom: int = Field(default=4, ge=1, le=15)
    brim: int = Field(default=0, ge=0, le=12)
    seam: Literal["aligned", "nearest", "back", "random"] = "aligned"
    outerSpeed: int = Field(default=80, ge=20, le=150)
    supportStyle: Literal["normal(auto)", "tree(auto)"] = "normal(auto)"
    buildPlateOnly: bool = True
    supports: bool = False
    external: bool = False


@app.post("/api/slices")
def enqueue(data: Plate):
    d = snapshot()
    need(d["mode"] != "offline", "Wait for current IFS data")
    if engine.umbrel_url():
        data.external = False  # Older clients can submit saved bridge preferences.
    need(
        not data.external or os.getenv("PANCAKE_URL"), "External slicer not configured"
    )
    parts = []
    for p in data.parts:
        m = get("model", p.id)
        need(m and "size" in m, "Import geometry before slicing")
        parts.append(dict(p.model_dump(), name=m["name"], size=m["size"]))
    slots = engine.validate_plate(parts, d["slots"])
    id = uid()
    j = save_job(
        dict(
            data.model_dump(),
            id=id,
            parts=parts,
            name=parts[0]["name"] + (f" + {len(parts) - 1}" if len(parts) > 1 else ""),
            state="queued",
            slots=slots,
            printer=bound() if cfg else "demo",
            created=now(),
        )
    )
    jobs.put(id)
    return j


@app.get("/api/file/{id}")
def artifact(id: str):
    j = load_job(id)
    need(j.get("hash"), "No verified slice")
    return FileResponse(root / (id + ".gcode"), filename="Layerdock-" + id + ".gcode")


@app.get("/api/video/{id}")
def video(id: str):
    need(load_job(id).get("video"), "No video")
    return FileResponse(root / "timelapses" / id / "movie.mp4", filename=id + ".mp4")


@app.delete("/api/job/{id}")
def discard_job(id: str):
    with device, storage:
        j = load_job(id)
        need(
            j["state"]
            in ("queued", "failed", "ready", "unknown", "cancelled", "completed")
            and active != id
            and get("settings", "pending", {}).get("id") != id,
            "Cannot remove an active job",
        )
        remove("job", id)
        (root / (id + ".gcode")).unlink(missing_ok=True)
        if (root / "timelapses" / id).exists():
            shutil.rmtree(root / "timelapses" / id)
    return {}


class Action(BaseModel):
    action: str
    requestId: str = Field(min_length=8, max_length=100)
    identity: str
    job: str = ""
    confirmed: bool
    slot: int = Field(default=0, ge=0, le=4)
    slots: list[int] = Field(default_factory=list, max_length=4)
    filename: str = Field(default="", max_length=46)
    leveling: bool = True
    timelapse: bool = False
    useIFS: bool = True


maintenance_until = 0.0


def send_job(data, d):
    j = load_job(data.job)
    need(j["printer"] == bound(), "Slice again for this printer")
    path = root / (j["id"] + ".gcode")
    upload = data.action != "start"
    need(j["state"] == ("ready" if upload else "stored"), "Unexpected queue state")
    need(engine.inspect(path, j["slots"])["hash"] == j["hash"], "File changed")
    assigned = printer.assign(j["slots"], d["slots"], data.slots, data.useIFS)
    settings = dict(assigned=assigned, leveling=data.leveling, timelapse=data.timelapse)
    if upload:
        label = data.filename.strip().removesuffix(".gcode") or "LD"
        need(
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,39}", label),
            "Use up to 40 letters, numbers, spaces, dashes or underscores.",
        )
        name = label + "-" + j["id"][:10] + ".gcode"
        update(j["id"], state="uploading", remote=name)
        try:
            printer.upload(cfg, j["slots"], name, path, **settings)
        except Invalid:
            update(j["id"], state="ready")
            raise
        except Exception:
            update(
                j["id"],
                state="unknown",
                reason="Upload unconfirmed. Check the printer.",
            )
            raise
        update(j["id"], state="stored", **settings)
        if data.action == "upload":
            return
    else:
        name = j["remote"]

    # Starting always checks the stored tool table and current IFS again.
    def mark_starting():
        spools = {str(s["slot"]): s["id"] for s in items("spool") if s["slot"]}
        put("settings", "pending", dict(id=j["id"], file=name, at=now()))
        update(j["id"], state="starting", spools=spools, **settings)

    try:
        printer.start(cfg, j["slots"], name, before_send=mark_starting, **settings)
    except Exception:
        # Verification failures leave a stored file. A lost reply after sending
        # must never make it possible to start the same file again blindly.
        if get("settings", "pending"):
            update(
                j["id"], state="unknown", reason="Start unconfirmed. Check the printer."
            )
        raise


@app.post("/api/action")
def command(data: Action):
    global maintenance_until
    with device:
        d = snapshot()
        need(
            data.confirmed and d["mode"] == "live" and policy["controls"],
            "Enable controls and confirm the action",
        )
        need(data.identity == state_id(d), "State changed. Refresh.")
        with storage:
            need(
                db.execute(
                    "INSERT OR IGNORE INTO requests VALUES(?)", (data.requestId,)
                ).rowcount,
                "Already submitted",
            )
        action = data.action
        if action in ("pause", "continue", "cancel"):
            need(
                active and load_job(active).get("remote") == d["printFileName"],
                "Active job not confirmed",
            )
            if action == "continue":
                need(
                    not load_job(active).get("locked"),
                    "Inspect and recover at the printer after cooldown",
                )
            printer.control(cfg, action, d["printFileName"])
        else:
            need(not active and not get("settings", "pending"), "Printer is busy")
            need(
                time.monotonic() >= maintenance_until,
                "Wait for the printer to respond.",
            )
            if action in ("load", "unload", "clear"):
                printer.maintenance(cfg, action, data.slot, d)
                maintenance_until = time.monotonic() + 5
            else:
                need(
                    action in ("upload", "start", "upload_print") and dispatch,
                    "Enable dispatch in Umbrel first.",
                )
                send_job(data, d)
        event(action.replace("_", " ").capitalize() + " requested. Check device state.")
        wake.set()
        return {"accepted": True}


@app.post("/api/share")
def share():
    with device:
        need(active and snapshot()["mode"] == "live", "A live print is required")
        token = secrets.token_urlsafe(32)
        put(
            "settings",
            "guest",
            dict(
                digest=hashlib.sha256(token.encode()).hexdigest(),
                expires=now() + 3600,
                job=active,
            ),
        )
        return {"token": token}


@app.delete("/api/share")
def revoke():
    remove("settings", "guest")
    return {}


@app.get("/guest")
def guest(req: Request):
    g = get("settings", "guest", {})
    token = req.headers.get("authorization", "").removeprefix("Bearer ")
    d = snapshot()
    if not (
        g
        and active
        and g["job"] == active
        and g["expires"] > now()
        and secrets.compare_digest(
            g["digest"], hashlib.sha256(token.encode()).hexdigest()
        )
    ):
        raise HTTPException(403, "Share expired or revoked")
    return {
        k: d.get(k)
        for k in (
            "status",
            "printLayer",
            "targetPrintLayer",
            "printProgress",
            "estimatedTime",
        )
    }


class Registration(BaseModel):
    url: str = Field(max_length=1000)
    publicKey: str = ""
    auth: str = ""


@app.post("/api/push")
def register(data: Registration):
    if data.url:
        u = urlsplit(data.url)
        need(
            u.scheme == "https"
            and u.netloc in os.getenv("PUSH_HOSTS", "ntfy.sh").split(",")
            and u.path.startswith("/"),
            "Distributor must be HTTPS and configured in PUSH_HOSTS",
        )
        need(
            re.fullmatch(r"[A-Za-z0-9+/]{87}=", data.publicKey)
            and re.fullmatch(r"[A-Za-z0-9+/]{22}==", data.auth),
            "Invalid endpoint registration",
        )
    vault("push", data.model_dump() if data.url else {})
    return {}


@app.post("/api/test-alert")
def test_alert():
    event("Layerdock test alert", True)
    return {}


app.mount("/", StaticFiles(directory=web, html=True), name="web")
