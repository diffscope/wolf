#!/usr/bin/env python3
"""Validates module declarations against the published contract schemas and runs local lint checks.

The schemas in docs/schemas form the machine-readable part of each interface contract, as defined
by the specification. Publishing them is useful only if they agree with the loader; this script
therefore reads real packages and validates the exports and import options of every declaration
against them.

The script also runs the checks from the lint list of the domain contract that a packaging pass can
run, namely the three that require only the declarations, plus the layer shape of a dict or mapping
S2P declaration, which the domain contract assigns to this script (§5.0.2) and whose criterion the
variants guide states (§3.2); that check reads the table its declaration names. The remaining
checks in that list compare declarations against the phoneme tables of a voicebank or a model. They
belong to the editor at run time and are outside the scope of a packaging pass.

Each finding is an error or a warning. Errors correspond to conditions the loader rejects: schema
violations, missing identity fields and roles, invalid package ids and versions, a version
component that does not fit a signed 32-bit integer, a malformed singer language map (exports that
is not an object, a defaultLanguage that is not a string or not a key of languages, a languages
map with a non-string role or a role the singer does not import, and a malformed reservedPhonemes
list), a linguist role whose target has a different contract identity (interface or level), a G2P
or S2P member that does not declare the language pair of its linguist (domain contract §5.3), a
singer language whose target is not a linguist of that language, a string set given as a path
whose file is missing, is not valid JSON, is not an array or contains empty or repeated entries
(exports.phonemes of a linguist, exports.symbols of a G2P, exports.phonemes of an S2P and
exports.knownPhonemes of an Onset), a pipe-chain configuration with an unknown top-level key, a
verify step without entries, and a model step with an invalid batchSize. Checks that require the
target of an import run only if the target package is among the packages given on the command
line, and are skipped otherwise, because an unresolved target cannot be checked without guessing.
A cross-package ref resolves through the dependency that the referring package declares for that
package id at the declared target version, selecting the highest candidate whose closed interval
[compatVersion, version] contains the target, as the loader does. Warnings report conventions the
loader does not enforce, and declarations of contracts for which this script has no schema.

Dependency declarations are checked with the loader's rules: dependencies must be an array, each
entry may contain only id and version, ids and versions must be valid and representable, self and
duplicate dependencies are rejected, and every non-local import ref must name a package id that
dependencies declares. When the target package of a dependency is among the packages given on the
command line, the dependency version must fall within the closed interval [compatVersion, version]
of at least one candidate directory with that id, because the loader satisfies a dependency from
such a candidate and otherwise reports it as unresolved. Multiple versions of one id are kept as a
candidate set instead of being collapsed by id.

Two rules are reported as errors although the loader does not reject the package at the same
point. The first is a singer language routed to a module that is not a linguist: the loader
rejects it only if a linguist provider is loaded in the same transaction, and accepts it
otherwise. The second is a singer language handle outside the ISO 639-3 grammar: the loader's
singer language reader requires only a non-empty key and leaves the handle grammar to the linguist
target, so the lint rejects a malformed key directly.

The chain configuration mirror is partial: the formatVersion field, step ordering, duplicate
model roles and entry structure remain checked only by the loader.

An unreadable declaration, or a declaration without a field the script reads, is reported as an
error naming the file instead of terminating the run with a traceback.

The validator supports exactly the keywords those schemas use: type, properties, required,
additionalProperties, items, uniqueItems, minLength, pattern, oneOf and $ref, plus the annotation
keywords $id, $schema, title, description and default. It is not a general JSON Schema
implementation. A schema that uses any other keyword terminates the run instead of passing
unchecked.
"""

import argparse
import sys
from pathlib import Path

from declarations import (INFERENCE_CATEGORY, LINGUIST_CATEGORY, LINGUIST_INTERFACE,
                          LINGUIST_ROLES, ROLE_G2P, ROLE_INTERFACES, ROLE_ONSET, ROLE_S2P,
                          S2P_INTERFACE, SINGER_CATEGORY,
                          is_package_id, load_json, parse_version, schema_pattern, split_ref)


# A keyword not listed here terminates the run instead of being skipped, because an unimplemented
# keyword would otherwise appear as a rule that passed. The annotation keywords, including
# "default", need no implementation because JSON Schema defines them without assertions.
SUPPORTED = {
    "$id", "$ref", "$schema", "title", "description", "default",
    "type", "properties", "required", "additionalProperties",
    "items", "uniqueItems", "minLength", "pattern", "oneOf",
}

TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
}


class Schemas:
    def __init__(self, directory: Path):
        self.by_id = {}
        for path in sorted(directory.glob("*.schema.json")):
            body = load_json(path)
            self.by_id[body["$id"]] = body
            self.by_id[path.name] = body

    def resolve(self, ref: str) -> dict:
        if ref in self.by_id:
            return self.by_id[ref]
        tail = ref.rsplit("/", 1)[-1]
        if tail in self.by_id:
            return self.by_id[tail]
        raise SystemExit(f"unresolvable $ref: {ref}")


def validate(value, schema: dict, schemas: Schemas, where: str, errors: list) -> None:
    unknown = set(schema) - SUPPORTED
    if unknown:
        raise SystemExit(f"{schema.get('$id', where)}: unsupported schema keywords {sorted(unknown)}")

    if "$ref" in schema:
        validate(value, schemas.resolve(schema["$ref"]), schemas, where, errors)
        return

    if "oneOf" in schema:
        matched = 0
        for option in schema["oneOf"]:
            trial = []
            validate(value, option, schemas, where, trial)
            matched += not trial
        if matched != 1:
            errors.append(f"{where}: matches {matched} of the allowed forms, expected exactly one")
        return

    if "type" in schema:
        expected = TYPES[schema["type"]]
        # Python's bool is a subclass of int. A boolean therefore matches only the boolean type,
        # and the boolean type matches only a boolean.
        if isinstance(value, bool) != (schema["type"] == "boolean"):
            errors.append(f"{where}: expected {schema['type']}")
            return
        if not isinstance(value, expected):
            errors.append(f"{where}: expected {schema['type']}")
            return

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{where}: must not be empty")
        if "pattern" in schema and not schema_pattern(schema["pattern"]).search(value):
            errors.append(f"{where}: {value!r} does not match {schema['pattern']}")

    if isinstance(value, list):
        if schema.get("uniqueItems"):
            seen = []
            for item in value:
                if item in seen:
                    errors.append(f"{where}: repeats {item!r}")
                seen.append(item)
        if "items" in schema:
            for i, item in enumerate(value):
                validate(item, schema["items"], schemas, f"{where}[{i}]", errors)

    if isinstance(value, dict):
        for name in schema.get("required", []):
            if name not in value:
                errors.append(f"{where}: missing {name}")
        properties = schema.get("properties", {})
        for name, item in value.items():
            if name in properties:
                validate(item, properties[name], schemas, f"{where}.{name}", errors)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{where}: unknown key {name}")


