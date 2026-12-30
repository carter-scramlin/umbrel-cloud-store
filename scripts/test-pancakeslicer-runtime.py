#!/usr/bin/env python3
"""Isolated Docker smoke/persistence check of the packaged services (not Umbrel UI)."""
import json
from pathlib import Path
import subprocess
import tempfile
import time
import uuid
import yaml

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix="pancakeslicer-test-") as tmp:
        tmp = Path(tmp)
        app = ROOT / "cartercloud-pancakeslicer"
        compose = yaml.safe_load((app / "docker-compose.yml").read_text())
        manifest = yaml.safe_load((app / "umbrel-app.yml").read_text())
        version = tuple(map(int, manifest["version"].partition("+")[0].split(".")))
        del compose["services"]["app_proxy"]
        env = compose["services"]["server"]["environment"]
        smoke_host = "pancakeslicer-smoke.test"
        tailscale_dns = "umbrel.carter-test.ts.net"
        mcp_token = "mcp-smoke-" + uuid.uuid4().hex
        if int(manifest["version"].partition("+ad5x.")[2] or "0") >= 2:
            env["PANCAKE_MCP_TOKEN"] = mcp_token
        env["ORCA_WEB_ALLOWED_HOSTS"] += f",{smoke_host},{tailscale_dns}"
        for service in compose["services"].values():
            service["volumes"] = [v.replace("${APP_DATA_DIR}", str(tmp)) for v in service.get("volumes", [])]
        path = tmp / "compose.yml"
        path.write_text(yaml.safe_dump(compose))
        cmd = ["docker", "compose", "-p", "pancakeslicer-smoke", "-f", str(path)]

        def run(*args):
            return subprocess.check_output([*cmd, *args], text=True).strip()

        client_image = "python:3.13-alpine@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e"
        client = """import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
path, payload, host, expected = sys.argv[1:]
headers = {'Host': host, 'X-Forwarded-Host': host, 'X-Forwarded-Proto': 'https'}
if payload:
    headers.update({'Content-Type': 'application/json', 'Origin': 'https://' + host})
req = Request('http://server:6868' + path, data=payload.encode() if payload else None,
              method='PUT' if payload else 'GET', headers=headers)
try:
    with urlopen(req, timeout=30) as response:
        status, body = response.status, response.read()
except HTTPError as error:
    status, body = error.code, error.read()
if (expected and status != int(expected)) or (not expected and not 200 <= status < 300):
    sys.exit(f"{host}{path}: expected HTTP {expected or '2xx'}, got {status}: {body[:350]!r}")
sys.stdout.buffer.write(body)
"""

        def request(route, payload="", host=None, expected=""):
            return subprocess.check_output([
                "docker", "run", "--rm", "--network", "pancakeslicer-smoke_default",
                client_image, "python", "-c", client, route, payload, host or smoke_host, str(expected),
            ])

        def check_mcp():
            check = """import base64
import hashlib
import json
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

base = "http://cartercloud-pancakeslicer-mcp:6868/mcp"
token = sys.argv[1]
native_ad5x = sys.argv[2] == "true"

def post(path="", data=None, key=token, code=200, origin=None, host=None):
    if isinstance(data, bytes):
        content_type = "application/octet-stream"
    else:
        content_type, data = "application/json", json.dumps(data).encode()
    headers = {"Content-Type": content_type, "Accept": "application/json, text/event-stream"}
    if key:
        headers["Authorization"] = "Bearer " + key
    if origin:
        headers["Origin"] = origin
    if host:
        headers["Host"] = host
    try:
        with urlopen(Request(base + path, data=data, headers=headers), timeout=60) as response:
            status, output = response.status, response.read()
    except HTTPError as err:
        status, output = err.code, err.read()
    assert status == code, (status, output[:350])
    return json.loads(output) if output and status < 400 else None

def rpc(method, params=None, **kwargs):
    return post(data={"jsonrpc":"2.0", "id":1, "method":method, "params":params or {}}, **kwargs)

def tool(name, args=None):
    return rpc("tools/call", {"name":name, "arguments":args or {}})["result"]

rpc("ping", key="", code=401)
rpc("ping", origin="http://example.test", code=403)
rpc("ping", host="umbrel.local:8389", code=403)
init = rpc("initialize", {"protocolVersion":"2025-11-25"})["result"]
assert init["protocolVersion"] == "2025-11-25", init
post(data={"jsonrpc":"2.0", "method":"notifications/initialized"}, code=202)
tools = {item["name"] for item in rpc("tools/list")["result"]["tools"]}
assert {"slice_model","send_job","get_transfer","printer_status"} <= tools, tools
health = json.loads(tool("status")["content"][0]["text"])
assert health["health"]["artifact_state"] == "qualified", health
blob = b"pancakeslicer MCP upload smoke test"
assert post("/models", data=blob, code=201)["sha256"] == hashlib.sha256(blob).hexdigest()
blocked = tool("send_job", {"printer":"test-printer", "job_id":"test-job", "start":True})
assert blocked["isError"] and "confirmation" in blocked["content"][0]["text"], blocked
invalid = tool("slice_model", {"printer":"Flashforge AD5X", "model_name":"../model.stl",
                               "model_base64":base64.b64encode(blob).decode()})
assert invalid["isError"] and "plain filename" in invalid["content"][0]["text"], invalid
vertices = [(0,0,0),(10,0,0),(10,10,0),(0,10,0),(0,0,10),(10,0,10),(10,10,10),(0,10,10)]
triangles = [(0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),(1,2,6),(1,6,5),
             (2,3,7),(2,7,6),(3,0,4),(3,4,7)]
model = bytes(80) + struct.pack("<I", len(triangles))
for a, b, c in triangles:
    model += struct.pack("<12fH", 0,0,0,*vertices[a],*vertices[b],*vertices[c],0)
model_sha = post("/models", data=model, code=201)["sha256"]
result = tool("slice_model", {"printer":"Flashforge AD5X 0.4 nozzle", "model_name":"cube.stl",
                              "model_sha256":model_sha, "wait_seconds":30})
assert not result.get("isError"), result
slice_view = json.loads(result["content"][0]["text"])
assert slice_view["state"] == "done" and slice_view["result"]["bytes"] > 0, slice_view
readback = tool("get_job", {"job_id":slice_view["id"]})
assert not readback.get("isError"), readback
job = json.loads(readback["content"][0]["text"])
assert job["id"] == slice_view["id"] and job["state"] == "done" and job["result"]["bytes"] > 0, job

uploads = []
class Printer(BaseHTTPRequestHandler):
    def do_POST(self):
        payload = self.rfile.read(int(self.headers["Content-Length"]))
        reply = {"code": 0, "detail": {"matlStationInfo": {"slotInfos": [
            {"slotId": 2, "hasFilament": 1, "materialName": "PLA", "materialColor": "#112233"}
        ]}}}
        if self.path == "/uploadGcode":
            uploads.append((self.headers["printNow"], self.headers["levelingBeforePrint"],
                            self.headers["useMatlStation"], self.headers["materialMappings"],
                            b"gcodeFile" in payload))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())

mock = ThreadingHTTPServer(("0.0.0.0", 8898), Printer)
threading.Thread(target=mock.serve_forever, daemon=True).start()
def app_request(path, value=None):
    headers = {"Host":"umbrel.local:8389", "Content-Type":"application/json"}
    req = Request("http://server:6868" + path, headers=headers,
                  data=json.dumps(value).encode() if value is not None else None,
                  method="PUT" if value is not None else "GET")
    try:
        with urlopen(req, timeout=15) as response:
            return json.load(response)
    except HTTPError as err:
        raise AssertionError((path, err.code, err.read().decode())) from err

library = app_request("/api/library")["document"]
library["printers"].append({"id":"profile:mcp-test", "revision":0, "name":"MCP test AD5X",
                            "vendor":"Flashforge", "model":"Flashforge AD5X", "slots":[],
                            "nozzles":[{"variant":"Flashforge AD5X 0.4 nozzle","diameter":0.4}]})
app_request("/api/library", {"operationId":"mcp-smoke-profile",
                              "expectedRevision":library["revision"], "document":library})
connection = {"kind":"flashforge", "name":"MCP test AD5X", "host":"pancakeslicer-mcp-smoke-printer",
              "serial":"SNAD5XMCP01", "access_code":"fixture123"}
saved = app_request("/api/printer-connections/profile:mcp-test", connection)
assert saved["has_secret"], saved
def send_and_check(options, outcome, headers, mappings):
    before = len(uploads)
    args = {"job_id":slice_view["id"], "printer":"MCP test AD5X", "confirm":True, **options}
    sent = tool("send_job", args)
    assert not sent.get("isError"), sent
    transfer_id = json.loads(sent["content"][0]["text"])["id"]
    for _ in range(50):
        result = tool("get_transfer", {"job_id":slice_view["id"]})
        assert not result.get("isError"), result
        transfer = json.loads(result["content"][0]["text"])
        if transfer["id"] == transfer_id and transfer["state"] not in ("uploading", "starting"):
            break
        time.sleep(0.2)
    assert transfer["id"] == transfer_id and transfer["state"] == "done" and transfer["outcome"] == outcome, transfer
    assert len(uploads) == before + 1 and uploads[-1][:3] == headers and uploads[-1][4], uploads
    actual = json.loads(base64.b64decode(uploads[-1][3]))
    assert [(row["toolId"], row["slotId"]) for row in actual] == mappings, actual
    # Transfer completion is recorded just before the printer's busy lock is released.
    time.sleep(0.5)

if native_ad5x:
    send_and_check({"start":False, "ifs_slots":{"0":2}}, "uploaded", ("false","false","false"), [])
    send_and_check({"start":True, "flashforge_ifs":False, "bed_leveling":False},
                   "printing", ("true","false","false"), [])
    print("PASS: native AD5X upload-only and explicit IFS/leveling off")
send_and_check({"start":True, "ifs_slots":{"0":2}}, "printing", ("true","true","true"), [(0, 2)])
print("PASS: MCP authentication, AD5X slicing, mock LAN print start, leveling, and IFS mapping")
"""
            subprocess.run([
                "docker", "run", "--rm", "--network", "pancakeslicer-smoke_default",
                "--name", "pancakeslicer-mcp-smoke-printer", client_image, "python", "-c", check, mcp_token,
                str(version >= (0, 6, 0)).lower(),
            ], check=True)

        def ready():
            for _ in range(90):
                try:
                    health = json.loads(request("/api/healthz"))
                    if health.get("artifact_state") == "qualified":
                        return
                except subprocess.CalledProcessError:
                    pass
                time.sleep(2)
            raise RuntimeError("PancakeSlicer failed to become ready")

        try:
            run("up", "-d")
            ready()
            for host in ("umbrel.local:8389", "umbrel:8389", "192.168.1.20:8389",
                         "100.64.12.34:8389", f"{tailscale_dns}:8389"):
                assert json.loads(request("/api/healthz", host=host)).get("artifact_state") == "qualified", host
            if version >= (0, 5, 14):
                for host in ("server:6868", "not-allowed.example:8389"):
                    request("/api/healthz", host=host, expected=421)
                print("PASS: Umbrel LAN and Tailscale Host headers accepted; unlisted hosts rejected")
            for route, minimum in [("/", 500), ("/profiles/BBL/Bambu%20Lab%20A1%20mini_cover.png", 1000), ("/profiles/BBL/bbl-3dp-A1M.stl", 1000)]:
                assert len(request(route)) >= minimum, route
            if env.get("PANCAKE_MCP_TOKEN") == mcp_token:
                check_mcp()
            browser_host = "umbrel.local:8389"
            value = json.loads(request("/api/preferences", host=browser_host))
            document = {"theme": "dark", "carterCloudPersistenceCheck": True}
            payload = {"operationId": str(uuid.uuid4()), "expectedRevision": value.get("revision", 0), "document": document}
            request("/api/preferences", json.dumps(payload), host=browser_host)
            run("up", "-d", "--force-recreate")
            ready()
            saved = json.loads(request("/api/preferences"))
            assert saved["document"] == document, saved
            print("PASS: qualified engine, web UI, printer profile assets, preferences write, and persistence after recreation")
        finally:
            print(run("logs", "--tail", "30"))
            run("down", "--remove-orphans")
            # The nonroot image owns its bind mount; use the helper to clean only test data.
            helper = compose["services"]["permissions"]["image"]
            subprocess.run(["docker", "run", "--rm", "--network", "none", "-v", f"{tmp}/data:/data", helper, "sh", "-ec", "rm -rf /data/* /data/.[!.]* /data/..?*"], check=True)


if __name__ == "__main__":
    main()
