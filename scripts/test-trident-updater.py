#!/usr/bin/env python3
"""Test release selection, pinning and metadata changes without the network."""
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import importlib.util

spec = importlib.util.spec_from_file_location("updater", Path(__file__).with_name("update-trident.py"))
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)

with TemporaryDirectory() as temp:
    app = Path(temp)
    names = ("umbrel-app.yml", "docker-compose.yml")
    for name in names:
        copyfile(updater.APP / name, app / name)

    def snapshot():
        return [(app / name).read_text() for name in names]

    baseline = snapshot()
    current = baseline[0].split('version: "', 1)[1].split('"')[0].split("+", 1)[0]
    next_tag = f"{updater.version(current)[0]+1}.0.0"
    release = {"tag_name": f"v{next_tag}"}

    def not_called(_):
        raise AssertionError("Image lookup called for a non-update")

    for not_new in [{"tag_name": current}, {"tag_name": "0.0.0"},
                    {**release, "draft": True}, {**release, "prerelease": True}]:
        assert not updater.update(not_new, app, not_called)
    assert not updater.update(release, app, lambda _: None)
    try:
        updater.update(release, app, lambda _: "bad digest")
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted a malformed digest")
    assert snapshot() == baseline

    digest = "sha256:" + "a" * 64

    def lookup(tag):
        assert tag == next_tag
        return digest

    assert updater.update(release, app, lookup)
    manifest, compose = snapshot()
    assert f'version: "{next_tag}"' in manifest
    assert f"/releases/tag/v{next_tag}" in manifest
    assert f"mugenoesis/trident:{next_tag}@{digest}" in compose
    assert not updater.update(release, app, not_called)

print("PASS: stable release selection, missing image, digest validation, version and image pin bump")