# The acoustic contract declares the variance and transition parameters that the host has to draw
# and hand to the model as inputs. The model states in its own configuration which parameters it
# consumes. A parameter that is declared but not consumed is invisible at load time: the module
# loads, the host draws the curve, and the tensor is never written, so the control silently does
# nothing. This lint has no schema for the dsinfer contracts yet, so the one invariant a schema
# would have expressed is checked directly.
ACOUSTIC_INTERFACE = "org.openvpi.dsinfer.inference.Acoustic"


def check_acoustic_controls(declaration: dict, where: str, warnings: list) -> None:
    """Reports host-drawn parameters that the model does not consume."""
    exports = declaration.get("exports", {})
    consumed = declaration.get("configuration", {}).get("parameters")
    if not isinstance(consumed, list):
        return
    for field in ("varianceControls", "transitionControls"):
        declared = exports.get(field)
        if not isinstance(declared, list):
            continue
        for name in declared:
            if name not in consumed:
                warnings.append(
                    f"{where}: exports.{field} names {name!r}, but configuration.parameters does "
                    f"not list it, so the host can draw the curve while the model never reads it")


# The schema pair of each contract, keyed by (interface, level). A declaration whose contract is
# not listed is not validated against a schema.
CONTRACTS = {
    (LINGUIST_INTERFACE, 1): "linguist-1",
    (ROLE_INTERFACES[ROLE_G2P], 1): "g2p-1",
    (ROLE_INTERFACES[ROLE_S2P], 1): "s2p-1",
    (ROLE_INTERFACES[ROLE_ONSET], 1): "onset-1",
}


class PackageSet:
    """Indexes the packages given on the command line so that import refs can be resolved.

    Several directories can carry the same package id at different versions. All of them are kept
    as candidates, and a ref into another package resolves through the dependency that the
    referring package declares: the declared target version selects the candidates whose closed
    interval [compatVersion, version] contains it, and the highest such version wins, matching the
    loader. A ref whose package id the referring package does not declare, or whose declared target
    version no candidate satisfies, remains unresolved, and the checks that require its target are
    skipped.
    """

    def __init__(self):
        self.by_id = {}

    def add(self, directory: Path) -> None:
        desc = load_json(directory / "desc.json")
        package_id = desc.get("id")
        if isinstance(package_id, str):
            self.by_id.setdefault(package_id, []).append(directory)

    def candidates(self, package_id: str) -> list:
        """Returns the readable candidates of a package id with their parsed intervals."""
        candidates = []
        for directory in self.by_id.get(package_id, []):
            desc = load_json(directory / "desc.json")
            version_text = desc.get("version")
            compat_text = desc.get("compatVersion", version_text)
            version = parse_version(version_text)
            compat = parse_version(compat_text)
            if is_representable_version(version) and is_representable_version(compat):
                candidates.append((directory, compat, version))
        return candidates

    def declared_target(self, referrer: Path, package_id: str):
        """Returns the parsed dependency version that referrer declares for package_id, or None."""
        desc = load_json(referrer / "desc.json")
        dependencies = desc.get("dependencies")
        if not isinstance(dependencies, list):
            return None
        for dependency in dependencies:
            if isinstance(dependency, dict) and dependency.get("id") == package_id:
                requested = parse_version(dependency.get("version"))
                return requested if is_representable_version(requested) else None
        return None

    def resolve(self, ref, referrer: Path):
        """Returns the declaration that a ref names, or None if the ref is malformed or the
        declaration is not readable from the given packages."""
        parts = split_ref(ref)
        if parts is None:
            return None
        package_id, category, contribution = parts
        if package_id:
            requested = self.declared_target(referrer, package_id)
            if requested is None:
                return None
            selected = None
            for directory, compat, version in self.candidates(package_id):
                if compat <= requested <= version:
                    if selected is None or version > selected[1]:
                        selected = (directory, version)
            if selected is None:
                return None
            directory = selected[0]
        else:
            directory = referrer
        desc = load_json(directory / "desc.json")
        for entry in desc.get("contributions", {}).get(category, []):
            if isinstance(entry, dict) and entry.get("id") == contribution:
                path = (directory / entry.get("path", "")).resolve()
                if path.is_file():
                    return load_json(path)
        return None


# The largest value an int holds on every supported platform. A model step batchSize is narrowed to
# int by the loader, so a value above this bound is rejected instead of being truncated.
INT_MAX = 2147483647


def is_representable_version(version) -> bool:
    """Returns whether a parsed version has components that fit the loader's storage.

    The loader reads each component into a signed 32-bit int. A version whose digits pass the
    syntax check but whose component exceeds that range fails as "version is not representable".
    """
    return version is not None and all(component <= INT_MAX for component in version)


def chain_steps(declaration: dict) -> list:
    """Returns the object steps of a pipe-chain with their indices, or an empty list.

    A malformed configuration, steps list or step entry is reported by check_chain_configuration;
    this traversal reads only the shapes it can inspect, so the warning checks never raise on a
    declaration whose chain configuration is malformed.
    """
    if declaration.get("variant") != "pipe-chain":
        return []
    configuration = declaration.get("configuration")
    if not isinstance(configuration, dict):
        return []
    steps = configuration.get("steps")
    if not isinstance(steps, list):
        return []
    return [(index, step) for index, step in enumerate(steps) if isinstance(step, dict)]


