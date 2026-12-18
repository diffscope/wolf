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
        "configuration": {"file": "table.tsv"}}))
    if table is not None:
        # Written as bytes, because the reading of the loader strips a byte order mark and a
        # carriage return, and a text mode write would not keep both.
        (package / "inferences" / "s2p" / "table.tsv").write_bytes(table.encode("utf-8"))
    return package


def chain_package(root: Path, name: str, configuration) -> Path:
    """Writes a minimal package whose only inference declaration is a pipe-chain, and returns it.

    The configuration is written as given, so a test can supply both valid steps and malformed
    shapes.
    """
    package = root / name
    (package / "inferences" / "g2p").mkdir(parents=True)
    (package / "desc.json").write_text(json.dumps({
        "$version": "1.0", "id": f"wolf/test-{name}", "version": "1.0.0.0",
        "runtimeLevel": 1,
        "contributions": {
            "inference": [{"id": "g2p", "path": "./inferences/g2p/inference.json"}],
        }}))
    (package / "inferences" / "g2p" / "inference.json").write_text(json.dumps({
        "interface": "org.openvpi.wolf.inference.G2P", "level": 1, "variant": "pipe-chain",
        "exports": {"languages": [{"language": "eng", "scheme": "arpabet"}]},
        "configuration": configuration}))
    return package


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

    def test_every_test_package_has_a_recorded_verdict(self):
        record = json.loads(VERDICTS.read_text(encoding="utf-8"))
        recorded = set(record["refused"]) | set(record["refusedByTheLoaderOnly"]) | set(
            record["accepted"])
        present = {path.name for path in FIXTURES.iterdir() if (path / "desc.json").is_file()}
        self.assertEqual(present, recorded)

    def test_packages_the_lint_refuses_beyond_the_loader(self):
        for name, companions in STRICTER_THAN_THE_LOADER.items():
            with self.subTest(package=name):
                result = lint(package_path(name), *map(package_path, companions))
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_dependency_must_name_the_compatibility_floor(self):
        # The loader rejects the first because no installed version satisfies it, and resolves the
        # second to an older revision. The lint rejects both because neither names the floor of
        # the provider.
        for consumer in ("compat-consumer-too-new", "compat-consumer"):
            with self.subTest(package=consumer):
                result = lint(FIXTURES / consumer, FIXTURES / "compat-provider")
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("compatibility floor", result.stdout)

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
                "missing": {"formatVersion": 1, "steps": [
                    {"step": "verify", "params": {}}]},
                "missing-params": {"formatVersion": 1, "steps": [
                    {"step": "verify"}]},
                "not-an-array": {"formatVersion": 1, "steps": [
                    {"step": "verify", "params": {"entries": {}}}]},
            }
            for name, configuration in cases.items():
                with self.subTest(case=name):
                    result = lint(chain_package(root, name, configuration))
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("entries", result.stdout)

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
                    {"step": "verify", "enabled": False, "params": {}},
                    {"step": "fallback", "params": {"useOriginal": True}}]},
            }.items():
                with self.subTest(case=name):
                    result = lint(chain_package(root, name, configuration))
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("0 error(s)", result.stdout)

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
