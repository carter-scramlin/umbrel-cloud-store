#!/usr/bin/env python3
"""Boot the actual packaged image and verify AD5X profile and persistent storage."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import sleep
from urllib.request import urlopen
import yaml

APP = Path(__file__).resolve().parents[1] / "cartercloud-trident"

with TemporaryDirectory(prefix="trident-smoke-") as directory:
    temp = Path(directory)
    (temp / "data").mkdir()
    compose = yaml.safe_load((APP / "docker-compose.yml").read_text())
    del compose["services"]["app_proxy"]
    compose["services"]["server"]["ports"] = ["127.0.0.1::8000"]
    for service in compose["services"].values():
        service["volumes"] = [v.replace("${APP_DATA_DIR}", str(temp)) for v in service.get("volumes", [])]
    path = temp / "compose.yml"
    path.write_text(yaml.safe_dump(compose))
    cmd = ["docker", "compose", "-p", "cartercloud-trident-smoke", "-f", str(path)]

    def run(*args):
        return subprocess.check_output(cmd + list(args), text=True).strip()

    def ready():
        base = "http://" + run("port", "server", "8000")
        for _ in range(60):
            try:
                with urlopen(base + "/healthz", timeout=3) as health:
                    if json.load(health).get("ok") is True:
                        with urlopen(base + "/", timeout=10) as home:
                            assert "trident" in home.read().decode().lower()
                        return
            except OSError:
                pass
            sleep(2)
        raise RuntimeError("Trident did not become healthy")

    try:
        run("config", "-q")
        run("up", "-d")
        ready()
        run("exec", "-T", "server", "test", "-r",
            "/opt/orcaslicer/resources/profiles/Flashforge/machine/Flashforge AD5X 0.4 nozzle.json")
        dirs = "/data/models /data/output /data/orcaslicer-datadir"
        run("exec", "-T", "server", "sh", "-ec",
            f'for directory in {dirs}; do echo persistent > "$directory/.umbrel-smoke"; done')
        run("up", "-d", "--force-recreate", "server")
        ready()
        run("exec", "-T", "server", "sh", "-ec",
            f'for directory in {dirs}; do test "$(cat "$directory/.umbrel-smoke")" = persistent; done')
        print("PASS: web UI, AD5X profile, and all three persistent paths")
    finally:
        try:
            print(run("logs", "--tail", "35"))
        finally:
            try:
                run("down", "--remove-orphans", "--volumes")
            finally:
                # The container UID may differ from the CI runner UID.
                if any((temp / "data").iterdir()):
                    helper = compose["services"]["permissions"]["image"]
                    subprocess.run(["docker", "run", "--rm", "--network", "none",
                                    "-v", f"{temp}/data:/data", helper, "sh", "-ec",
                                    "rm -rf /data/models /data/output /data/orcaslicer-datadir"],
                                   check=True)
