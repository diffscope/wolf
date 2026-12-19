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

    def run_release(self, verify: Path, extra=()):
        arguments = [
            "--converted", str(self.converted),
            "--out", str(self.out),
            "--bundle-version", VERSION,
            "--verify", str(verify),
            "--skip-checks",
        ]
        if extra:
            arguments += ["--extra", *[str(path) for path in extra]]
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = release.main(arguments)
        return code, stderr.getvalue()

    def assert_rejected_without_deleting(self, verify: Path, sentinels, extra=()):
        code, stderr = self.run_release(verify, extra)
        self.assertNotEqual(code, 0)
        self.assertIn("packaging aborted", stderr)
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


if __name__ == "__main__":
    unittest.main()
