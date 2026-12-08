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
