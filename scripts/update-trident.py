#!/usr/bin/env python3
"""Prepare an Umbrel update for a stable, published Trident image."""
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen

APP = Path(__file__).resolve().parents[1] / "cartercloud-trident"
IMAGE = "mugenoesis/trident"
REPO = "https://github.com/mugenoesis/Trident"
REGISTRY = f"https://registry-1.docker.io/v2/{IMAGE}"
ACCEPT = ", ".join(
    ["application/vnd.oci.image.index.v1+json",
     "application/vnd.docker.distribution.manifest.list.v2+json",
     "application/vnd.oci.image.manifest.v1+json",
     "application/vnd.docker.distribution.manifest.v2+json"]
)
DIGEST = r"sha256:[0-9a-f]{64}"


def fetch(url, headers=None):
    req = Request(url, headers={"User-Agent": "CarterCloud-Trident", **(headers or {})})
    with urlopen(req, timeout=60) as response:
        return response.read()


def version(value):
    if not re.fullmatch(r"v?[0-9]+\.[0-9]+\.[0-9]+", value):
        raise ValueError(f"Not a stable semantic version: {value!r}")
    return tuple(map(int, value.removeprefix("v").split(".")))


def image_digest(tag):
    scope = f"repository:{IMAGE}:pull"
    token = json.loads(fetch(f"https://auth.docker.io/token?service=registry.docker.io&scope={scope}"))["token"]
    headers = {"Authorization": f"Bearer {token}", "Accept": ACCEPT}
    try:
        raw = fetch(f"{REGISTRY}/manifests/{tag}", headers)
    except HTTPError as error:
        if error.code == 404:
            return None  # GitHub release published before its Docker Hub tag
        raise
    manifest = json.loads(raw)
    if "manifests" in manifest:
        if not any(item.get("platform", {}).get("os") == "linux" and
                   item.get("platform", {}).get("architecture") == "amd64"
                   for item in manifest["manifests"]):
            raise ValueError("Release image index does not support linux/amd64")
    else:
        config_digest = manifest["config"]["digest"]
        if not re.fullmatch(DIGEST, config_digest):
            raise ValueError("Invalid config digest")
        config = json.loads(fetch(f"{REGISTRY}/blobs/{config_digest}", headers))
        if (config["os"], config["architecture"]) != ("linux", "amd64"):
            raise ValueError("Release image is not linux/amd64")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def replace_one(pattern, replacement, value):
    value, count = re.subn(pattern, lambda _: replacement, value, flags=re.M)
    if count != 1:
        raise ValueError(f"Expected one match for {pattern}, found {count}")
    return value


def update(release, app=APP, lookup=image_digest):
    if release.get("draft") or release.get("prerelease"):
        return False
    tag = release["tag_name"]
    target = tag.removeprefix("v")
    manifest_path = app / "umbrel-app.yml"
    compose_path = app / "docker-compose.yml"
    manifest = manifest_path.read_text()
    current = re.search(r'^version: "([^"]+)"$', manifest, re.M).group(1)
    if version(tag) <= version(current.split("+", 1)[0]):
        return False
    digest = lookup(target)
    if digest is None:
        print(f"Waiting for Docker Hub tag {target}.")
        return False
    if not re.fullmatch(DIGEST, digest):
        raise ValueError("Invalid image digest")
    compose = replace_one(r"^    image: &trident_image " + re.escape(IMAGE) + r":\S+$",
                          f"    image: &trident_image {IMAGE}:{target}@{digest}", compose_path.read_text())
    manifest = replace_one(r'^version: "[^"]+"$', f'version: "{target}"', manifest)
    notes = f"Trident Studio {target}. Release details: {REPO}/releases/tag/{tag}"
    manifest = replace_one(r"^releaseNotes: .*$", f"releaseNotes: {json.dumps(notes)}", manifest)
    compose_path.write_text(compose)
    manifest_path.write_text(manifest)
    print(f"Prepared Trident Studio {target} ({digest}).")
    return True


if __name__ == "__main__":
    headers = {}
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    release = json.loads(fetch("https://api.github.com/repos/mugenoesis/Trident/releases/latest", headers))
    changed = update(release)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            output.write(f"changed={str(changed).lower()}\n")
    if not changed:
        print("No ready, newer stable release.")
