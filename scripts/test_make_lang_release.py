"""Unit tests for scripts/make-lang-release.py.

The script deletes its output and verification directories before it writes anything. These tests
pin the path checks that keep those deletions away from the conversion output, the other sources
and the archive directory, and they keep the supported verification locations working.
"""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("make_lang_release",
                                              HERE / "make-lang-release.py")
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)

PACKAGE = "wolf-lang-zxx"
VERSION = "1.0.0.0"


class MakeLangReleasePathTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.converted = self.root / "converted"
        self.source = self.converted / PACKAGE
        self.source.mkdir(parents=True)
        (self.source / "desc.json").write_text(
            json.dumps({"id": "wolf/lang-zxx", "version": VERSION}), encoding="utf-8")
        self.out = self.root / "out"
        self.out.mkdir()
        self.write_sentinel(self.out)
        self.write_sentinel(self.source)

    def tearDown(self):
        self.temporary.cleanup()

    @staticmethod
    def write_sentinel(directory: Path, text: str = "keep") -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "sentinel.txt"
        path.write_text(text, encoding="utf-8")
        return path

    def run_release(self, verify: Path, extra=(), exclude=(), port=None):
        arguments = [
            "--converted", str(self.converted),
            "--out", str(self.out),
            "--bundle-version", VERSION,
            "--verify", str(verify),
            "--skip-checks",
        ]
        if extra:
            arguments += ["--extra", *[str(path) for path in extra]]
        if exclude:
            arguments += ["--exclude", *exclude]
        if port is not None:
            arguments += ["--port", str(port)]
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = release.main(arguments)
        return code, stderr.getvalue()

    def write_package(self, root: Path, directory: str, package_id: str,
                      version: str = VERSION, compat: str = None, dependencies=None) -> Path:
        package = root / directory
        package.mkdir(parents=True)
        desc = {"$version": "1.0", "id": package_id, "version": version}
        if compat is not None:
            desc["compatVersion"] = compat
        if dependencies is not None:
            desc["dependencies"] = dependencies
        (package / "desc.json").write_text(json.dumps(desc), encoding="utf-8")
        return package

    def assert_rejected_without_deleting(self, verify: Path, sentinels, extra=(), exclude=(),
                                         port=None, message=None):
        code, stderr = self.run_release(verify, extra, exclude, port)
        self.assertNotEqual(code, 0)
        self.assertIn("packaging aborted", stderr)
        if message is not None:
            self.assertIn(message, stderr)
        for sentinel in sentinels:
            self.assertTrue(sentinel.is_file(), f"{sentinel} was deleted")
        self.assertTrue((self.source / "desc.json").is_file())

    def test_verify_equal_to_converted_is_rejected_before_deleting(self):
        sentinel = self.write_sentinel(self.converted)
        self.assert_rejected_without_deleting(
            self.converted, [sentinel, self.source / "sentinel.txt", self.out / "sentinel.txt"])

    def test_verify_ancestor_of_converted_is_rejected_before_deleting(self):
        work = self.root / "work"
        verify = work
        converted = work / "converted"
        source = converted / PACKAGE
        source.mkdir(parents=True)
        (source / "desc.json").write_text(
            json.dumps({"id": "wolf/lang-zxx", "version": VERSION}), encoding="utf-8")
        sentinel = self.write_sentinel(verify)
        converted_sentinel = self.write_sentinel(source)
        out = self.root / "out"
        self.converted, self.source, self.out = converted, source, out
        self.assert_rejected_without_deleting(
            verify, [sentinel, converted_sentinel, self.out / "sentinel.txt"])

    def test_verify_inside_converted_is_supported(self):
        verify = self.converted / "verify"
        code, stderr = self.run_release(verify)
        self.assertEqual(code, 0, stderr)
        self.assertTrue((verify / PACKAGE / "desc.json").is_file())
        self.assertTrue((self.out / "manifest.json").is_file())
        self.assertTrue((self.source / "desc.json").is_file())

    def test_verify_inside_a_source_is_rejected_before_deleting(self):
        verify = self.source / "verify"
        sentinel = self.write_sentinel(verify)
        self.assert_rejected_without_deleting(
            verify, [sentinel, self.source / "sentinel.txt", self.out / "sentinel.txt"])

    def test_verify_equal_to_out_is_rejected_before_deleting(self):
        self.assert_rejected_without_deleting(
            self.out, [self.out / "sentinel.txt", self.source / "sentinel.txt"])

    def test_verify_ancestor_of_out_is_rejected_before_deleting(self):
        work = self.root / "work"
        out = work / "out"
        self.out = out
        verify = work
        sentinel = self.write_sentinel(verify)
        out_sentinel = self.write_sentinel(out)
        self.assert_rejected_without_deleting(
            verify, [sentinel, out_sentinel, self.source / "sentinel.txt"])

    def test_verify_inside_out_is_supported(self):
        verify = self.out / "verify"
        code, stderr = self.run_release(verify)
        self.assertEqual(code, 0, stderr)
        self.assertTrue((verify / PACKAGE / "desc.json").is_file())
        self.assertTrue((self.out / "manifest.json").is_file())

    def test_verify_in_an_independent_directory_is_supported(self):
        verify = self.root / "verify"
        code, stderr = self.run_release(verify)
        self.assertEqual(code, 0, stderr)
        self.assertTrue((verify / PACKAGE / "desc.json").is_file())
        self.assertTrue((self.out / "manifest.json").is_file())

    def test_out_containing_a_source_is_rejected_before_deleting(self):
        self.out = self.converted
        sentinel = self.write_sentinel(self.out)
        self.assert_rejected_without_deleting(
            self.root / "verify", [sentinel, self.source / "sentinel.txt"])

    def test_out_inside_a_source_is_rejected_before_deleting(self):
        self.out = self.source / "out"
        sentinel = self.write_sentinel(self.out)
        self.assert_rejected_without_deleting(
            self.root / "verify", [sentinel, self.source / "sentinel.txt"])

    def test_verify_overlapping_an_extra_source_is_rejected_before_deleting(self):
        extra = self.root / "extra" / PACKAGE
        extra.mkdir(parents=True)
        (extra / "desc.json").write_text(
            json.dumps({"id": "wolf/lang-zxx-extra", "version": VERSION}), encoding="utf-8")
        sentinel = self.write_sentinel(extra)
        self.assert_rejected_without_deleting(
            extra, [sentinel, self.source / "sentinel.txt", self.out / "sentinel.txt"],
            extra=[extra])

    def test_duplicate_package_id_is_rejected_before_deleting(self):
        duplicate = self.write_package(self.root / "extra", "duplicate", "wolf/lang-zxx",
                                       version="1.0.1.0")
        sentinel = self.write_sentinel(duplicate)
        self.assert_rejected_without_deleting(
            self.root / "verify",
            [sentinel, self.source / "sentinel.txt", self.out / "sentinel.txt"],
            extra=[duplicate], message="duplicate package id")

    def test_versions_with_and_without_the_fourth_component_share_an_identity(self):
        twin = self.write_package(self.root / "extra", "same-identity", "wolf/lang-zxx",
                                  version="1.0.0")
        sentinel = self.write_sentinel(twin)
        self.assert_rejected_without_deleting(
            self.root / "verify",
            [sentinel, self.source / "sentinel.txt", self.out / "sentinel.txt"],
            extra=[twin], message="duplicate package identity wolf/lang-zxx 1.0.0.0")

    def test_duplicate_suite_is_rejected_before_deleting(self):
        duplicate = self.write_package(self.root / "extra", "duplicate-suite",
                                       "vendor/lang-zxx", version=VERSION)
        sentinel = self.write_sentinel(duplicate)
        self.assert_rejected_without_deleting(
            self.root / "verify",
            [sentinel, self.source / "sentinel.txt", self.out / "sentinel.txt"],
            extra=[duplicate], message="duplicate suite zxx")

    def test_an_excluded_dependency_is_rejected_before_deleting(self):
        provider = self.write_package(self.root / "extra", "provider", "wolf/lang-provider")
        consumer = self.write_package(
            self.root / "extra", "consumer", "wolf/lang-consumer",
            dependencies=[{"id": "wolf/lang-provider", "version": VERSION}])
        provider_sentinel = self.write_sentinel(provider)
        consumer_sentinel = self.write_sentinel(consumer)
        self.assert_rejected_without_deleting(
            self.root / "verify",
            [provider_sentinel, consumer_sentinel, self.source / "sentinel.txt",
             self.out / "sentinel.txt"],
            extra=[provider, consumer], exclude=["wolf/lang-provider"],
            message="excluded by --exclude")

    def test_a_dependency_missing_from_the_packaged_set_is_rejected(self):
        consumer = self.write_package(
            self.root / "extra", "consumer", "wolf/lang-consumer",
            dependencies=[{"id": "wolf/lang-absent", "version": VERSION}])
        sentinel = self.write_sentinel(consumer)
        self.assert_rejected_without_deleting(
            self.root / "verify",
            [sentinel, self.source / "sentinel.txt", self.out / "sentinel.txt"],
            extra=[consumer], message="not in the packaged set")

    def test_versions_are_published_under_their_canonical_four_part_name(self):
        (self.source / "desc.json").write_text(
            json.dumps({"id": "wolf/lang-zxx", "version": "1.0.0"}), encoding="utf-8")
        code, stderr = self.run_release(self.root / "verify")
        self.assertEqual(code, 0, stderr)
        self.assertTrue((self.out / "wolf-lang-zxx-1.0.0.0.zip").is_file())
        manifest = json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["packages"][0]["file"], "wolf-lang-zxx-1.0.0.0.zip")
        self.assertEqual(manifest["packages"][0]["version"], "1.0.0.0")

    def test_port_rejects_changed_content_under_the_same_canonical_identity(self):
        (self.source / "desc.json").write_text(
            json.dumps({"id": "wolf/lang-zxx", "version": "1.0.0"}), encoding="utf-8")
        port = self.root / "port"
        port.mkdir()
        (port / "assets.cmake").write_text(
            'set(WOLF_LANG_PACKAGES_BUNDLE_VERSION "0.0.0.1")\n'
            'set(WOLF_LANG_ZXX_FILE "wolf-lang-zxx-1.0.0.0.zip")\n'
            'set(WOLF_LANG_ZXX_SHA512 "old")\n', encoding="utf-8")
        code, stderr = self.run_release(self.root / "verify", port=port)
        self.assertNotEqual(code, 0)
        self.assertIn("Raise the version", stderr)
        self.assertTrue((self.source / "sentinel.txt").is_file())


if __name__ == "__main__":
    unittest.main()