def unbounded_chain(declaration: dict) -> bool:
    """Returns whether a chain can produce output outside every list it declares.

    A single step suffices: a fallback step that returns the word unchanged. The output then
    includes arbitrary user input, and no list of symbols or phonemes can be complete.
    """
    for _, step in chain_steps(declaration):
        if step.get("step") != "fallback":
            continue
        # The loader defaults useOriginal to true, so a fallback step without the parameter returns
        # the word unchanged.
        params = step.get("params", {})
        if isinstance(params, dict) and params.get("useOriginal", True):
            return True
    return False


def check_chain_configuration(declaration: dict, where: str, errors: list) -> None:
    """Checks the pipe-chain configuration rules that this lint mirrors.

    A configuration may contain only the top-level keys formatVersion and steps. A verify step
    needs an entries key, and an empty entries array is valid: it classifies every word as copy.
    A model step batchSize, when present, must be a positive integer that fits an int. Malformed
    configuration, steps and params are reported as errors instead of raised, so the remaining
    declarations of the package are still checked. This is a partial mirror: the formatVersion
    field, step ordering, duplicate roles and entry structure remain checked only by the loader.
    """
    if declaration.get("variant") != "pipe-chain":
        return
    configuration = declaration.get("configuration")
    if not isinstance(configuration, dict):
        errors.append(f"{where}: chain configuration must be an object")
        return
    for key in configuration:
        if key not in ("formatVersion", "steps"):
            errors.append(f"{where}: unknown chain configuration key: {key}")
    steps = configuration.get("steps")
    if not isinstance(steps, list):
        errors.append(f"{where}: chain configuration steps must be an array")
        return
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            errors.append(f"{where}: step {index} must be an object")
            continue
        params = step.get("params", {})
        if not isinstance(params, dict):
            errors.append(f"{where}: step {index} params must be an object")
            continue
        kind = step.get("step")
        if kind == "verify":
            # The loader validates a step's params even when the step is disabled; only creating
            # the resource (the verifier or the dictionary) is skipped.
            for key in params:
                if key != "entries":
                    errors.append(f"{where}: step {index}: unknown verify step parameter: {key}")
            if "entries" not in params:
                errors.append(
                    f"{where}: step {index}: the verify step needs an entries array; entries is "
                    f"missing")
            elif not isinstance(params["entries"], list):
                errors.append(f"{where}: step {index}: verify entries must be an array")
        elif kind == "dict":
            for key in params:
                if key != "file":
                    errors.append(f"{where}: step {index}: unknown dict step parameter: {key}")
            if "file" not in params:
                errors.append(f"{where}: step {index}: the dict step needs a file")
            elif not isinstance(params["file"], str) or not params["file"]:
                errors.append(f"{where}: step {index}: dict step file must be a non-empty string")
        elif kind == "model" and "batchSize" in params:
            batch_size = params["batchSize"]
            if (isinstance(batch_size, bool) or not isinstance(batch_size, int)
                    or batch_size < 1 or batch_size > INT_MAX):
                errors.append(
                    f"{where}: step {index}: model step batchSize {batch_size!r} must be a "
                    f"positive integer no greater than {INT_MAX}")


# The S2P variants whose table this lint reads. Both rewrite the symbols of a pronunciation through
# the table, which is why the host reports a separate pronunciation layer for them. See
# variantKeepsSymbols() in include/wolf/Api/Inferences/S2p/1/S2pApiL1.h. That header holds the
# authoritative list, and the variants guide states the same table in §5.0.2. A new table-reading
# variant must be added in all three places.
TABLE_VARIANTS = ("dict", "mapping")

# The state of a dict or mapping table that the lint reads, as far as it concerns the layer shape.
NO_TABLE = "no-table"          # Not readable, or absent: the loader reports that itself.
NO_USABLE_ROW = "no-usable-row"  # Readable, but without a single row of the accepted shape.
IDENTITY = "identity"          # Every usable row keeps the symbols of its key.
REWRITES = "rewrites"          # At least one usable row rewrites a symbol.


def units_bytes(value: bytes) -> list:
    """Splits a pronunciation into its symbols, the way the loader does.

    This mirrors splitPronunciation() in src/plugins/inferenceinterpreters/s2p/S2pTables.cpp: the
    separator is the ASCII space alone, and the empty pieces it produces are dropped. Python's own
    str.split() is not the same rule, because it folds every Unicode whitespace, which would make a
    table with a no-break space or an ideographic space look like a table of identity rows.
    """
    return [piece for piece in value.split(b" ") if piece]


def read_table(path: Path, unit) -> str:
    """Classifies a dict or mapping table by the rows the loader would accept.

    The file is read as bytes and never decoded, because the loader compares its columns as bytes
    too; a table that is not valid UTF-8 therefore takes this same path (see stripLineDecorations()
    in src/util/textutil/src/Files.cpp, which removes a byte order mark from the first line and one
    carriage return from every line, and never decodes). A row is usable in the shape
    DictionaryTable::load() and MappingTable::load() accept: exactly two columns separated by one
    tab, neither column empty. A file that cannot be read, or that holds no usable row at all, says
    nothing about the layer shape and returns NO_TABLE or NO_USABLE_ROW; the caller decides whether
    that state is a finding.
    """
    try:
        content = path.read_bytes()
    except OSError:
        return NO_TABLE

    usable = 0
    for number, line in enumerate(content.split(b"\n")):
        if number == 0 and line.startswith(b"\xef\xbb\xbf"):  # Byte order mark, as the loader sees it.
            line = line[3:]
        if line.endswith(b"\r"):
            line = line[:-1]
        if not line:
            continue
        columns = line.split(b"\t")
        if len(columns) != 2 or not columns[0] or not columns[1]:
            continue
        usable += 1
        if unit(columns[1]) != unit(columns[0]):
            return REWRITES
    return IDENTITY if usable else NO_USABLE_ROW


