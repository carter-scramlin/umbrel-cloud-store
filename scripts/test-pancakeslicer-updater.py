#!/usr/bin/env python3
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import yaml

spec = importlib.util.spec_from_file_location("updater", Path(__file__).with_name("update-pancakeslicer.py"))
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)
DIGEST = "sha256:" + "a" * 64
PATCHED_DIGEST = "sha256:" + "b" * 64
PATCHED_IMAGE = "ghcr.io/carter-scramlin/pancakeslicer-ad5x"


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name)
        for name, content in {
            "server/printers.go": 'json:"flashforge_ifs" json:"ifs_slots" json:"bed_leveling"',
            "server/printhost_flashforge.go": '"materialMappings" "levelingBeforePrint" "useMatlStation"',
            "web/src/components/SendDialog.tsx": "flashforge_ifs ifs_slots bed_leveling",
        }.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

    def test_legacy_release_is_rejected_without_patching(self):
        with patch.object(updater.subprocess, "run") as run, patch.object(updater, "install_mcp") as mcp:
            with self.assertRaisesRegex(RuntimeError, "v0.6.7 or newer"):
                updater.prepare_source("v0.5.15", self.source)
            run.assert_not_called()
            mcp.assert_not_called()

    def test_native_ad5x_keeps_mcp_without_legacy_patch(self):
        for tag in ("v0.6.7", "v0.6.8", "v1.0.0"):
            with patch.object(updater.subprocess, "run") as run, patch.object(updater, "install_mcp") as mcp:
                updater.prepare_source(tag, self.source)
                run.assert_not_called()
                mcp.assert_called_once_with(self.source)

    def test_omitempty_json_tags_keep_ad5x(self):
        (self.source / "server/printers.go").write_text(
            'json:"flashforge_ifs,omitempty" json:"ifs_slots,omitempty" json:"bed_leveling,omitempty"')
        with patch.object(updater, "install_mcp") as mcp:
            updater.prepare_source("v0.6.7", self.source)
            mcp.assert_called_once_with(self.source)

    def test_json_tag_missing_or_changed_is_rejected(self):
        for tag in ('json:"ifs_slots_extra,omitempty"', 'json:"ifs_slots,string"', '"ifs_slots"'):
            (self.source / "server/printers.go").write_text(
                'json:"flashforge_ifs,omitempty" ' + tag + ' json:"bed_leveling,omitempty"')
            with self.assertRaisesRegex(RuntimeError, "Review upstream AD5X support"), patch.object(updater, "install_mcp") as mcp:
                updater.prepare_source("v0.6.7", self.source)
            mcp.assert_not_called()

    def test_mcp_hook_preserves_both_return_shapes(self):
        router = self.source / "server/http.go"
        handler = "underBasePath(c.BasePath, gzipJSON(s.middleware(revalidate(mux))))"
        hooked = "underBasePath(c.BasePath, s.carterMCP(gzipJSON(s.middleware(revalidate(mux)))))"
        for before, after in (
            (f"return {handler}", f"return {hooked}"),
            (f"return s, {handler}, s.sends.close", f"return s, {hooked}, s.sends.close"),
        ):
            router.write_text("func example() {\n\t" + before + "\n}\n")
            updater.install_mcp(self.source)
            self.assertEqual(router.read_text(), "func example() {\n\t" + after + "\n}\n")
            self.assertEqual((self.source / "server/cartercloud_mcp.go").read_bytes(),
                             (updater.APP / "mcp.go").read_bytes())
            self.assertEqual((self.source / "server/cartercloud_mcp_test.go").read_bytes(),
                             (updater.APP / "mcp_test.go").read_bytes())

    def test_mcp_hook_rejects_unreviewed_or_ambiguous_return(self):
        router = self.source / "server/http.go"
        handler = "underBasePath(c.BasePath, gzipJSON(s.middleware(revalidate(mux))))"
        for code in (
            f"return s, {handler}, unexpected.close\n",
            f"return {handler}\nreturn s, {handler}, s.sends.close\n",
        ):
            router.write_text(code)
            with self.assertRaisesRegex(RuntimeError, "HTTP routing changed"):
                updater.install_mcp(self.source)
            self.assertEqual(router.read_text(), code)
            self.assertFalse((self.source / "server/cartercloud_mcp.go").exists())

    def test_missing_upstream_ifs_blocks_packaging(self):
        (self.source / "web/src/components/SendDialog.tsx").write_text("bed_leveling")
        with patch.object(updater.subprocess, "run") as run, patch.object(updater, "install_mcp") as mcp:
            with self.assertRaisesRegex(RuntimeError, "Review upstream AD5X support"):
                updater.prepare_source("v0.6.7", self.source)
            run.assert_not_called()
            mcp.assert_not_called()


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = Path(self.tmp.name)
        self.manifest = self.app / "umbrel-app.yml"
        self.compose = self.app / "docker-compose.yml"
        self.current = "0.6.0"
        self.next = "0.6.7"
        self.seed(patched=True)

    def seed(self, patched, revision=updater.AD5X_REVISION):
        version = self.current + (f"+ad5x.{revision}" if patched else "")
        image = PATCHED_IMAGE if patched else updater.IMAGE
        tag = self.current + (f"-ad5x.{revision}" if patched else "")
        self.manifest.write_text(f'version: "{version}"\nreleaseNotes: "Old"\ndeveloper: PancakeSlicer\n')
        self.compose.write_text(f"services:\n  server:\n    image: {image}:{tag}@{DIGEST}\n")

    def snapshot(self):
        return self.manifest.read_bytes(), self.compose.read_bytes()

    def apply(self, tag=None, patched_image=PATCHED_IMAGE, **extra):
        with patch.object(updater, "image_digest", return_value=DIGEST) as lookup:
            with patch.object(updater, "build_ad5x_image", return_value=PATCHED_DIGEST) as builder:
                changed = updater.update(
                    {"tag_name": tag or "v" + self.next, **extra},
                    lookup, self.app, patched_image, builder)
                return changed, lookup, builder

    def assert_package(self, version, image):
        manifest = yaml.safe_load(self.manifest.read_text())
        compose = yaml.safe_load(self.compose.read_text())
        self.assertEqual(manifest["version"], version)
        self.assertIn("/releases/tag/v" + version.partition("+")[0], manifest["releaseNotes"])
        self.assertEqual(compose["services"]["server"]["image"], image)

    def test_new_release_keeps_ad5x_and_pins_patched_digest(self):
        changed, lookup, builder = self.apply()
        self.assertTrue(changed)
        lookup.assert_called_once_with(self.next)
        builder.assert_called_once_with("v" + self.next, DIGEST, PATCHED_IMAGE)
        self.assert_package(f"{self.next}+ad5x.{updater.AD5X_REVISION}", f"{PATCHED_IMAGE}:{self.next}-ad5x.{updater.AD5X_REVISION}@{PATCHED_DIGEST}")
        self.assertFalse(self.apply()[0])

    def test_same_old_draft_and_prerelease_do_not_change_files(self):
        before = self.snapshot()
        for tag, extra in [("v" + self.current, {}), ("v0.0.1", {}),
                           (None, {"draft": True}), (None, {"prerelease": True})]:
            changed, lookup, builder = self.apply(tag, **extra)
            self.assertFalse(changed)
            lookup.assert_not_called()
            builder.assert_not_called()
        self.assertEqual(before, self.snapshot())

    def test_plain_install_can_adopt_patch_without_new_upstream_version(self):
        self.seed(patched=False)
        self.assertTrue(self.apply("v" + self.current)[0])
        self.assert_package(f"{self.current}+ad5x.{updater.AD5X_REVISION}", f"{PATCHED_IMAGE}:{self.current}-ad5x.{updater.AD5X_REVISION}@{PATCHED_DIGEST}")

    def test_rebuild_same_upstream_release_for_new_overlay(self):
        self.seed(patched=True, revision=1)
        changed, _, builder = self.apply("v" + self.current)
        self.assertTrue(changed)
        builder.assert_called_once()
        self.assert_package(f"{self.current}+ad5x.{updater.AD5X_REVISION}",
                            f"{PATCHED_IMAGE}:{self.current}-ad5x.{updater.AD5X_REVISION}@{PATCHED_DIGEST}")

    def test_plain_install_can_track_upstream_without_patch(self):
        self.seed(patched=False)
        changed, _, builder = self.apply(patched_image=None)
        self.assertTrue(changed)
        builder.assert_not_called()
        self.assert_package(self.next, f"{updater.IMAGE}:{self.next}@{DIGEST}")

    def test_patched_install_must_not_fall_back_to_stock_image(self):
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "requires a patched image"):
            self.apply(patched_image=None)
        self.assertEqual(before, self.snapshot())

    def test_malformed_tag_rejected(self):
        with self.assertRaises(ValueError):
            self.apply("v1.0.0-rc1")

    def test_unavailable_image_leaves_both_files_unchanged(self):
        before = self.snapshot()
        with patch.object(updater, "build_ad5x_image") as builder:
            def missing(tag):
                raise ValueError("image not yet published")
            with self.assertRaisesRegex(ValueError, "not yet published"):
                updater.update({"tag_name": "v" + self.next}, missing, self.app, PATCHED_IMAGE, builder)
            builder.assert_not_called()
        self.assertEqual(before, self.snapshot())

    def test_failed_patch_build_leaves_installed_package_unchanged(self):
        before = self.snapshot()
        with patch.object(updater, "build_ad5x_image", side_effect=RuntimeError("patch no longer applies")) as builder:
            with self.assertRaisesRegex(RuntimeError, "patch no longer applies"):
                updater.update({"tag_name": "v" + self.next}, lambda _: DIGEST, self.app, PATCHED_IMAGE, builder)
        self.assertEqual(before, self.snapshot())

    def test_multiarchitecture_required(self):
        for arches, good in [(["amd64"], False), (["amd64", "arm64"], True)]:
            raw = json.dumps({"manifests": [{"platform": {"os": "linux", "architecture": arch}} for arch in arches]}).encode()
            with patch.object(updater, "request", side_effect=[b'{"token":"test"}', raw]):
                if good:
                    self.assertRegex(updater.image_digest("1.0.0"), r"^sha256:[0-9a-f]{64}$")
                else:
                    with self.assertRaises(ValueError):
                        updater.image_digest("1.0.0")


if __name__ == "__main__":
    unittest.main()
