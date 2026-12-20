"""This module tests check-declarations.py, the package lint, and the definitions it shares.

The lint is the last check on a declaration before a release. These tests therefore pin the set of
packages that the lint rejects, using the test packages that scripts/make-test-fixtures.py
generates. The loader's verdict on each of those packages is recorded in
src/tests/auto/loader-verdicts.json, which test_LinguistLoad checks against the loader itself. The
lint must reject every package the loader rejects, except the packages that the record lists
together with a reason the lint cannot detect. The package shipped with this repository must pass
without errors or warnings. The tests are run with python -m unittest discover -s scripts -p
"test_*.py".
"""

import atexit
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from declarations import is_package_id, parse_version, split_ref

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parent
VERDICTS = REPOSITORY / "src" / "tests" / "auto" / "loader-verdicts.json"


def generated_fixtures() -> Path:
    """Generates the test fixture packages into a temporary directory and returns it."""
    spec = importlib.util.spec_from_file_location("make_test_fixtures",
                                                  HERE / "make-test-fixtures.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root = Path(tempfile.mkdtemp(prefix="wolf-test-fixtures-"))
    atexit.register(shutil.rmtree, root, True)
    module.write_tree(root)
    return root


def fixture_packages() -> Path:
    """Returns the directory with the test fixture packages.

    WOLF_TEST_FIXTURES_SOURCE selects a generated directory, which the build passes through the
    ctest environment. Without it the packages are generated here, so that these tests keep working
    in a tree in which the generator has not been run.
    """
    override = os.environ.get("WOLF_TEST_FIXTURES_SOURCE")
    if override:
        root = Path(override)
        if not (root / "singer-ok" / "desc.json").is_file():
            raise SystemExit(f"WOLF_TEST_FIXTURES_SOURCE holds no fixture packages: {root}")
        return root
    return generated_fixtures()


FIXTURES = fixture_packages()
if not FIXTURES.is_dir() or not any(FIXTURES.iterdir()):
    raise SystemExit(f"the test fixture packages are missing from {FIXTURES}")

# Packages the loader accepts and the lint refuses, each for a rule the lint enforces on purpose.
STRICTER_THAN_THE_LOADER = {
    # A singer language routed to a module that is not a linguist. The loader refuses it only when a
    # linguist provider is loaded in the same transaction, which this package does not cause.
    "singer-inference-route": [],
    # A singer language handle outside the ISO 639-3 grammar. The loader's singer language reader
    # requires only a non-empty key and checks that the role exists; it applies no handle grammar
    # to the map key, so the lint rejects a malformed key directly instead of leaving it to a
    # later language comparison.
    "singer-language-handle": [],
}


def lint(*packages):
    return subprocess.run([sys.executable, str(HERE / "check-declarations.py"),
                           *[str(p) for p in packages]],
                          capture_output=True, text=True)


def package_path(name):
    """Returns the path of the named test package or package shipped with the repository."""
    # The package this repository ships is one of the generated packages, so one root answers
    # for both.
    for root in (FIXTURES,):
        if (root / name / "desc.json").is_file():
            return root / name
    raise FileNotFoundError(name)


def load_lint_module():
    spec = importlib.util.spec_from_file_location("check_declarations",
                                                  HERE / "check-declarations.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def s2p_package(root: Path, name: str, variant: str, table=None) -> Path:
    """Writes a minimal package whose only inference declaration is an S2P declaration, and returns
    it.

    The declaration names table.tsv next to itself, as the loader resolves a relative table path
    against the directory of the declaration. \a table is written as the given text, byte for byte,
    and omitted entirely if it is None.
    """
    package = root / name
    (package / "inferences" / "s2p").mkdir(parents=True)
    (package / "desc.json").write_text(json.dumps({
        "$version": "1.0", "id": f"wolf/test-{name}", "version": "1.0.0.0",
        "compatVersion": "1.0.0.0", "runtimeLevel": 1,
        "contributions": {
            "inference": [{"id": "s2p", "path": "./inferences/s2p/inference.json"}],
        }}))
    (package / "inferences" / "s2p" / "inference.json").write_text(json.dumps({
        "interface": "org.openvpi.wolf.inference.S2P", "level": 1, "variant": variant,
        "exports": {"languages": [{"language": "eng", "scheme": "arpabet"}]},
        "configuration": {"file": "table.tsv"}}))
    if table is not None:
        # Written as bytes, because the reading of the loader strips a byte order mark and a
        # carriage return, and a text mode write would not keep both.
        (package / "inferences" / "s2p" / "table.tsv").write_bytes(table.encode("utf-8"))
    return package


def chain_package(root: Path, name: str, configuration, exports=None) -> Path:
    """Writes a minimal package whose only inference declaration is a pipe-chain, and returns it.

    The configuration is written as given, so a test can supply both valid steps and malformed
    shapes. \a exports replaces the default language declaration when it is given.
    """
    package = root / name
    (package / "inferences" / "g2p").mkdir(parents=True)
    (package / "desc.json").write_text(json.dumps({
        "$version": "1.0", "id": f"wolf/test-{name}", "version": "1.0.0.0",
        "runtimeLevel": 1,
        "contributions": {
            "inference": [{"id": "g2p", "path": "./inferences/g2p/inference.json"}],
        }}))
    if exports is None:
        exports = {"languages": [{"language": "eng", "scheme": "arpabet"}]}
    (package / "inferences" / "g2p" / "inference.json").write_text(json.dumps({
        "interface": "org.openvpi.wolf.inference.G2P", "level": 1, "variant": "pipe-chain",
        "exports": exports, "configuration": configuration}))
    return package


def minimal_package(root: Path, name: str, package_id: str = None, version: str = "1.0.0.0",
                    compat: str = None, dependencies=None) -> Path:
    """Writes a package with only a desc.json and returns it."""
    package = root / name
    package.mkdir(parents=True)
    desc = {
        "$version": "1.0", "id": package_id or f"wolf/test-{name}",
        "version": version, "runtimeLevel": 1,
    }
    if compat is not None:
        desc["compatVersion"] = compat
    if dependencies is not None:
        desc["dependencies"] = dependencies
    (package / "desc.json").write_text(json.dumps(desc))
    return package


def singer_package(root: Path, name: str, exports=None, imports=None) -> Path:
    """Writes a minimal package whose only declaration is a stub singer, and returns it.

    \a exports is written when it is not None, so a caller can also leave the key out. \a imports
    defaults to one linguist role named lang/a.
    """
    package = root / name
    (package / "singers" / "s").mkdir(parents=True)
    (package / "desc.json").write_text(json.dumps({
        "$version": "1.0", "id": f"wolf/test-{name}", "version": "1.0.0.0",
        "runtimeLevel": 1,
        "contributions": {
            "singer": [{"id": "s", "path": "./singers/s/singer.json"}],
        }}))
    declaration = {
        "interface": "org.openvpi.wolf.test.Singer", "level": 1, "variant": "stub",
        "imports": imports if imports is not None else [{"role": "lang/a", "ref": ":linguist/x"}],
    }
    if exports is not None:
        declaration["exports"] = exports
    (package / "singers" / "s" / "singer.json").write_text(json.dumps(declaration))
    return package


def linguist_package(root: Path, name: str, exports) -> Path:
    """Writes a minimal package whose only declaration is a valid linguist, and returns it.

    The g2p import names a contribution that is not present, which the lint skips because the
    target is unresolved. That keeps the test focused on the exports block of the linguist.
    """
    package = root / name
    (package / "linguists" / "x").mkdir(parents=True)
    (package / "desc.json").write_text(json.dumps({
        "$version": "1.0", "id": f"wolf/test-{name}", "version": "1.0.0.0",
        "runtimeLevel": 1,
        "contributions": {
            "linguist": [{"id": "zxx-passthrough", "path": "./linguists/x/linguist.json"}],
        }}))
    (package / "linguists" / "x" / "linguist.json").write_text(json.dumps({
        "interface": "org.openvpi.wolf.linguist.WolfLinguist", "level": 1, "variant": "wolf",
        "language": "zxx", "scheme": "passthrough", "exports": exports,
        "configuration": {},
        "imports": [{"role": "linguist/g2p", "ref": ":inference/g"}]}))
    return package


def cross_package_linguist(root: Path, name: str, target: str, exports,
                           dependency_version="1.0.0.0") -> Path:
    """Writes a minimal linguist package whose G2P import points at another package.

    \a target is the package id of the G2P package, whose contribution is named g2p. The language
    pair is the one that chain_package declares, so that only the openSet rule under test can
    produce a finding.
    """
    package = root / name
    (package / "linguists" / "x").mkdir(parents=True)
    desc = {
        "$version": "1.0", "id": f"wolf/test-{name}", "version": "1.0.0.0",
        "runtimeLevel": 1,
        "contributions": {
            "linguist": [{"id": "eng-arpabet", "path": "./linguists/x/linguist.json"}],
        },
    }
    if dependency_version is not None:
        desc["dependencies"] = [{"id": target, "version": dependency_version}]
    (package / "desc.json").write_text(json.dumps(desc))
    (package / "linguists" / "x" / "linguist.json").write_text(json.dumps({
        "interface": "org.openvpi.wolf.linguist.WolfLinguist", "level": 1, "variant": "wolf",
        "language": "eng", "scheme": "arpabet", "exports": exports,
        "configuration": {},
        "imports": [{"role": "linguist/g2p", "ref": f"{target}:inference/g2p"}]}))
    return package


def stricter_package(root: Path, name: str) -> Path:
    """Returns the package for one STRICTER_THAN_THE_LOADER entry.

    A generated fixture is used as it is. A rule whose package is not worth a permanent fixture
    is built in \a root instead, because that package has to stay out of loader-verdicts.json:
    the loader verdicts record packages opened by the C++ tests, and only generated fixtures have
    such a record.
    """
    if (FIXTURES / name / "desc.json").is_file():
        return FIXTURES / name
    if name == "singer-language-handle":
        return singer_package(root, name, {"languages": {"cmnx": "lang/a"},
                                           "defaultLanguage": "cmnx"})
    raise FileNotFoundError(name)


class Lint(unittest.TestCase):
    def test_the_shipped_package_passes_clean(self):
        # The package this repository ships is generated with the fixtures, because the repository
        # carries the declarations of scripts/make-test-fixtures.py rather than package artifacts.
        result = lint(FIXTURES / "wolf-lang-zxx")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 error(s), 0 warning(s)", result.stdout)

    def test_a_good_singer_passes(self):
        result = lint(FIXTURES / "singer-ok")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_singer_language_map_belongs_in_exports(self):
        """The loader reads the language map from the singer exports. A map at the declaration root
        or in configuration is ignored by the loader, so the lint rejects it."""
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch) / "singer"
            (root / "singers" / "s").mkdir(parents=True)
            (root / "desc.json").write_text(json.dumps({
                "$version": "1.0", "id": "wolf/test-singer-map", "version": "1.0.0.0",
                "runtimeLevel": 1,
                "contributions": {
                    "singer": [{"id": "s", "path": "./singers/s/singer.json"}],
                }}))
            (root / "singers" / "s" / "singer.json").write_text(json.dumps({
                "interface": "org.openvpi.wolf.test.Singer", "level": 1, "variant": "stub",
                "languages": {"cmn": "lang/a"}, "defaultLanguage": "cmn",
                "imports": [{"role": "lang/a", "ref": ":linguist/x"}]}))
            result = lint(root)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("languages belongs in exports", result.stdout)
            self.assertIn("defaultLanguage belongs in exports", result.stdout)

    def test_every_package_the_loader_refuses_is_refused(self):
        """Checks that the lint rejects every package that the loader rejects, if the reason is
        detectable from the declarations."""
        record = json.loads(VERDICTS.read_text(encoding="utf-8"))
        self.assertTrue(record["refused"])
        for name, details in record["refused"].items():
            with self.subTest(package=name):
                companions = [package_path(other) for other in details.get("lintWith", [])]
                result = lint(package_path(name), *companions)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("error:", result.stdout)

    def test_every_package_the_loader_accepts_passes_the_lint(self):
        """Checks that the lint accepts every package the loader accepts."""
        record = json.loads(VERDICTS.read_text(encoding="utf-8"))
        self.assertTrue(record["accepted"])
        for name in record["accepted"]:
            if name in STRICTER_THAN_THE_LOADER:
                # These packages are accepted by the loader but intentionally rejected by the lint.
                continue
            with self.subTest(package=name):
                result = lint(package_path(name))
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_every_test_package_has_a_recorded_verdict(self):
        record = json.loads(VERDICTS.read_text(encoding="utf-8"))
        recorded = set(record["refused"]) | set(record["refusedByTheLoaderOnly"]) | set(
            record["accepted"])
        present = {path.name for path in FIXTURES.iterdir() if (path / "desc.json").is_file()}
        self.assertEqual(present, recorded)

    def test_packages_the_lint_refuses_beyond_the_loader(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            for name, companions in STRICTER_THAN_THE_LOADER.items():
                with self.subTest(package=name):
                    result = lint(stricter_package(root, name),
                                  *map(package_path, companions))
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_singer_language_handle_must_be_an_iso_code(self):
        with tempfile.TemporaryDirectory() as scratch:
            package = singer_package(Path(scratch), "singer-handle",
                                     {"languages": {"cmnx": "lang/a"},
                                      "defaultLanguage": "cmnx"})
            result = lint(package)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("language handle 'cmnx' is not an ISO 639-3 code", result.stdout)

    def test_a_singer_exports_map_follows_the_loader(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            cases = {
                "default-only": ({"defaultLanguage": "cmn"},
                                 "defaultLanguage is not a key of languages"),
                "default-number": ({"defaultLanguage": 7},
                                   "defaultLanguage must be a string"),
                "exports-array": ([], "exports must be an object"),
                "languages-not-object": ({"languages": ["cmn"]},
                                         "languages must map language handles to import roles"),
                "role-not-string": ({"languages": {"cmn": 7}},
                                    "languages must map language handles to import roles"),
                "role-missing": ({"languages": {"cmn": "lang/b"}, "defaultLanguage": "cmn"},
                                 "nonexistent import role"),
            }
            for name, (exports, expected) in cases.items():
                with self.subTest(case=name):
                    result = lint(singer_package(root, name, exports))
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(expected, result.stdout)
            accepted = {
                "exports-absent": None,
                "exports-empty": {},
                "languages-empty": {"languages": {}},
                "valid": {"languages": {"cmn": "lang/a"}, "defaultLanguage": "cmn"},
            }
            for name, exports in accepted.items():
                with self.subTest(case=name):
                    result = lint(singer_package(root, name, exports))
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("0 error(s)", result.stdout)

    def test_a_string_set_given_by_path_is_read_like_the_loader(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            cases = {
                "duplicate": (["a", "a"], "entries must be unique"),
                "empty-entry": (["a", ""], "entries must be nonempty strings"),
                "not-array": ({"a": 1}, "must be an array or a path to one"),
                "invalid-json": ("not json", "does not contain valid JSON"),
            }
            for name, (content, expected) in cases.items():
                with self.subTest(case=name):
                    package = linguist_package(root, f"phonemes-{name}",
                                               {"phonemes": "list.json", "openSet": True})
                    path = package / "linguists" / "x" / "list.json"
                    path.write_text(content if isinstance(content, str) else json.dumps(content))
                    result = lint(package)
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(expected, result.stdout)
            result = lint(linguist_package(root, "phonemes-missing",
                                           {"phonemes": "nope.json", "openSet": True}))
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("exports.phonemes file not found", result.stdout)
            valid = linguist_package(root, "phonemes-valid",
                                     {"phonemes": "list.json", "openSet": True})
            (valid / "linguists" / "x" / "list.json").write_text(json.dumps(["a", "b"]))
            result = lint(valid)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("0 error(s)", result.stdout)

            chain = {"formatVersion": 1, "steps": [
                {"step": "fallback",
                 "params": {"useOriginal": False, "defaultPronunciation": "a"}}]}
            symbol_cases = {
                "symbols-missing": (None, "exports.symbols file not found"),
                "symbols-duplicate": (["a", "a"], "entries must be unique"),
            }
            for name, (content, expected) in symbol_cases.items():
                with self.subTest(case=name):
                    exports = {"languages": [{"language": "eng", "scheme": "arpabet"}],
                               "symbols": ("missing-symbols.json" if content is None
                                           else "symbols.json")}
                    package = chain_package(root, name, chain, exports)
                    if content is not None:
                        (package / "inferences" / "g2p" / "symbols.json").write_text(
                            json.dumps(content))
                    result = lint(package)
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(expected, result.stdout)
            valid = chain_package(root, "symbols-valid", chain, {
                "languages": [{"language": "eng", "scheme": "arpabet"}],
                "symbols": "symbols.json"})
            (valid / "inferences" / "g2p" / "symbols.json").write_text(json.dumps(["a", "b"]))
            result = lint(valid)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("0 error(s)", result.stdout)

    def test_a_linguist_role_target_must_have_the_expected_contract_level(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            for name, level in (("level-1", 1), ("level-2", 2)):
                with self.subTest(level=level):
                    package = root / name
                    (package / "linguists" / "x").mkdir(parents=True)
                    (package / "inferences" / "g").mkdir(parents=True)
                    (package / "desc.json").write_text(json.dumps({
                        "$version": "1.0", "id": f"wolf/test-{name}", "version": "1.0.0.0",
                        "runtimeLevel": 1,
                        "contributions": {
                            "linguist": [{"id": "zxx-passthrough",
                                          "path": "./linguists/x/linguist.json"}],
                            "inference": [{"id": "g", "path": "./inferences/g/inference.json"}],
                        }}))
                    (package / "inferences" / "g" / "inference.json").write_text(json.dumps({
                        "interface": "org.openvpi.wolf.inference.G2P", "level": level,
                        "variant": "pipe-chain",
                        "exports": {"languages": [{"language": "zxx", "scheme": "passthrough"}]},
                        "configuration": {"formatVersion": 1, "steps": [
                            {"step": "fallback",
                             "params": {"useOriginal": False,
                                        "defaultPronunciation": "a"}}]}}))
                    (package / "linguists" / "x" / "linguist.json").write_text(json.dumps({
                        "interface": "org.openvpi.wolf.linguist.WolfLinguist", "level": 1,
                        "variant": "wolf", "language": "zxx", "scheme": "passthrough",
                        "exports": {"phonemes": []}, "configuration": {},
                        "imports": [{"role": "linguist/g2p", "ref": ":inference/g"}]}))
                    result = lint(package)
                    if level == 1:
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertIn("0 error(s)", result.stdout)
                    else:
                        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertIn("contract identity", result.stdout)
                        self.assertIn("incompatible contract", result.stdout)

    def test_an_unbounded_cross_package_g2p_requires_open_set(self):
        """A linguist's openSet follows the chain of the G2P it imports even when that chain lives
        in another package among the packages given on the command line.
        """
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            configurations = {
                "default-original": {"formatVersion": 1, "steps": [
                    {"step": "fallback", "params": {}}]},
                "explicit-original": {"formatVersion": 1, "steps": [
                    {"step": "fallback", "params": {"useOriginal": True}}]},
                "open-set": {"formatVersion": 1, "steps": [
                    {"step": "fallback", "params": {"useOriginal": True}}]},
                "bounded": {"formatVersion": 1, "steps": [
                    {"step": "fallback",
                     "params": {"useOriginal": False, "defaultPronunciation": "a"}}]},
            }
            cases = {
                "default-original": {"phonemes": []},
                "explicit-original": {"phonemes": []},
                "open-set": {"phonemes": [], "openSet": True},
                "bounded": {"phonemes": []},
            }
            for name, configuration in configurations.items():
                with self.subTest(case=name):
                    chain = chain_package(root, f"chain-{name}", configuration)
                    target = json.loads((chain / "desc.json").read_text(encoding="utf-8"))["id"]
                    linguist = cross_package_linguist(root, f"linguist-{name}", target,
                                                      cases[name])
                    result = lint(chain, linguist)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    if name in ("default-original", "explicit-original"):
                        self.assertIn("cannot be complete; declare openSet", result.stdout)
                        self.assertEqual(result.stdout.count("warning:"), 1,
                                         result.stdout + result.stderr)
                    else:
                        self.assertIn("0 error(s), 0 warning(s)", result.stdout)
            # The target package exists on disk but is not among the packages given on the command
            # line, so the chain is not resolved and no warning is guessed.
            with self.subTest(case="target-not-given"):
                target = json.loads(
                    (root / "chain-explicit-original" / "desc.json").read_text(
                        encoding="utf-8"))["id"]
                linguist = cross_package_linguist(root, "linguist-target-missing", target,
                                                  {"phonemes": []})
                result = lint(linguist)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("0 error(s), 0 warning(s)", result.stdout)

    def test_a_g2p_target_without_languages_is_reported_as_a_warning(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            bounded = {"formatVersion": 1, "steps": [
                {"step": "fallback",
                 "params": {"useOriginal": False, "defaultPronunciation": "a"}}]}
            chain = chain_package(root, "target-no-languages", bounded, exports={})
            target = json.loads((chain / "desc.json").read_text(encoding="utf-8"))["id"]
            linguist = cross_package_linguist(root, "linguist-no-languages", target,
                                              {"phonemes": []})
            result = lint(chain, linguist)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("declaration declares no exports.languages", result.stdout)
            self.assertIn("no consumer can check its language pair statically", result.stdout)
            self.assertEqual(result.stdout.count("warning:"), 1, result.stdout + result.stderr)

    def test_a_version_component_must_fit_a_signed_int(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            cases = {
                "overflow": ("4294967296.0.0.0", "version is not representable"),
                "component-overflow": ("1.4294967296", "version is not representable"),
                "int-max": ("2147483647.0.0.0", None),
            }
            for name, (version, expected) in cases.items():
                with self.subTest(case=name):
                    package = root / name
                    package.mkdir()
                    (package / "desc.json").write_text(json.dumps({
                        "$version": "1.0", "id": f"wolf/test-{name}", "version": version,
                        "runtimeLevel": 1}))
                    result = lint(package)
                    if expected is None:
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertIn("0 error(s)", result.stdout)
                    else:
                        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertIn(expected, result.stdout)
            package = root / "dependency-overflow"
            package.mkdir()
            (package / "desc.json").write_text(json.dumps({
                "$version": "1.0", "id": "wolf/test-dependency-overflow", "version": "1.0.0.0",
                "runtimeLevel": 1,
                "dependencies": [{"id": "wolf/test-target",
                                  "version": "4294967296.0.0.0"}]}))
            result = lint(package)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("version is not representable", result.stdout)

    def test_a_pipe_chain_configuration_rejects_unknown_top_level_keys(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            valid = {"formatVersion": 1, "steps": [
                {"step": "fallback",
                 "params": {"useOriginal": False, "defaultPronunciation": "a"}}]}
            result = lint(chain_package(root, "known-keys", valid))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("0 error(s)", result.stdout)
            result = lint(chain_package(root, "unknown-key", {**valid, "unexpected": 1}))
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("unknown chain configuration key: unexpected", result.stdout)
            result = lint(FIXTURES / "pinyin-rollback")
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("unknown chain configuration key: thisKeyDoesNotExist", result.stdout)

    def test_a_dependency_target_must_fall_within_a_candidate_interval(self):
        result = lint(FIXTURES / "compat-consumer", FIXTURES / "compat-provider")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 error(s)", result.stdout)
        result = lint(FIXTURES / "compat-consumer-too-new", FIXTURES / "compat-provider")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("1.0.0.4", result.stdout)
        self.assertIn("[1.0.0.0, 1.0.0.3]", result.stdout)

    def test_a_dependency_below_the_floor_is_rejected(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            provider = minimal_package(root, "floor-provider",
                                       package_id="wolf/test-floor-provider",
                                       version="1.0.0.3", compat="1.0.0.2")
            consumer = minimal_package(
                root, "floor-consumer", package_id="wolf/test-floor-consumer",
                dependencies=[{"id": "wolf/test-floor-provider", "version": "1.0.0.1"}])
            result = lint(consumer, provider)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("depends on wolf/test-floor-provider 1.0.0.1", result.stdout)
            self.assertIn("[1.0.0.2, 1.0.0.3]", result.stdout)

    def test_a_dependency_passes_if_any_candidate_interval_covers_it(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            old = minimal_package(root, "multi-old", package_id="wolf/test-multi-floor",
                                  version="1.0.0.1", compat="1.0.0.0")
            new = minimal_package(root, "multi-new", package_id="wolf/test-multi-floor",
                                  version="1.0.0.3", compat="1.0.0.2")
            consumer = minimal_package(
                root, "multi-consumer", package_id="wolf/test-multi-consumer",
                dependencies=[{"id": "wolf/test-multi-floor", "version": "1.0.0.1"}])
            result = lint(consumer, old, new)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("0 error(s)", result.stdout)
            self.assertIn("0 warning(s)", result.stdout)

    def test_cross_package_refs_follow_the_declared_dependency(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            bounded = {"formatVersion": 1, "steps": [
                {"step": "fallback",
                 "params": {"useOriginal": False, "defaultPronunciation": "a"}}]}
            unbounded = {"formatVersion": 1, "steps": [
                {"step": "fallback", "params": {"useOriginal": True}}]}
            with self.subTest(case="undeclared"):
                chain = chain_package(root, "undeclared-target", bounded)
                target = json.loads((chain / "desc.json").read_text(encoding="utf-8"))["id"]
                linguist = cross_package_linguist(root, "undeclared-linguist", target,
                                                  {"phonemes": []}, dependency_version=None)
                result = lint(chain, linguist)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("module import references an undeclared dependency", result.stdout)
            old = chain_package(root, "target-old", bounded)
            new = chain_package(root, "target-new", unbounded)
            package_id = json.loads((old / "desc.json").read_text(encoding="utf-8"))["id"]
            for package, version, compat in ((old, "1.0.0.1", "1.0.0.0"),
                                             (new, "1.0.0.3", "1.0.0.2")):
                desc = json.loads((package / "desc.json").read_text(encoding="utf-8"))
                desc["id"] = package_id
                desc["version"] = version
                desc["compatVersion"] = compat
                (package / "desc.json").write_text(json.dumps(desc))
            with self.subTest(case="interval-selects-candidate"):
                linguist = cross_package_linguist(root, "interval-old-linguist", package_id,
                                                  {"phonemes": []},
                                                  dependency_version="1.0.0.1")
                result = lint(old, new, linguist)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertNotIn("cannot be complete; declare openSet", result.stdout)
                linguist = cross_package_linguist(root, "interval-new-linguist", package_id,
                                                  {"phonemes": []},
                                                  dependency_version="1.0.0.2")
                result = lint(old, new, linguist)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("cannot be complete; declare openSet", result.stdout)
                self.assertEqual(result.stdout.count("warning:"), 1,
                                 result.stdout + result.stderr)
            low = chain_package(root, "highest-low", bounded)
            high = chain_package(root, "highest-high", unbounded)
            highest_id = json.loads((low / "desc.json").read_text(encoding="utf-8"))["id"]
            for package, version in ((low, "1.0.0.1"), (high, "1.0.0.2")):
                desc = json.loads((package / "desc.json").read_text(encoding="utf-8"))
                desc["id"] = highest_id
                desc["version"] = version
                desc["compatVersion"] = "1.0.0.0"
                (package / "desc.json").write_text(json.dumps(desc))
            with self.subTest(case="highest-version-wins"):
                linguist = cross_package_linguist(root, "highest-linguist", highest_id,
                                                  {"phonemes": []},
                                                  dependency_version="1.0.0.0")
                result = lint(high, low, linguist)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("cannot be complete; declare openSet", result.stdout)
                self.assertEqual(result.stdout.count("warning:"), 1,
                                 result.stdout + result.stderr)

    def test_dependency_declarations_follow_the_loader(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            cases = [
                ("not-array", "wolf/test-dep-not-array",
                 {"id": "wolf/other", "version": "1.0.0.0"},
                 "dependencies must be an array"),
                ("unknown-field", "wolf/test-dep-unknown-field",
                 [{"id": "wolf/other", "version": "1.0.0.0", "extra": True}],
                 "unknown dependency field 'extra'"),
                ("duplicate-id", "wolf/test-dep-duplicate-id",
                 [{"id": "wolf/other", "version": "1.0.0.0"},
                  {"id": "wolf/other", "version": "1.0.0.1"}],
                 "dependencies contains a duplicate id"),
                ("self-dependency", "wolf/test-dep-self",
                 [{"id": "wolf/test-dep-self", "version": "1.0.0.0"}],
                 "a package must not depend on itself"),
            ]
            for name, package_id, dependencies, expected in cases:
                with self.subTest(case=name):
                    package = minimal_package(root, name, package_id=package_id,
                                              dependencies=dependencies)
                    result = lint(package)
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(expected, result.stdout)

    def test_an_unknown_role_is_an_error(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch) / "roles"
            (root / "linguists" / "x").mkdir(parents=True)
            (root / "inferences" / "g").mkdir(parents=True)
            (root / "desc.json").write_text(json.dumps({
                "$version": "1.0", "id": "wolf/test-roles", "version": "1.0.0.0",
                "runtimeLevel": 1,
                "contributions": {
                    "linguist": [{"id": "zxx-passthrough", "path": "./linguists/x/linguist.json"}],
                    "inference": [{"id": "g", "path": "./inferences/g/inference.json"}],
                }}))
            (root / "inferences" / "g" / "inference.json").write_text(json.dumps({
                "interface": "org.openvpi.wolf.inference.G2P", "level": 1,
                "variant": "stub-miscount", "configuration": {}}))
            (root / "linguists" / "x" / "linguist.json").write_text(json.dumps({
                "interface": "org.openvpi.wolf.linguist.WolfLinguist", "level": 1,
                "variant": "wolf", "language": "zxx", "scheme": "passthrough",
                "exports": {"phonemes": [], "openSet": True}, "configuration": {},
                "imports": [{"role": "linguist/g2p", "ref": ":inference/g"},
                            {"role": "linguist/onsets", "ref": ":inference/g"}]}))
            result = lint(root)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("linguist/onsets", result.stdout)

    def test_a_role_must_lead_to_its_contract(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch) / "target"
            (root / "linguists" / "x").mkdir(parents=True)
            (root / "inferences" / "g").mkdir(parents=True)
            (root / "desc.json").write_text(json.dumps({
                "$version": "1.0", "id": "wolf/test-target", "version": "1.0.0.0",
                "runtimeLevel": 1,
                "contributions": {
                    "linguist": [{"id": "zxx-passthrough", "path": "./linguists/x/linguist.json"}],
                    "inference": [{"id": "g", "path": "./inferences/g/inference.json"}],
                }}))
            (root / "inferences" / "g" / "inference.json").write_text(json.dumps({
                "interface": "org.openvpi.wolf.inference.S2P", "level": 1,
                "variant": "direct", "configuration": {}}))
            (root / "linguists" / "x" / "linguist.json").write_text(json.dumps({
                "interface": "org.openvpi.wolf.linguist.WolfLinguist", "level": 1,
                "variant": "wolf", "language": "zxx", "scheme": "passthrough",
                "exports": {"phonemes": []}, "configuration": {},
                "imports": [{"role": "linguist/g2p", "ref": ":inference/g"}]}))
            result = lint(root)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("org.openvpi.wolf.inference.G2P", result.stdout)

    def test_a_pipe_chain_verify_step_must_have_entries(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            cases = {
                "missing": ({"formatVersion": 1, "steps": [
                    {"step": "verify", "params": {}}]}, "entries"),
                "missing-params": ({"formatVersion": 1, "steps": [
                    {"step": "verify"}]}, "entries"),
                "not-an-array": ({"formatVersion": 1, "steps": [
                    {"step": "verify", "params": {"entries": {}}}]}, "entries"),
                "disabled-missing": ({"formatVersion": 1, "steps": [
                    {"step": "verify", "enabled": False, "params": {}}]}, "entries"),
                "unknown-param": ({"formatVersion": 1, "steps": [
                    {"step": "verify", "params": {"entries": [], "bogus": 1}}]}, "bogus"),
            }
            for name, (configuration, needle) in cases.items():
                with self.subTest(case=name):
                    result = lint(chain_package(root, name, configuration))
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(needle, result.stdout)

    def test_a_pipe_chain_model_batch_size_must_fit_an_int(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            for index, value in enumerate([0, -1, 2147483648, 1.5, "1", True, None]):
                with self.subTest(batchSize=value):
                    result = lint(chain_package(root, f"batch-{index}", {
                        "formatVersion": 1,
                        "steps": [{"step": "model",
                                   "params": {"role": "backend", "batchSize": value}}]}))
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("batchSize", result.stdout)
            for name, params in {
                "absent": {"role": "backend"},
                "one": {"role": "backend", "batchSize": 1},
                "int-max": {"role": "backend", "batchSize": 2147483647},
            }.items():
                with self.subTest(case=name):
                    result = lint(chain_package(root, f"batch-ok-{name}", {
                        "formatVersion": 1,
                        "steps": [{"step": "model", "params": params}]}))
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("0 error(s)", result.stdout)

    def test_a_pipe_chain_empty_verify_entries_is_accepted(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            for name, configuration in {
                "empty-entries": {"formatVersion": 1, "steps": [
                    {"step": "verify", "params": {"entries": []}}]},
                "disabled-verify": {"formatVersion": 1, "steps": [
                    {"step": "verify", "enabled": False, "params": {"entries": []}},
                    {"step": "fallback", "params": {"useOriginal": True}}]},
            }.items():
                with self.subTest(case=name):
                    result = lint(chain_package(root, name, configuration))
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("0 error(s)", result.stdout)

    def test_a_pipe_chain_dict_step_requires_known_params(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            for name, (params, needle) in {
                "missing-file": ({}, "file"),
                "empty-file": ({"file": ""}, "file"),
                "unknown-param": ({"file": "dict.tsv", "bogus": 1}, "bogus"),
            }.items():
                with self.subTest(case=name):
                    result = lint(chain_package(root, name, {
                        "formatVersion": 1,
                        "steps": [{"step": "dict", "params": params}]}))
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(needle, result.stdout)

    def test_the_chain_configuration_fixtures_have_the_expected_lint_results(self):
        with self.subTest(package="chain-verify-missing-entries"):
            result = lint(FIXTURES / "chain-verify-missing-entries")
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("entries", result.stdout)
        with self.subTest(package="chain-batch-size-overflow"):
            result = lint(FIXTURES / "chain-batch-size-overflow")
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("batchSize", result.stdout)
        with self.subTest(package="chain-verify-empty-entries"):
            result = lint(FIXTURES / "chain-verify-empty-entries")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("0 error(s)", result.stdout)

    def test_a_malformed_chain_configuration_is_reported_not_raised(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            cases = {
                "configuration-not-object": [],
                "steps-not-array": {"formatVersion": 1, "steps": {}},
                "step-not-object": {"formatVersion": 1, "steps": ["verify"]},
                "params-not-object": {"formatVersion": 1, "steps": [
                    {"step": "verify", "params": []},
                    {"step": "model", "params": "backend"},
                ]},
            }
            for name, configuration in cases.items():
                with self.subTest(case=name):
                    result = lint(chain_package(root, name, configuration))
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertNotIn("Traceback", result.stdout)

    def test_a_table_that_only_keeps_symbols_is_reported(self):
        """A dict or mapping table whose every row keeps the symbols of its key contradicts the
        separate pronunciation layer that the name of its variant reports (variants guide §3.2).

        The criterion is the one the loader applies, not Python's own whitespace rule: the loader
        splits on the ASCII space alone and drops the empty pieces. A row whose key holds two spaces
        and whose value holds one therefore keeps the symbols of its key, and the first case below
        pins that, because the previous criterion of this lint let it pass silently.
        """
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            # The dict table also exercises the reading rules of the loader: a byte order mark, CR
            # line endings, a blank line and rows of a shape the loader rejects. None of those is a
            # finding of its own, because the loader is the one that reports them.
            cases = {
                "identity-dict": ("dict", "\ufeffx\tx\r\na b\ta b\r\n\r\nno-tab-here\r\n\tz\r\n"),
                "identity-mapping": ("mapping", "p\tp\nk\tk\n"),
                # The value holds one space where the key holds two.
                "collapsed-dict": ("dict", "a  b\ta b\n"),
                "collapsed-mapping": ("mapping", "a  b\ta b\n"),
            }
            for name, (variant, table) in cases.items():
                with self.subTest(package=name):
                    result = lint(s2p_package(root, name, variant, table))
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(f"warning: wolf/test-{name}:s2p:", result.stdout)
                    self.assertIn(f"every row of the {variant} table keeps the symbols of its "
                                  f"pronunciation", result.stdout)
                    self.assertIn("use the direct variant", result.stdout)
                    self.assertEqual(result.stdout.count("warning:"), 1,
                                     result.stdout + result.stderr)

    def test_a_mapping_table_without_a_usable_row_is_reported(self):
        """A mapping table that is readable but holds no row the loader accepts rewrites nothing.

        Its conversion is then the split of the pronunciation, which is what direct produces, so the
        composition would be reported as holding a separate pronunciation layer that it does not
        have. A dict table in the same state is not reported, because a dict row is looked up as a
        whole and produces an empty sequence instead (pinned by the test below). A table that cannot
        be read at all, or that is absent, stays silent as well, because the loader reports those
        conditions itself.
        """
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            cases = {
                "empty-mapping": ("mapping", "\ufeff\r\n\r\n"),
                "unusable-mapping": ("mapping", "no-tab-here\n\tz\ny\t\n"),
            }
            for name, (variant, table) in cases.items():
                with self.subTest(package=name):
                    result = lint(s2p_package(root, name, variant, table))
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(f"warning: wolf/test-{name}:s2p:", result.stdout)
                    self.assertIn("the mapping table holds no usable row", result.stdout)
                    self.assertIn("produces the same symbols as direct", result.stdout)
                    self.assertNotIn("every row of the", result.stdout)
                    self.assertEqual(result.stdout.count("warning:"), 1,
                                     result.stdout + result.stderr)

    def test_a_table_that_rewrites_symbols_is_not_reported(self):
        """The reverse of the checks above, and the cases in which they stay silent: a row that
        rewrites a symbol, a dict table without a usable row, a table that cannot be read, the
        variants whose layer shape is not inferred from the content of a table, and a value that
        separates its symbols with a character the loader does not treat as a separator.

        The last case is the important one: the no-break space and the ideographic space are not
        spaces to the loader, so such a row rewrites its symbols and the composition does hold a
        separate layer. Folding them, as Python's own str.split() does, would report the table and
        advise the direct variant, which would silently drop the rewrite.
        """
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            cases = {
                # One row keeps its symbols and one rewrites them. One rewriting row is enough.
                "splitting-dict": ("dict", "x\tx\nni\tn i\n"),
                "rewriting-mapping": ("mapping", "p\tb\n"),
                # No row has the shape the loader accepts, so the dict table settles nothing.
                "unusable-dict": ("dict", "no-tab-here\n\tz\ny\t\n"),
                "absent-table": ("dict", None),
                "direct": ("direct", "x\tx\n"),
                "lua": ("lua", "x\tx\n"),
                # A no-break space and an ideographic space are symbols in their own right.
                "nbsp-dict": ("dict", "a b\ta\u00a0b\n"),
                "ideographic-space-mapping": ("mapping", "a b\ta\u3000b\n"),
            }
            for name, (variant, table) in cases.items():
                with self.subTest(package=name):
                    result = lint(s2p_package(root, name, variant, table))
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotIn("warning:", result.stdout)
                    self.assertIn("0 error(s), 0 warning(s)", result.stdout)

    def test_a_malformed_declaration_is_reported_not_raised(self):
        with tempfile.TemporaryDirectory() as scratch:
            broken = Path(scratch) / "broken"
            broken.mkdir()
            (broken / "desc.json").write_text('{"id": ')
            missing = Path(scratch) / "missing"
            missing.mkdir()
            (missing / "desc.json").write_text(json.dumps({
                "version": "1.a", "contributions": {"linguist": [{"id": "x"}]}}))
            result = lint(Path(scratch))
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn("broken", result.stdout)
            self.assertIn("'1.a'", result.stdout)


class SharedDefinitions(unittest.TestCase):
    def test_versions_follow_the_loader(self):
        # The cases of readVersion() in synthrt's PackageLoader.cpp.
        self.assertEqual(parse_version("1"), (1, 0, 0, 0))
        self.assertEqual(parse_version("1.0.2.10"), (1, 0, 2, 10))
        self.assertEqual(parse_version("0.0.0.0"), (0, 0, 0, 0))
        for bad in ["", "1.0.0.0.0", "01.0", "1.00", "1..0", "1.0.", ".1", "1.a", "-1", " 1", None,
                    1]:
            with self.subTest(version=bad):
                self.assertIsNone(parse_version(bad))

    def test_package_ids_follow_the_loader(self):
        for good in ["wolf/lang-cmn", "vendor", "a_b/C-9/x"]:
            self.assertTrue(is_package_id(good), good)
        for bad in ["", "wolf//x", "/wolf", "wolf/", "wolf/lang cmn", "wolf.lang", None]:
            with self.subTest(package_id=bad):
                self.assertFalse(is_package_id(bad))

    def test_refs_split_as_the_loader_splits_them(self):
        self.assertEqual(split_ref(":inference/g2p"), ("", "inference", "g2p"))
        self.assertEqual(split_ref("wolf/lang-cmn:linguist/cmn"), ("wolf/lang-cmn", "linguist",
                                                                   "cmn"))
        for bad in ["inference/g2p", "a:b:c/d", ":inference", ":inference/a/b", None]:
            self.assertIsNone(split_ref(bad), bad)

    def test_the_identity_grammar_is_the_schema_and_the_loader(self):
        """Checks the patterns that the lint reads from the published schema against the cases of
        the loader's own test (test_ManifestValues_IdentityGrammars), plus a trailing newline,
        which a Python `$` accepts."""
        module = load_lint_module()
        grammar = module.IdentityGrammar(module.Schemas(REPOSITORY / "docs" / "schemas"))
        for good in ["cmn", "qaa"]:
            self.assertTrue(grammar.is_language(good), good)
        for bad in ["cm", "cmns", "Cmn", "cmn\n", "", None]:
            self.assertFalse(grammar.is_language(bad), repr(bad))
        for good in ["pinyin", "xsampa-geminate", "ds2"]:
            self.assertTrue(grammar.is_scheme(good), good)
        for bad in ["", "-pinyin", "pinyin-", "pin--yin", "pin_yin", "pinyin\n"]:
            self.assertFalse(grammar.is_scheme(bad), repr(bad))


if __name__ == "__main__":
    unittest.main()