def imported_inference(declaration: dict, role: str, inferences: dict,
                       packages: PackageSet = None, directory: Path = None):
    """Returns the inference declaration that a role refers to, or None otherwise.

    A local ref (`:inference/id`) resolves against this package's declarations. A ref into another
    package resolves only if the dependency that the referring package declares for it selects a
    candidate whose interval contains the target version among the packages given on the command
    line. Any other ref is not resolved, because resolving it would require guessing.
    """
    for item in imports_of(declaration):
        if item.get("role") != role:
            continue
        ref = item.get("ref", "")
        prefix = f":{INFERENCE_CATEGORY}/"
        if isinstance(ref, str) and ref.startswith(prefix):
            return inferences.get(ref[len(prefix):])
        parts = split_ref(ref)
        if packages is not None and directory is not None and parts is not None:
            if parts[1] == INFERENCE_CATEGORY:
                return packages.resolve(ref, directory)
        return None
    return None


class IdentityGrammar:
    """Holds the grammars of language handles and scheme names, read from the published schema.

    docs/schemas/language-scheme.schema.json specifies both grammars, and the loader implements the
    same grammars in isLanguageHandle() and isSchemeName()
    (src/util/linguistutil/src/ManifestValues.cpp). Reading the patterns from the schema avoids a
    separate copy in this script that could diverge.
    """

    def __init__(self, schemas):
        properties = schemas.resolve("language-scheme.schema.json")["properties"]
        self.language_pattern = properties["language"]["pattern"]
        self.scheme_pattern = properties["scheme"]["pattern"]
        self._language = schema_pattern(self.language_pattern)
        self._scheme = schema_pattern(self.scheme_pattern)

    def is_language(self, value) -> bool:
        return isinstance(value, str) and bool(self._language.search(value))

    def is_scheme(self, value) -> bool:
        return isinstance(value, str) and bool(self._scheme.search(value))


def imports_of(declaration: dict) -> list:
    """Returns the import entries of a declaration that are objects, ignoring entries of other
    types."""
    imports = declaration.get("imports", [])
    if not isinstance(imports, list):
        return []
    return [item for item in imports if isinstance(item, dict)]


def check_identity(declaration: dict, grammar: IdentityGrammar, where: str, errors: list) -> None:
    """Checks the two identity fields that the linguist category reads, using the grammar the
    loader applies, and the roles that the provider binds."""
    language = declaration.get("language")
    scheme = declaration.get("scheme")
    if not grammar.is_language(language):
        errors.append(f"{where}: language must be an ISO 639-3 code of three lowercase letters")
    if not grammar.is_scheme(scheme):
        errors.append(f"{where}: scheme must match {grammar.scheme_pattern}")
    roles = [item.get("role") for item in imports_of(declaration)]
    if ROLE_G2P not in roles:
        errors.append(f"{where}: a linguist must import a {ROLE_G2P} role")
    # linguist/g2p is the only role whose absence the loader rejects, and this lint deliberately
    # stops there: it does not require linguist/onset. A published deployment must reach the onset
    # layer, but either the language package or the voicebank may supply that member, so requiring
    # the role here would reject compositions that the contract declares valid, namely every one
    # that leaves the member to the voicebank (domain contract §5.4). The loader accepts the same
    # declarations, and the layer a composition reaches is read from its role set through maxDepth
    # rather than enforced at load time (domain contract §5.0, §5.0.1).
    # A linguist binds only the three fixed roles. The loader ignores any other role, and the
    # composition is then shallower than the declaration suggests. A misspelled role such as
    # linguist/onsets is therefore an error instead of a warning.
    for role in roles:
        if role not in LINGUIST_ROLES:
            errors.append(f"{where}: import role {role!r} is not bound by this contract; the "
                          f"bound roles are {', '.join(LINGUIST_ROLES)}")


def check_linguist_targets(declaration: dict, directory: Path, packages: PackageSet, where: str,
                           errors: list) -> None:
    """Applies the checks of the loader's import validator to each member of a linguist composition.

    The target of each role must implement the contract that the role names at the Level 1 of
    the published contract, and a G2P or S2P member that declares exports.languages must include
    the language pair of the linguist (domain contract §5.3). A member without exports.languages
    is exempt from the static match. The omission itself is reported once for the target
    declaration by lint_package(), because no consumer can check the pair statically then.
    Mirrors validateLinguistRole() and validateLanguageMatch() in the wolf provider.
    """
    pair = {"language": declaration.get("language"), "scheme": declaration.get("scheme")}
    for item in imports_of(declaration):
        role = item.get("role")
        expected = ROLE_INTERFACES.get(role)
        if expected is None:
            continue
        target = packages.resolve(item.get("ref"), directory)
        if not isinstance(target, dict):
            continue
        interface = target.get("interface")
        if interface != expected:
            errors.append(f"{where}: role {role} leads to {item.get('ref')}, whose interface is "
                          f"{interface!r} rather than {expected}")
            continue
        expected_level = next(level for identity, level in CONTRACTS if identity == expected)
        level = target.get("level")
        if isinstance(level, bool) or level != expected_level:
            errors.append(f"{where}: role {role} leads to {item.get('ref')}, whose contract "
                          f"identity is {interface!r} Level {level!r} rather than {expected} "
                          f"Level {expected_level}; the loader rejects this target as an "
                          f"incompatible contract")
            continue
        if role not in (ROLE_G2P, ROLE_S2P):
            continue
        exports = target.get("exports", {})
        declared = exports.get("languages") if isinstance(exports, dict) else None
        if not isinstance(declared, list) or not declared:
            continue
        if pair not in declared:
            errors.append(f"{where}: the {role} target {item.get('ref')} does not declare "
                          f"{pair['language']}/{pair['scheme']} among its exports languages")


