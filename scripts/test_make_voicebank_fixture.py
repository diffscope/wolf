"""Tests for scripts/make-voicebank-fixture.py.

The host flow tests load the generated voicebank through the real loader, so its declarations must
follow the schema the loader reads. In particular, the language map of a singer is part of its
exports. The generator is run against a minimal package tree so that this test does not depend on
the converted language packages.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
GENERATOR = HERE / "make-voicebank-fixture.py"


def write_converted_package(root: Path, name: str, asset: str, syllables: str,
                            identifier: str) -> None:
    package = root / name
    (package / "assets").mkdir(parents=True)
    (package / "assets" / asset).write_text(syllables, encoding="utf-8")
    (package / "desc.json").write_text(json.dumps({
        "$version": "1.0", "id": identifier, "version": "1.0.0.0",
        "compatVersion": "1.0.0.0"}), encoding="utf-8")


class VoicebankFixture(unittest.TestCase):
    def test_the_singer_language_map_lives_in_exports(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            packages = root / "packages"
            packages.mkdir()
            write_converted_package(packages, "wolf-lang-cmn", "ds-zh-pinyin-lite.txt",
                                    "wo\two\n", "wolf/lang-cmn")
            write_converted_package(packages, "wolf-lang-yue", "jyutping_dict.txt",
                                    "go\tgo\n", "wolf/lang/yue")
            output = root / "output"
            done = subprocess.run([sys.executable, str(GENERATOR), "--packages", str(packages),
                                   "--output", str(output)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            singer = json.loads(
                (output / "wolf-voicebank-zh" / "singers" / "zh" / "singer.json")
                .read_text(encoding="utf-8"))
            self.assertNotIn("languages", singer)
            self.assertNotIn("defaultLanguage", singer)
            exports = singer.get("exports")
            self.assertIsInstance(exports, dict)
            self.assertEqual(exports.get("languages"), {"cmn": "lang/cmn", "yue": "lang/yue"})
            self.assertEqual(exports.get("defaultLanguage"), "cmn")


if __name__ == "__main__":
    unittest.main()
