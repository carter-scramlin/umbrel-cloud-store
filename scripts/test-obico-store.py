"""Validate both listings. --runtime is for a fresh, disposable Docker runner."""

import http.cookiejar
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = "cartercloud-obico"
SLICE = BASE + "-jusprin"
PORTS = {BASE: 8398, SLICE: 8399}


def run(*cmd, env=None, capture=False, check=True):
    return subprocess.run(
        cmd,
        env=env,
        check=check,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


class App:
    def __init__(self, app, tmp, network):
        self.name = app
        self.port = PORTS[app]
        self.url = f"http://127.0.0.1:{self.port}"
        self.password = secrets.token_hex(32)
        folder = ROOT / app
        data = tmp / app
        (data / "data").mkdir(parents=True)
        self.env = dict(
            os.environ,
            APP_PASSWORD=self.password,
            APP_DATA_DIR=str(data),
            DEVICE_DOMAIN_NAME="umbrel.local",
        )
        manifest = yaml.safe_load((folder / "umbrel-app.yml").read_text())
        assert manifest["id"] == app and manifest["port"] == self.port
        assert (
            manifest["deterministicPassword"]
            and manifest["storage"]["dataRoot"] == "data"
        )
        # Umbrel supplies an app_proxy image only while resolving gateway settings.
        proxy = data / "gateway.yml"
        proxy.write_text("services: {app_proxy: {image: app-proxy-config-only}}")
        rendered = json.loads(
            run(
                "docker",
                "compose",
                "-p",
                app,
                "-f",
                str(proxy),
                "-f",
                str(folder / "docker-compose.yml"),
                "config",
                "--format",
                "json",
                env=self.env,
                capture=True,
            )
        )
        services = rendered["services"]
        gateway = services["app_proxy"]["environment"]
        assert gateway["APP_HOST"] == app + "_server_1"
        assert (
            str(gateway["APP_PORT"]) == "3334" and gateway["PROXY_AUTH_ADD"] == "false"
        )
        server = services["server"]
        assert server["environment"]["OBICO_SITE_DOMAIN"] == f"umbrel.local:{self.port}"
        assert server["environment"]["OBICO_INITIAL_PASSWORD"] == self.password
        assert "ml_api" not in server["depends_on"]
        for name, svc in services.items():
            if name == "app_proxy":
                continue
            assert re.search("@sha256:[0-9a-f]{64}$", svc["image"])
            for mount in svc.get("volumes", []):
                assert Path(mount["source"]).is_relative_to(data / "data")
            if name != "server":
                assert "default" not in svc.get("networks", {})
        if app == BASE:
            assert "slicing" not in services and "flashforge" not in services
            assert "thespaghettidetective/obico-web" in server["image"]
        else:
            assert services["slicing"]["network_mode"] == "none"
            agent = services["flashforge"]["environment"]
            assert (
                agent["ENABLE_PRINTER_ACTIONS"]
                == agent["ENABLE_UPLOAD_ONLY"]
                == "false"
            )
        # Emulate Umbrel's service names and shared network. Use localhost ports
        # only in this test instead of running the host's umbrella gateway.
        compose = yaml.safe_load((folder / "docker-compose.yml").read_text())
        compose["services"].pop("app_proxy")
        for key, svc in compose["services"].items():
            svc["container_name"] = f"{app}_{key}_1"
        compose["services"]["server"]["ports"] = [f"127.0.0.1:{self.port}:3334"]
        compose["networks"]["default"] = {"external": True, "name": network}
        path = data / "runtime.yml"
        path.write_text(json.dumps(compose))
        self.cmd = ["docker", "compose", "-p", app, "-f", str(path)]
        self.dc("config", "--quiet")
        print("Checked", app, self.port, gateway["APP_HOST"])

    def dc(self, *args, **kw):
        return run(*self.cmd, *args, env=self.env, **kw)

    def start(self, *services):
        self.dc("up", "--wait", "--wait-timeout", "420", *services)

    def login(self, browser):
        login = self.url + "/accounts/login/"
        with browser.open(login, timeout=20) as page:
            token = re.search(
                r'name="csrfmiddlewaretoken" value="([^"]+)"', page.read().decode()
            )
        assert token, self.name
        form = urllib.parse.urlencode(
            dict(
                login="root@example.com",
                password=self.password,
                csrfmiddlewaretoken=token[1],
            )
        ).encode()
        with browser.open(
            urllib.request.Request(login, data=form, headers={"Origin": self.url}),
            timeout=30,
        ) as response:
            assert "/accounts/login/" not in response.url, (
                "Login failed for " + self.name
            )
        self.check(browser)

    def check(self, browser):
        with browser.open(self.url + "/printers/", timeout=30) as page:
            assert page.status == 200 and "/accounts/login/" not in page.url, self.name
        if self.name == SLICE:
            with browser.open(
                self.url + "/api/v1/slicing/profiles/", timeout=20
            ) as response:
                assert json.load(response)["healthy"]
        print(self.name, "authenticated dashboard OK")


def main():
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        network = "obico-qa-" + secrets.token_hex(5)
        apps = [App(name, tmp, network) for name in PORTS]
        if "--runtime" not in sys.argv:
            return
        assert (
            os.getenv("GITHUB_ACTIONS") == "true"
            and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
        )
        assert not run(
            "docker", "ps", "-aq", "--filter", "name=cartercloud-obico", capture=True
        )
        run("docker", "network", "create", network)
        try:
            # Exercise dashboard startup without an ML service, then add it.
            apps[0].start("server", "tasks")
            browser = urllib.request.build_opener(
                urllib.request.ProxyHandler({}),
                urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            )
            apps[0].login(browser)
            apps[0].start()
            apps[1].start()
            apps[1].login(browser)
            for app in apps:
                app.check(browser)
                app.dc(
                    "exec",
                    "-T",
                    "server",
                    "python",
                    "-c",
                    "import urllib.request; assert urllib.request.urlopen('http://obico-ml:3333/hc/',timeout=10).status==200",
                )
            apps[0].dc("restart", "server")
            apps[0].start()
            for app in apps:
                app.check(browser)
        except Exception:
            for app in apps:
                app.dc("ps", "-a", check=False)
                app.dc("logs", "--tail", "50", "server", "ml_api", check=False)
            raise
        finally:
            for app in apps:
                app.dc("down", "-v", check=False)
            run("docker", "network", "rm", network, check=False)
            # Root-owned test files live only in this disposable runner directory.
            run("sudo", "chown", "-R", f"{os.getuid()}:{os.getgid()}", str(tmp))


if __name__ == "__main__":
    main()