def check_singer_languages(declaration: dict, grammar: IdentityGrammar, where: str,
                           errors: list) -> None:
    """Checks the singer language map and reservedPhonemes with the loader's rules.

    The language map is part of the DiffSinger singer exports, where the loader reads it. The
    loader ignores a map at the declaration root or inside configuration, so the lint reports
    fields in either place. The shape checks mirror readLanguages() and readReservedPhonemes() in
    src/lib/Linguist/SingerLanguages.cpp: exports must be an object when present, languages maps
    non-empty handles to import roles the singer declares, defaultLanguage is a string and a key
    of a non-empty languages map, and reservedPhonemes holds distinct non-empty strings. The ISO
    639-3 grammar on a language handle is this lint's own rule; the loader accepts any non-empty
    key.
    """
    for field in ("languages", "defaultLanguage", "reservedPhonemes"):
        if field in declaration:
            errors.append(f"{where}: {field} belongs in exports, not in the declaration root")
    configuration = declaration.get("configuration", {})
    if isinstance(configuration, dict):
        for field in ("languages", "defaultLanguage", "reservedPhonemes"):
            if field in configuration:
                errors.append(f"{where}: {field} belongs in exports, not in configuration")
    exports = declaration.get("exports")
    if exports is None:
        return
    if not isinstance(exports, dict):
        errors.append(f"{where}: singer exports must be an object")
        return
    reserved = exports.get("reservedPhonemes")
    if reserved is not None:
        if (not isinstance(reserved, list) or any(not isinstance(item, str) or not item
                                                  for item in reserved)):
            errors.append(f"{where}: reservedPhonemes must be an array of non-empty strings")
        elif len(set(reserved)) != len(reserved):
            errors.append(f"{where}: reservedPhonemes contains a duplicate token")

    roles = {item.get("role") for item in imports_of(declaration)
             if isinstance(item.get("role"), str)}
    declared = None
    if "languages" in exports:
        languages = exports["languages"]
        if not isinstance(languages, dict):
            errors.append(f"{where}: languages must map language handles to import roles")
        else:
            declared = languages
            for handle, role in languages.items():
                if (not isinstance(handle, str) or not handle
                        or not isinstance(role, str) or not role):
                    errors.append(f"{where}: languages must map language handles to import roles")
                    continue
                if not grammar.is_language(handle):
                    errors.append(f"{where}: language handle {handle!r} is not an ISO 639-3 code")
                if role not in roles:
                    errors.append(f"{where}: language {handle} refers to a nonexistent import "
                                  f"role: {role}")

    if "defaultLanguage" in exports:
        default = exports["defaultLanguage"]
        if not isinstance(default, str):
            errors.append(f"{where}: defaultLanguage must be a string")
        elif declared is None or default not in declared:
            errors.append(f"{where}: defaultLanguage is not a key of languages: {default}")
    elif declared:
        errors.append(f"{where}: a singer that declares languages must declare defaultLanguage")


def check_singer_targets(declaration: dict, directory: Path, packages: PackageSet, where: str,
                         errors: list) -> None:
    """Checks that every language of a singer leads to a linguist contribution of that language.

    Mirrors validateSingerLanguage() in the wolf provider. The loader applies this check only if a
    linguist provider exists in the transaction, so a singer whose languages all lead to other
    categories loads if no linguist provider is present; the lint rejects such a singer in either
    case. The language of the target is compared if the target is readable.
    """
    exports = declaration.get("exports")
    languages = exports.get("languages") if isinstance(exports, dict) else None
    if not isinstance(languages, dict):
        return
    refs = {item.get("role"): item.get("ref") for item in imports_of(declaration)}
    for handle, role in languages.items():
        ref = refs.get(role)
        parts = split_ref(ref)
        if parts is None:
            continue
        if parts[1] != LINGUIST_CATEGORY:
            errors.append(f"{where}: language {handle} routes to role {role}, which leads to "
                          f"{ref}, not to a linguist contribution")
            continue
        target = packages.resolve(ref, directory)
        if not isinstance(target, dict):
            continue
        if target.get("interface") != LINGUIST_INTERFACE:
            errors.append(f"{where}: language {handle} routes to {ref}, whose interface is "
                          f"{target.get('interface')!r} rather than {LINGUIST_INTERFACE}")
        elif target.get("language") != handle:
            errors.append(f"{where}: language {handle} routes to {ref}, a linguist whose language "
                          f"is {target.get('language')!r}")


# The string set each export schema carries, keyed by schema prefix. The loader reads these fields
# through readStringSet() in src/util/linguistutil/ManifestValues.cpp; a string names a JSON file
# relative to the declaration, whose array must hold non-empty unique strings.
STRING_SET_FIELDS = {
    "linguist-1": "phonemes",
    "g2p-1": "symbols",
    "s2p-1": "phonemes",
    "onset-1": "knownPhonemes",
}


def check_string_set(value, field: str, base: Path, where: str, errors: list) -> None:
    """Checks a string set given as a path the way the loader reads it.

    Inline arrays are validated by the schema. A string names a JSON file relative to the
    declaration, or an absolute path, and the file must contain an array of non-empty unique
    strings. The loader normalizes backslashes into separators before it opens the file, so this
    lint does the same. The messages keep the loader's wording for the entry rules so that a
    finding names the rule the loader applies.
    """
    if not isinstance(value, str) or not value:
        return
    path = Path(value.replace("\\", "/"))
    if not path.is_absolute():
        path = base / path
    if not path.is_file():
        if path.exists():
            errors.append(f"{where}: failed to open the exports.{field} file: {path}")
        else:
            errors.append(f"{where}: exports.{field} file not found: {path}")
        return
    try:
        document = load_json(path)
    except (OSError, ValueError) as error:
        errors.append(f"{where}: the file named by exports.{field} does not contain valid JSON: "
                      f"{error}")
        return
    if not isinstance(document, list):
        errors.append(f"{where}: exports.{field} must be an array or a path to one")
        return
    seen = set()
    for item in document:
        if not isinstance(item, str) or not item:
            errors.append(f"{where}: exports.{field} entries must be nonempty strings")
            return
        if item in seen:
            errors.append(f"{where}: exports.{field} entries must be unique: {item!r}")
            return
        seen.add(item)


