#!/usr/bin/env python3
"""Publish stable releases only after their complete multi-architecture image exists."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "cartercloud-pancakeslicer"
IMAGE = "ghcr.io/zimengxiong/pancakeslicer"


def request(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "CarterCloud-PancakeSlicer", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as response:
        return response.read()


def version(value):
    if not re.fullmatch(r"v?\d+\.\d+\.\d+", value):
        raise ValueError(f"Not a stable version: {value!r}")
    return tuple(map(int, value.removeprefix("v").split(".")))


def registry_digest(repository, reference):
    token = json.loads(request(f"https://ghcr.io/token?service=ghcr.io&scope=repository:{repository}:pull"))["token"]
    raw = request(f"https://ghcr.io/v2/{repository}/manifests/{reference}", {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json",
    })
    index = json.loads(raw)
    platforms = {(m.get("platform", {}).get("os"), m.get("platform", {}).get("architecture")) for m in index.get("manifests", [])}
    if not {("linux", "amd64"), ("linux", "arm64")} <= platforms:
        raise ValueError("Release image must support both linux/amd64 and linux/arm64")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def image_digest(tag):
    return registry_digest(IMAGE.removeprefix("ghcr.io/"), tag)


def build_ad5x_image(tag, upstream_digest, image):
    target = tag.removeprefix("v")
    with tempfile.TemporaryDirectory(prefix="pancakeslicer-build-") as tmp:
        context = Path(tmp)
        source = context / "source"
        subprocess.run(["git", "clone", "--depth", "1", "--branch", tag, "--",
                        "https://github.com/ZimengXiong/PancakeSlicer.git", source], check=True)
        patch = APP / "ad5x.patch"
        subprocess.run(["git", "-C", source, "apply", "--check", patch], check=True)
        subprocess.run(["git", "-C", source, "apply", patch], check=True)
        shutil.rmtree(source / ".git")
        metadata = context / "metadata.json"
        subprocess.run(["docker", "buildx", "build", "--platform", "linux/amd64,linux/arm64",
                        "--push", "--tag", f"{image}:{target}-ad5x.1", "--file", APP / "Dockerfile.ad5x",
                        "--build-arg", f"UPSTREAM_IMAGE={IMAGE}:{target}@{upstream_digest}",
                        "--build-arg", f"RELEASE={target}+ad5x.1",
                        "--metadata-file", metadata, context], check=True)
        digest = json.loads(metadata.read_text())["containerimage.digest"]
        try:
            actual = registry_digest(image.removeprefix("ghcr.io/"), digest)
        except urllib.error.HTTPError as err:
            if err.code in (401, 403, 404):
                raise RuntimeError(f"{image} must be publicly pullable by Umbrel before it can be published to the store.") from err
            raise
        if actual != digest:
            raise ValueError("The public AD5X image digest does not match the build.")
        return digest


def update(release, digest_lookup=image_digest, app=APP, patched_image=None, patched_builder=build_ad5x_image):
    if release.get("draft") or release.get("prerelease"):
        return False
    tag = release["tag_name"]
    new = version(tag)
    manifest_path = app / "umbrel-app.yml"
    manifest = manifest_path.read_text()
    current = re.search(r'^version: "([^"]+)"$', manifest, re.M).group(1)
    current_base = current.partition("+")[0]
    if new < version(current_base) or new == version(current_base) and (not patched_image or "+ad5x." in current):
        return False
    if not patched_image and "+ad5x." in current:
        raise ValueError("The AD5X package requires a patched image.")
    target = tag.removeprefix("v")
    digest = digest_lookup(target)
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("Invalid image digest")
    published_image = IMAGE
    image_tag = target
    published_version = target
    if patched_image:
        if not re.fullmatch(r"ghcr\.io/[a-z0-9-]+/pancakeslicer-ad5x", patched_image):
            raise ValueError("Invalid AD5X image repository")
        digest = patched_builder(tag, digest, patched_image)
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError("Invalid AD5X image digest")
        published_image = patched_image
        image_tag += "-ad5x.1"
        published_version += "+ad5x.1"
    compose_path = app / "docker-compose.yml"
    compose, count = re.subn(r'(?:' + re.escape(IMAGE) + r'|ghcr\.io/[a-z0-9-]+/pancakeslicer-ad5x):[^\s]+', f"{published_image}:{image_tag}@{digest}", compose_path.read_text())
    if count != 1:
        raise ValueError("Expected exactly one PancakeSlicer image")
    manifest = re.sub(r'^version: "[^"]+"$', f'version: "{published_version}"', manifest, flags=re.M)
    # A bounded, YAML-escaped summary keeps upstream text out of executable workflow code.
    notes = f"PancakeSlicer {target}. Release details: https://github.com/ZimengXiong/PancakeSlicer/releases/tag/{tag}"
    manifest, count = re.subn(r'^releaseNotes:.*?(?=^developer:)', "releaseNotes: " + json.dumps(notes) + "\n", manifest, flags=re.M | re.S)
    if count != 1:
        raise ValueError("Expected one releaseNotes section")
    compose_path.write_text(compose)
    manifest_path.write_text(manifest)
    print(f"Prepared PancakeSlicer {target} ({digest})")
    return True


if __name__ == "__main__":
    headers = {}
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    release = json.loads(request("https://api.github.com/repos/ZimengXiong/PancakeSlicer/releases/latest", headers))
    changed = update(release, patched_image=os.environ.get("PANCAKESLICER_AD5X_IMAGE"))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            output.write(f"changed={str(changed).lower()}\n")
    if not changed:
        print("No newer stable release.")
