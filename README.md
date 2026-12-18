# WOLF: Orchestratable Linguistic Framework

[中文](docs/README.zh_CN.md)

wolf is a library that adds the `linguist` contribution category to [synthrt](https://github.com/diffscope/synthrt). It is not a program: an editor or a tool embeds it next to synthrt. It gives a host:

- a language identity `(language, scheme)` and the Level 1 `org.openvpi.wolf.linguist.WolfLinguist` composition contract, which binds a singer language to the G2P, S2P and Onset inference contracts through the fixed roles `linguist/g2p`, `linguist/s2p` and `linguist/onset`;
- plugins that interpret those contracts, and a pipeline extension that runs them per singer language with depth truncation, cancellation and a shared resource cache;
- a session layer, `wolf::LinguistSession`, which catalogs packages, reports readiness and pools executives.

## Requirements

CMake 3.19 or later, a C++17 compiler, Ninja, Git, and Python 3 for the fixture and lint scripts. Every dependency, including synthrt, is installed by vcpkg from the manifest in `scripts/vcpkg-manifest`.

Ports resolve through two overlays in order, `scripts/vcpkg-ports` in this repository and then the shared overlay that `scripts/vcpkg-sources.json` specifies. This repository's overlay provides three ports. `synthrt-main` is a source build of the synthrt main line, the contribution framework wolf builds on, pinned to a commit on `main`, always building dsinfer and adding ONNX Runtime through its `onnx` feature. `wolf-lang-packages` is data only: the published language packages, installed under `share/wolf/packages` as a package search directory. `cpp-pinyin2` is a source build of the G2P engine that the `pinyin` interpreter links.

The manifest also lists `blake3` for content hashing in the resource cache, `re2` for word classification patterns (the packages use `\p{Han}`, which `std::regex` does not support), `luajit` for the scripted `lua` variants, and `stdcorelib`, `stdcorelib-plugin` and `qmsetup`. `-DWOLF_DISABLE_LUAJIT=ON` builds without LuaJIT even when it is installed, and the `multig2p-onnx` variant cannot run a model without the `onnx` feature.

## Build

The dependencies are installed with [vcpkg-workspace.cmake](https://github.com/stdware/dev-scripts/blob/main/docs/about-scripts/vcpkg-workspace.md), downloaded into `scripts/`. It checks out vcpkg and the overlays that `scripts/vcpkg-sources.json` specifies into `deps/`, and installs the dependencies there. From the repository root:

```sh
curl -fsSL -o scripts/vcpkg-workspace.cmake https://raw.githubusercontent.com/stdware/dev-scripts/main/scripts/vcpkg-workspace.cmake
cmake -P scripts/vcpkg-workspace.cmake install -- --x-feature=tests
```

`cmake -P scripts/vcpkg-workspace.cmake help` lists the other commands, `--dry-run` prints them without running them, and `scripts/vcpkg-sources.local.json` takes precedence over `scripts/vcpkg-sources.json`. On Windows, download the script with `powershell -Command "Invoke-WebRequest -OutFile scripts/vcpkg-workspace.cmake https://raw.githubusercontent.com/stdware/dev-scripts/main/scripts/vcpkg-workspace.cmake"`. Then configure and build:

```sh
cmake -B build -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE=deps/vcpkg/scripts/buildsystems/vcpkg.cmake \
    -DVCPKG_INSTALLED_DIR=deps/vcpkg/installed \
    -DVCPKG_MANIFEST_MODE=OFF \
    -DCMAKE_INSTALL_PREFIX=<dir> \
    -DCMAKE_BUILD_TYPE=Release

cmake --build build --target all
cmake --build build --target install
```

The overlay must be the revision that synthrt uses, which both repositories obtain by tracking the `main` branch of the shared overlay. Two revisions of `stdcorelib-plugin` share the version string `0.1.0.0#1` but fetch different upstream refs and name the CMake helper differently, so another revision fails at configure time.

## Manifest Features

The features and their defaults are defined in `scripts/vcpkg-manifest/vcpkg.json`, the single source. Pass one after `--` as `--x-feature=<name>`:

- `onnx`: adds ONNX Runtime through `synthrt-main[onnx]`, which the model-backed `multig2p-onnx` variant needs at run time.
- `lang-packages`: installs the published language packages through the `wolf-lang-packages` port, for the tests that read real packages.
- `multi`: installs the shared multilingual G2P backend package through `wolf-lang-packages[multi]`, together with the port's default packages.
- `eng`: installs the English language package through `wolf-lang-packages[eng]`, together with the multilingual backend and the port's default packages.
- `tests`: adds Boost.Test.

## Tests

`-DWOLF_BUILD_TESTS=ON` builds the tests and registers them with CTest, and `ctest --test-dir build` runs them. A data-dependent test exits with status 77 when its data is absent, which CTest reports as skipped.

Language packages come from `WOLF_LANG_PACKAGES_SOURCE`, a directory of unpacked packages, or, when it is empty, from the tree that the `wolf-lang-packages` port installs. The fixture packages are generated rather than committed:

```sh
python3 scripts/make-test-fixtures.py --output build/test-fixtures
cmake -B build -DWOLF_TEST_FIXTURES_SOURCE=build/test-fixtures ...
```

`--check` compares an existing directory against the generator. `scripts/make-voicebank-fixture.py` generates the voicebank fixture that the host flow test reads from `WOLF_VOICEBANK_FIXTURE_SOURCE`. The release that the port pins is listed in [docs/LinguistDistribution.md](docs/LinguistDistribution.md) §4.1.

CI (`.github/workflows/ci.yml`) builds on Linux with `onnx`, `tests`, `lang-packages`, `multi` and `eng` and on Windows with `onnx` and `tests`. It generates the fixtures, runs the declaration lint and its self tests, runs CTest, then installs wolf and builds and runs `.github/consumer` against the installed package, which checks `synthrt::wolf`, the absence of the private `src/util` headers and the plugin category directories.

## Install Layout

Which files `cmake --install` writes is listed in [docs/LinguistDistribution.md](docs/LinguistDistribution.md), section "wolf 的安装内容", and the plugin tree that a host passes to `SynthUnit::setPluginPaths` is described in [docs/LinguistRuntime.md](docs/LinguistRuntime.md), section "插件安装布局".

## The Linguist Contribution

A package lists a linguist in the `contributions.linguist` array of its `desc.json`. Each entry is `{ "id": ..., "path": ... }` and points to a linguist manifest. The entry form is common to all categories (spec 2.4 §功能贡献), and the rules of this category are in [docs/LinguistDomainContract.md](docs/LinguistDomainContract.md).

```json
{
  "interface": "org.openvpi.wolf.linguist.WolfLinguist", "level": 1, "variant": "wolf",
  "language": "cmn", "scheme": "pinyin",
  "exports": { "phonemes": [ "a", "o", "e", "i", "u", "v" ] }, "configuration": {},
  "imports": [ { "role": "linguist/g2p", "ref": ":inference/g2p" },
               { "role": "linguist/s2p", "ref": ":inference/s2p" } ]
}
```

The `(interface, level, variant)` triple selects a provider through synthrt's interpreter discovery, and the provider interprets `exports`, `configuration`, import options, execution factories, validators and extensions for that contract. `language` (ISO 639-3) and `scheme` are fields that the category adds to every declaration and reads before a provider is selected. Relative paths resolve against the directory of the declaration file.

A linguist is referred to like any other contribution, as `vendor/sample:linguist/mandarin` or as `:linguist/mandarin` for a module of the referring package. A reference carries no version: the version it binds comes from the `dependencies` entry of the referring package (spec 2.4 §结构标识符与 ModuleReference 文法).

## Providing a Linguist

Implement `wolf::LinguistProvider` and expose it through a `wolf::LinguistProviderPlugin`. The provider owns all contract-specific behavior, including import options, execution factories, validators and spec extensions:

```cpp
class MyPlugin : public wolf::LinguistProviderPlugin {
public:
    srt::Expected<std::unique_ptr<srt::ContribInterpreter>>
        create(const srt::ContribContractTriplet &triplet) override;
};
STDC_EXPORT_PLUGIN(MyPlugin)
```

The bundled implementation is `src/plugins/linguistproviders/wolflinguist`: `WolfLinguistProvider` supports `org.openvpi.wolf.linguist.WolfLinguist` Level 1, variant `wolf`. wolf registers the category and defines the provider abstraction, but creates no Level 1 runtime object itself. A host reads a declaration with `package->contribution("linguist", "mandarin")->as<wolf::LinguistSpec>()`.

## Linking, not Loading

A `SynthUnit` collects the registered categories once, when it is constructed. wolf registers `linguist` before `main`, so every unit built afterwards has it. A plugin cannot do the same: plugins load through a unit, after that unit has collected its categories. Linking alone is not sufficient either: a linker that drops unreferenced libraries (`--as-needed`, and the MSVC linker for import libraries) removes wolf from a host that uses only the category, so such a host calls `wolf::linkLinguistCategory()` once before it constructs a unit. The function body is empty, and the reference keeps the library on the link line.

## Using wolf from a Host

A package can contribute three kinds of things: `singer` and `inference` come with synthrt, and `linguist` comes with wolf. wolf defines the `linguist` contract, while the G2P, S2P and Onset contracts are specified in [docs/LinguistInferenceContract.md](docs/LinguistInferenceContract.md).

```cmake
cmake_minimum_required(VERSION 3.19)
project(example)
find_package(synthrt-wolf CONFIG REQUIRED)
add_executable(example main.cpp)
target_link_libraries(example synthrt::wolf)
```

A host constructs a `SynthUnit`, passes the package search path to `SynthUnit::setPackagePaths`, passes the `linguistproviders` and `inferenceinterpreters` plugin directories to `SynthUnit::setPluginPaths`, loads packages, and reads a singer's pipeline extension with `WolfPipelineExtension::from(singerSpec)`. `wolf::LinguistSession` wraps the same unit with a catalog, readiness states and an executive pool. Linking wolf is what registers the category, so an executable that wants only linguist contributions available still links it directly rather than relying on a transitive dependency.

## Versioning and ABI

The version is the `project(VERSION)` in [CMakeLists.txt](CMakeLists.txt). **No ABI guarantee applies before 1.0.** Most types a host uses are values in public headers (`LanguageStatus`, `LanguageEntry`, `SingerEntry`, `SingerRef` and every payload under `Api/`): a new field changes their size, a new virtual function changes the vtable of a contract interface such as `WolfPipelineExtension`, and mixing objects compiled against two versions of these headers is undefined behavior rather than a link error, so it produces no diagnostic.

A host must be rebuilt whenever the version changes, because every ABI-breaking change raises the version in the same commit. The installed CMake package uses `AnyNewerVersion` compatibility, so a versioned `find_package(synthrt-wolf)` accepts newer versions and does not detect the rebuild. `wolf::LinguistSession` and `wolf::CancelToken` are held behind a pimpl, so their layout is stable. The public headers are those under `Api/`, `Linguist/`, `Session/` and `Support/`, plus the root header `wolf/wolf_global.h`; the helpers that the plugins share under `src/util` are compiled with hidden visibility, are not installed and are exported by no binary, so a provider built outside this repository depends only on the installed headers and on synthrt.

## Documentation

[docs/LinguistArchitecture.md](docs/LinguistArchitecture.md) is the index of the language domain and holds the complete document map, the single authoritative list; the Chinese version of this file is [docs/README.zh_CN.md](docs/README.zh_CN.md). Entry points:

- [docs/LinguistDomainContract.md](docs/LinguistDomainContract.md): language identity, the Level 1 composition and the singer language mapping.
- [docs/LinguistRuntime.md](docs/LinguistRuntime.md): assembly, tasks, cancellation, failure semantics and host integration.
- [docs/LinguistVariants.md](docs/LinguistVariants.md) and [docs/LinguistDistribution.md](docs/LinguistDistribution.md): the variant surface, packages, versions and the ports.
- [docs/Status.md](docs/Status.md): current state, verification records and open items.

## License and Contributions

wolf is licensed under the Apache License 2.0, see [LICENSE](LICENSE). Commits are one line each, in English, with no AI attribution. Development conventions, including where design records belong, are in [AGENTS.md](AGENTS.md). Design decisions are recorded with A numbers in [docs/LinguistDecisions.md](docs/LinguistDecisions.md), and the upstream specification is spec 2.4 in the synthrt repository (`docs/ds-spec-2.4.md`), of which this repository keeps no copy.