def check_desc(desc: dict, where: str, errors: list) -> None:
    """Checks the package identity fields using the grammar the loader applies."""
    package_id = desc.get("id")
    if not is_package_id(package_id):
        errors.append(f"{where}: id {package_id!r} must be segments of letters, digits, _ "
                      f"and - separated by /")
    for field in ("version", "compatVersion"):
        if field == "compatVersion" and field not in desc:
            continue
        parsed = parse_version(desc.get(field))
        if parsed is None:
            errors.append(f"{where}: {field} {desc.get(field)!r} must be one to four dot "
                          f"separated decimal numbers without leading zeros")
        elif not is_representable_version(parsed):
            errors.append(f"{where}: {field} is not representable: every component must fit a "
                          f"32-bit signed integer (at most {INT_MAX})")
    # A floor above the version describes an empty interval: no consumer could ever name a version
    # that the package both is and is compatible with. The loader rejects such a manifest outright,
    # so the lint reports it rather than letting a package reach a release.
    version = parse_version(desc.get("version"))
    floor = parse_version(desc.get("compatVersion", desc.get("version", "")))
    if version is not None and floor is not None and floor > version:
        errors.append(f"{where}: compatVersion {desc.get('compatVersion')} is greater than version "
                      f"{desc.get('version')}, which describes no compatible version at all")
    if "dependencies" in desc:
        dependencies = desc["dependencies"]
        if not isinstance(dependencies, list):
            errors.append(f"{where}: dependencies must be an array")
        else:
            seen = set()
            for dependency in dependencies:
                if not isinstance(dependency, dict):
                    errors.append(f"{where}: a dependency must be an object")
                    continue
                for key in dependency:
                    if key not in ("id", "version"):
                        errors.append(f"{where}: unknown dependency field {key!r}")
                dependency_id = dependency.get("id")
                if not is_package_id(dependency_id):
                    errors.append(f"{where}: dependency id {dependency_id!r} is not a package id")
                else:
                    if dependency_id == package_id:
                        errors.append(f"{where}: a package must not depend on itself")
                    if dependency_id in seen:
                        errors.append(
                            f"{where}: dependencies contains a duplicate id: {dependency_id}")
                    seen.add(dependency_id)
                dependency_version = parse_version(dependency.get("version"))
                if dependency_version is None:
                    errors.append(f"{where}: dependency {dependency_id} version "
                                  f"{dependency.get('version')!r} must be one to four dot separated "
                                  f"decimal numbers without leading zeros")
                elif not is_representable_version(dependency_version):
                    errors.append(f"{where}: dependency {dependency_id} version is not "
                                  f"representable: every component must fit a 32-bit signed integer "
                                  f"(at most {INT_MAX})")


def check_import_dependencies(desc: dict, declaration: dict, where: str,
                              errors: list) -> None:
    """Checks that every non-local import ref names a package id declared in dependencies.

    Mirrors the loader check that rejects a module import whose package id is absent from the
    package dependencies. Local refs (`:category/id`) carry no package id and are exempt.
    """
    declared = set()
    dependencies = desc.get("dependencies")
    if isinstance(dependencies, list):
        for dependency in dependencies:
            if isinstance(dependency, dict) and isinstance(dependency.get("id"), str):
                declared.add(dependency["id"])
    imports = declaration.get("imports")
    if not isinstance(imports, list):
        return
    for item in imports:
        if not isinstance(item, dict):
            continue
        ref = item.get("ref")
        parts = split_ref(ref)
        if parts is None or not parts[0]:
            continue
        package_id = parts[0]
        if package_id not in declared:
            errors.append(f"{where}: module import references an undeclared dependency: {ref} "
                          f"names {package_id!r}, which is absent from dependencies")


def lint_package(directory: Path, warnings: list, packages: PackageSet = None) -> None:
    """Runs the lint checks that need the declarations of one package and, for an import whose
    target package is among the given packages, the target's G2P declaration.

    All of these checks report conventions rather than load conditions. None of them causes a load
    failure, and each finding is reported as a warning. A check whose import target lives in another
    package resolves that target only when the target package is among the given packages, like
    every other check that needs an import target.
    """
    desc = load_json(directory / "desc.json")
    contributions = desc.get("contributions", {})

    # Read the package's inference declarations first, because the linguist check below inspects
    # the chain that each linguist imports. Each declaration keeps its path, because the check on
    # an S2P table resolves the table against the directory of the declaration that names it.
    inferences = {}
    inference_paths = {}
    for entry in contributions.get("inference", []):
        path = (directory / entry["path"]).resolve()
        if path.is_file():
            inferences[entry["id"]] = load_json(path)
            inference_paths[entry["id"]] = path

    for entry in contributions.get("linguist", []):
        path = (directory / entry["path"]).resolve()
        if not path.is_file():
            continue
        declaration = load_json(path)
        language = declaration.get("language", "")
        scheme = declaration.get("scheme", "")
        where = f"{desc['id']}:{entry['id']}"

        # The identity fields are authoritative and the id is a redundant copy, so a mismatch has
        # no effect at load time. The mismatch is reported because it misleads readers of the
        # package directory.
        expected = f"{language}-{scheme}"
        if entry["id"] != expected and not entry["id"].startswith(expected + "-"):
            warnings.append(
                f"{where}: id does not follow <language>-<scheme>[-<qualifier>], expected "
                f"{expected!r} or a suffixed form of it")

        # exports.phonemes is required, so openSet is the only means for a language without a
        # complete phoneme set to declare that fact. The check inspects the chain that the
        # linguist imports instead of relying on the author.
        exports = declaration.get("exports", {})
        chain = imported_inference(declaration, ROLE_G2P, inferences, packages, directory)
        if chain is not None and unbounded_chain(chain) and not exports.get("openSet"):
            warnings.append(
                f"{where}: its G2P ends by returning the original word, so the phonemes list "
                f"cannot be complete; declare openSet")

    # Apply the same check to the symbols list of each chain that declares a symbols list.
    for entry_id, declaration in inferences.items():
        variant = declaration.get("variant")

        # The layer shape of a composition is bound to the name of its S2P variant: dict, mapping
        # and lua rewrite the symbols, so the host reports a separate pronunciation layer. A table
        # whose every usable row keeps the symbols of its key contradicts that name, and the report
        # would describe a layer that the composition does not have (variants guide §3.2). A
        # mapping table without a usable row contradicts it for the same reason: with no entry to
        # apply, its conversion is the split of the pronunciation, which is what direct produces.
        # An empty dict table is not reported: a dict row is looked up as a whole, so a composition
        # with such a table produces an empty sequence instead, which is a different defect and
        # shows up as missing phonemes rather than as a layer that does not exist.
        if (declaration.get("interface") == S2P_INTERFACE and declaration.get("level") == 1
                and variant in TABLE_VARIANTS):
            configuration = declaration.get("configuration")
            file = configuration.get("file") if isinstance(configuration, dict) else None
            path = inference_paths.get(entry_id)
            if path is not None and isinstance(file, str) and file:
                # The loader rewrites a backslash into a separator before it opens the file
                # (pathFromManifest in src/util/linguistutil/src/ManifestValues.cpp), so a declared
                # path that uses one names the same file on both platforms.
                table = read_table(path.parent / file.replace("\\", "/"), units_bytes)
                if table == IDENTITY:
                    warnings.append(
                        f"{desc['id']}:{entry_id}: every row of the {variant} table keeps the "
                        f"symbols of its pronunciation, so the composition would be reported as "
                        f"holding a separate pronunciation layer; use the direct variant if the "
                        f"table only splits")
                elif table == NO_USABLE_ROW and variant == "mapping":
                    warnings.append(
                        f"{desc['id']}:{entry_id}: the mapping table holds no usable row, so the "
                        f"composition produces the same symbols as direct; use the direct variant "
                        f"if the table is meant to be empty")

        if variant != "pipe-chain":
            continue
        exports = declaration.get("exports", {})
        open_chain = unbounded_chain(declaration)
        if open_chain and "symbols" in exports and not exports.get("openSet"):
            warnings.append(
                f"{desc['id']}:{entry_id}: the chain ends by returning the original word, so its "
                f"symbols list cannot be complete; declare openSet")
        if not open_chain and exports.get("openSet"):
            warnings.append(
                f"{desc['id']}:{entry_id}: openSet is declared, but no step can produce output "
                f"outside the chain's tables")

    for entry in contributions.get("singer", []):
        path = (directory / entry["path"]).resolve()
        if not path.is_file():
            continue
        declaration = load_json(path)
        # A singer routes each language handle to an import role. A role that no language routes
        # to is unreachable, and the domain contract requires the lint to report it. Only imports
        # that lead to a linguist contribution are considered: the other roles of the singer, such
        # as its acoustic and vocoder models, are bound by the singer provider and do not appear
        # in the language map.
        exports = declaration.get("exports")
        languages = exports.get("languages") if isinstance(exports, dict) else None
        routed = ({role for role in languages.values() if isinstance(role, str)}
                  if isinstance(languages, dict) else set())
        for item in declaration.get("imports", []):
            role = item.get("role")
            ref = item.get("ref", "")
            category = ref.rsplit(":", 1)[-1].split("/", 1)[0] if ":" in ref else ""
            if category != "linguist":
                continue
            if role and role not in routed:
                warnings.append(
                    f"{desc['id']}:{entry['id']}: import role {role!r} is not referenced by any "
                    f"language and is therefore unreachable")


