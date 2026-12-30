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
AD5X_REVISION = 6
# PR #190 shipped in v0.6.0; the current MCP adapter targets v0.6.7's native MCP API.
AD5X_UPSTREAM_VERSION = (0, 6, 7)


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


def install_mcp(source):
    server = source / "server"
    router = server / "http.go"
    handler = "underBasePath(c.BasePath, gzipJSON(s.middleware(revalidate(mux))))"
    hooked = "underBasePath(c.BasePath, s.carterMCP(gzipJSON(s.middleware(revalidate(mux)))))"
    # Reviewed upstream forms: old handler-only return and new lifecycle tuple.
    # Replace only the handler; keep the server and close callback unchanged.
    forms = (f"return {handler}", f"return s, {handler}, s.sends.close")
    lines = router.read_text().splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line.strip() in forms]
    if len(matches) != 1:
        raise RuntimeError("PancakeSlicer HTTP routing changed. Review the CarterCloud MCP hook.")
    i = matches[0]
    lines[i] = lines[i].replace(handler, hooked, 1)
    router.write_text("".join(lines))
    shutil.copyfile(APP / "mcp.go", server / "cartercloud_mcp.go")
    shutil.copyfile(APP / "mcp_test.go", server / "cartercloud_mcp_test.go")


def prepare_source(tag, source):
    if version(tag) < AD5X_UPSTREAM_VERSION:
        raise RuntimeError("PancakeSlicer v0.6.7 or newer is required for upstream AD5X and native MCP support.")
    # Deliberate upstream handoff, not a fallback after a failed patch.
    # Fail closed if the LAN options disappear; the packaged runtime check
    # also exercises the actual server and the separately installed MCP.
    # Go JSON tags may gain omitempty without changing their wire names.
    options = (source / "server/printers.go").read_text()
    for field in ("flashforge_ifs", "ifs_slots", "bed_leveling"):
        if not re.search(r'json:"' + re.escape(field) + r'(?:,omitempty)?"', options):
            raise RuntimeError("Review upstream AD5X support in server/printers.go before publishing.")
    required = {
        "server/printhost_flashforge.go": ('"materialMappings"', '"levelingBeforePrint"', '"useMatlStation"'),
        "web/src/components/SendDialog.tsx": ("flashforge_ifs", "ifs_slots", "bed_leveling"),
    }
    for name, markers in required.items():
        code = (source / name).read_text()
        if any(marker not in code for marker in markers):
            raise RuntimeError(f"Review upstream AD5X support in {name} before publishing.")
    print(f"Using native AD5X LAN support in {tag}")
    install_mcp(source)


def build_ad5x_image(tag, upstream_digest, image):
    target = tag.removeprefix("v")
    with tempfile.TemporaryDirectory(prefix="pancakeslicer-build-") as tmp:
        context = Path(tmp)
        source = context / "source"
        subprocess.run(["git", "clone", "--depth", "1", "--branch", tag, "--",
                        "https://github.com/ZimengXiong/PancakeSlicer.git", source], check=True)
        prepare_source(tag, source)
        shutil.rmtree(source / ".git")
        metadata = context / "metadata.json"
        subprocess.run(["docker", "buildx", "build", "--platform", "linux/amd64,linux/arm64",
                        "--push", "--tag", f"{image}:{target}-ad5x.{AD5X_REVISION}", "--file", APP / "Dockerfile.ad5x",
                        "--build-arg", f"UPSTREAM_IMAGE={IMAGE}:{target}@{upstream_digest}",
                        "--build-arg", f"RELEASE={target}+ad5x.{AD5X_REVISION}",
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
    current_base, _, current_overlay = current.partition("+ad5x.")
    if new < version(current_base):
        return False
    if new == version(current_base) and (not patched_image or int(current_overlay or "0") >= AD5X_REVISION):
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
        image_tag += f"-ad5x.{AD5X_REVISION}"
        published_version += f"+ad5x.{AD5X_REVISION}"
    compose_path = app / "docker-compose.yml"
    compose, count = re.subn(r'(?:' + re.escape(IMAGE) + r'|ghcr\.io/[a-z0-9-]+/pancakeslicer-ad5x):[^\s]+', f"{published_image}:{image_tag}@{digest}", compose_path.read_text())
    if count != 1:
        raise ValueError("Expected exactly one PancakeSlicer image")
    manifest = re.sub(r'^version: "[^"]+"$', f'version: "{published_version}"', manifest, flags=re.M)
    # A bounded, YAML-escaped summary keeps upstream text out of executable workflow code.
    notes = f"PancakeSlicer {target}. Release details: https://github.com/ZimengXiong/PancakeSlicer/releases/tag/{tag}"
    if patched_image:
        notes += " CarterCloud adds a local MCP endpoint for AD5X slicing and printing."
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
        print("No upstream or CarterCloud package update.")