def check_dependencies(packages: list, errors: list, warnings: list) -> None:
    """Checks dependency targets against the candidate intervals of their target packages.

    The loader satisfies a dependency from a candidate whose closed interval [compatVersion,
    version] contains the dependency target. A dependency whose target falls outside every
    candidate interval cannot resolve, and the lint rejects it before publication. When several
    candidate directories share one package id, every candidate is kept and the check passes if at
    least one interval contains the target.

    A package whose compatVersion equals its version declares a single-point interval. That is
    correct only for a first release whose fourth version component is 0, so the lint warns about a
    single-point interval at a nonzero packaging revision.
    """
    # check_desc already reports ids and versions that the loader rejects, including
    # unrepresentable version components. A package with such an id or version is excluded from
    # the comparisons below, which would only repeat that finding less clearly.
    known = {}
    for directory in packages:
        desc = load_json(directory / "desc.json")
        package_id = desc.get("id")
        version_text = desc.get("version")
        compat_text = desc.get("compatVersion", version_text)
        version = parse_version(version_text)
        compat = parse_version(compat_text)
        if (not is_package_id(package_id)
                or not is_representable_version(version)
                or not is_representable_version(compat)):
            continue
        known.setdefault(package_id, []).append((compat_text, version_text, compat, version))

    for directory in packages:
        desc = load_json(directory / "desc.json")
        package_id = desc.get("id")
        version_text = desc.get("version")
        compat_text = desc.get("compatVersion", version_text)
        version = parse_version(version_text)
        compat = parse_version(compat_text)
        # A floor equal to the version is correct only for a first release, whose fourth version
        # component is 0.
        if (is_package_id(package_id) and is_representable_version(version)
                and is_representable_version(compat)
                and version == compat and version[3] != 0):
            warnings.append(
                f"{package_id}: compatVersion equals version ({version_text}), which declares "
                f"this package incompatible with every earlier revision. A packaging revision "
                f"changes none of the public surfaces that would require raising the floor")

        dependencies = desc.get("dependencies")
        if not isinstance(dependencies, list):
            continue
        for dependency in dependencies:
            if not isinstance(dependency, dict):
                continue
            dependency_id = dependency.get("id")
            if not is_package_id(dependency_id):
                continue
            candidates = known.get(dependency_id)
            if not candidates:
                continue  # target not among the given packages; not checked
            requested_text = dependency.get("version")
            requested = parse_version(requested_text)
            if not is_representable_version(requested):
                continue
            if any(compat <= requested <= version for _, _, compat, version in candidates):
                continue
            intervals = ", ".join(f"[{compat_text}, {version_text}]"
                                  for compat_text, version_text, _, _ in candidates)
            errors.append(
                f"{package_id}: depends on {dependency_id} {requested_text}, but no candidate "
                f"of {dependency_id} covers that version; the candidate intervals are "
                f"{intervals}. A dependency must target a version within [compatVersion, version] "
                f"of at least one candidate")


def model_phoneme_tables(directory: Path) -> list:
    """Returns the raw key set of every phoneme table in the package.

    A table stores a phoneme either prefixed with its language (`cmn/AP`) or bare (`AP`). The
    distinction matters: a bare key is a claim that the phoneme carries no language, so the
    matched-per-language rule below can only use it when every table makes that claim.
    """
    tables = []
    for table in sorted(directory.glob("inferences/*/phonemes.json")):
        document = load_json(table)
        if isinstance(document, dict):
            tables.append(set(document))
    return tables


def check_phoneme_coverage(desc: dict, directory: Path, warnings: list) -> None:
    """Reports declared phonemes that no model of the package can consume.

    A linguist states the inventory it can produce. If a model cannot consume an entry, the failure
    surfaces at run time as a phoneme the chain emits and the model rejects, or as a silent gap in
    the rendering. The check is skipped for a linguist that declares `openSet`, because such an
    inventory is incomplete by design and the specification says so.

    A declared phoneme is consumable when some table carries it under the language of the declaring
    linguist, or when every table carries it bare, which is how a table states that the phoneme is
    language independent. Matching against the union of all tables instead would let an entry of one
    language vouch for a declaration made in another, which is how a real gap stayed hidden.
    """
    tables = model_phoneme_tables(directory)
    if not tables:
        return
    for entry in desc.get("contributions", {}).get(LINGUIST_CATEGORY, []):
        declaration = load_json((directory / entry["path"]).resolve())
        exports = declaration.get("exports", {})
        if exports.get("openSet"):
            continue
        declared = exports.get("phonemes")
        if not isinstance(declared, list):
            continue
        language = declaration.get("language")
        for phoneme in declared:
            if not isinstance(phoneme, str):
                continue
            if language and any(f"{language}/{phoneme}" in table for table in tables):
                continue
            if all(phoneme in table for table in tables):
                continue
            warnings.append(
                f"{desc['id']}:{entry['id']}: exports.phonemes declares {phoneme!r}, which no "
                f"phonemes.json of this package consumes for language {language!r}, so the chain "
                f"can emit a phoneme that no model can consume")


def check_package(directory: Path, schemas: Schemas, grammar: IdentityGrammar,
                  packages: PackageSet, errors: list, warnings: list) -> int:
    desc = load_json(directory / "desc.json")
    check_desc(desc, str(desc.get("id", directory.name)), errors)
    check_phoneme_coverage(desc, directory, warnings)
    checked = 0
    for entry in desc.get("contributions", {}).get(SINGER_CATEGORY, []):
        path = (directory / entry["path"]).resolve()
        if path.is_file():
            declaration = load_json(path)
            where = f"{desc['id']}:{entry['id']}"
            check_singer_languages(declaration, grammar, where, errors)
            check_singer_targets(declaration, directory, packages, where, errors)
    for category, entries in desc.get("contributions", {}).items():
        for entry in entries:
            path = (directory / entry["path"]).resolve()
            if not path.is_file():
                errors.append(f"{directory.name}/{entry['id']}: {entry['path']} is missing")
                continue
            declaration = load_json(path)
            key = (declaration.get("interface"), declaration.get("level"))
            prefix = CONTRACTS.get(key)
            where = f"{desc['id']}:{entry['id']}"
            check_import_dependencies(desc, declaration, where, errors)
            if key in ((ROLE_INTERFACES[ROLE_G2P], 1), (ROLE_INTERFACES[ROLE_S2P], 1)):
                exports = declaration.get("exports", {})
                if not isinstance(exports, dict) or not exports.get("languages"):
                    warnings.append(
                        f"{where}: the {key[0]} declaration declares no exports.languages; no "
                        f"consumer can check its language pair statically")
            if category == INFERENCE_CATEGORY:
                check_chain_configuration(declaration, where, errors)
            if key == (ACOUSTIC_INTERFACE, 1):
                check_acoustic_controls(declaration, f"{where} acoustic", warnings)
            if prefix is None:
                # The loader interprets such a declaration through the provider registered for its
                # triple, and this lint has no schema for it. The declaration is reported instead of
                # passing silently, so that a misspelled interface is detected before load.
                if category in (LINGUIST_CATEGORY, INFERENCE_CATEGORY):
                    warnings.append(f"{where}: interface {key[0]!r} Level {key[1]!r} has no "
                                    f"schema in this lint; its exports and import options are "
                                    f"not checked")
                continue
            if prefix == "linguist-1":
                check_identity(declaration, grammar, where, errors)
            check_linguist_targets(declaration, directory, packages, where, errors)
            field = STRING_SET_FIELDS.get(prefix)
            exports = declaration.get("exports")
            if field is not None and isinstance(exports, dict) and field in exports:
                check_string_set(exports[field], field, path.parent, where, errors)
            validate(declaration.get("exports", {}),
                     schemas.resolve(f"{prefix}-exports.schema.json"), schemas,
                     f"{where} exports", errors)
            for i, item in enumerate(declaration.get("imports", [])):
                if "options" in item:
                    validate(item["options"],
                             schemas.resolve(f"{prefix}-import-options.schema.json"), schemas,
                             f"{where} imports[{i}].options", errors)
            checked += 1
    return checked


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="+", type=Path,
                        help="directories holding packages, or packages themselves")
    parser.add_argument("--schemas", type=Path,
                        default=Path(__file__).resolve().parent.parent / "docs" / "schemas",
                        help="directory of the contract schemas (default: docs/schemas)")
    args = parser.parse_args()

    schemas = Schemas(args.schemas)
    grammar = IdentityGrammar(schemas)
    packages, errors, checked = [], [], 0
    for root in args.roots:
        if not root.is_dir():
            continue
        if (root / "desc.json").is_file():
            packages.append(root)
            continue
        packages += [p for p in sorted(root.iterdir()) if (p / "desc.json").is_file()]

    if not packages:
        print("no packages found", file=sys.stderr)
        return 1
    warnings = []
    # An unreadable declaration, or a declaration without a field the script reads, is reported as
    # an error against its package, and the remaining packages are still checked.
    readable = []
    index = PackageSet()
    for package in packages:
        try:
            index.add(package)
            readable.append(package)
        except (OSError, ValueError) as error:
            errors.append(f"{package.name}: {error}")
    for package in readable:
        try:
            checked += check_package(package, schemas, grammar, index, errors, warnings)
            lint_package(package, warnings, index)
        except (OSError, ValueError) as error:
            errors.append(f"{package.name}: {error}")
        except (KeyError, TypeError, AttributeError) as error:
            errors.append(f"{package.name}: a declaration is malformed at a field the lint reads "
                          f"({type(error).__name__}: {error})")
    try:
        check_dependencies(readable, errors, warnings)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        errors.append(f"dependency check: a declaration is malformed ({type(error).__name__}: "
                      f"{error})")

    for warning in sorted(warnings):
        print(f"warning: {warning}")
    for error in errors:
        print(f"error: {error}")
    print(f"checked {checked} declarations in {len(packages)} packages, "
          f"{len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
