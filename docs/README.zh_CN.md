# WOLF：可编排的语言学框架

[English](../README.md)

wolf 是为 [synthrt](https://github.com/diffscope/synthrt) 增加 `linguist` 贡献类别的库。它不是程序，编辑器或工具把它与 synthrt 一起嵌入。它为宿主提供：

- 语言身份 `(language, scheme)` 与 Level 1 的 `org.openvpi.wolf.linguist.WolfLinguist` 组合契约，经固定 role `linguist/g2p`、`linguist/s2p` 与 `linguist/onset` 把歌手语言绑定到 G2P、S2P 与 Onset 三份推理契约。
- 解释这些契约的插件，以及按歌手语言运行它们、带深度截断、取消与共享资源缓存的 pipeline extension。
- 会话层 `wolf::LinguistSession`，提供包目录、就绪状态与执行体池。

## 构建要求

需要 CMake 3.19 或更高版本、C++17 编译器、Ninja、Git，以及用于夹具与 lint 脚本的 Python 3。包括 synthrt 在内的所有依赖都经由 vcpkg 按 `scripts/vcpkg-manifest` 中的清单安装。

端口依次从两个 overlay 解析，先是本仓库的 `scripts/vcpkg-ports`，然后是 `scripts/vcpkg-sources.json` 指定的共享 overlay。本仓库 overlay 提供三个端口。`synthrt-main` 是 synthrt 主线的源码构建，即 wolf 所依赖的贡献框架，按 `main` 上的提交固定，始终构建 dsinfer，其 `onnx` feature 提供 ONNX Runtime。`wolf-lang-packages` 只含数据，即已发布的语言包，安装到 `share/wolf/packages` 作为包搜索目录。`cpp-pinyin2` 是 `pinyin` 解释器所链接的 G2P 引擎的源码构建。

清单还列出 `blake3`（资源缓存的内容哈希）、`re2`（词的分类模式，语言包使用 `\p{Han}` 这类 Unicode 属性类，`std::regex` 不支持）、`luajit`（脚本化的 `lua` 变体），以及 `stdcorelib`、`stdcorelib-plugin` 与 `qmsetup`。`-DWOLF_DISABLE_LUAJIT=ON` 即使 LuaJIT 已安装也会排除它，`multig2p-onnx` 变体在没有 `onnx` feature 时无法运行模型。

## 构建

依赖由 [vcpkg-workspace.cmake](https://github.com/stdware/dev-scripts/blob/main/docs/about-scripts/vcpkg-workspace.md) 安装，该脚本下载到 `scripts/`。它把 `scripts/vcpkg-sources.json` 指定的 vcpkg 与 overlay 检出到 `deps/`，并把依赖安装在那里。在仓库根目录执行：

```sh
curl -fsSL -o scripts/vcpkg-workspace.cmake https://raw.githubusercontent.com/stdware/dev-scripts/main/scripts/vcpkg-workspace.cmake
cmake -P scripts/vcpkg-workspace.cmake install -- --x-feature=tests
```

`cmake -P scripts/vcpkg-workspace.cmake help` 列出其余命令，`--dry-run` 只打印命令而不执行，`scripts/vcpkg-sources.local.json` 优先于 `scripts/vcpkg-sources.json`。在 Windows 上，用 `powershell -Command "Invoke-WebRequest -OutFile scripts/vcpkg-workspace.cmake https://raw.githubusercontent.com/stdware/dev-scripts/main/scripts/vcpkg-workspace.cmake"` 下载脚本。然后配置并构建：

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

overlay 必须与 synthrt 使用的是同一个修订，两个仓库都跟随共享 overlay 的 `main` 分支来保证这一点。`stdcorelib-plugin` 有两个修订的版本字符串同为 `0.1.0.0#1`，却拉取不同的上游 ref，CMake 辅助函数的名字也不同，所以与 synthrt 用的修订不同时会在配置阶段失败。

## 清单 feature

feature 清单与默认值以 `scripts/vcpkg-manifest/vcpkg.json` 为准，那里是唯一的来源。feature 写在 `--` 之后，形如 `--x-feature=<名称>`：

- `onnx`：经由 `synthrt-main[onnx]` 提供 ONNX Runtime，模型后端的 `multig2p-onnx` 变体在运行期需要它。
- `lang-packages`：经由 `wolf-lang-packages` 端口安装已发布的语言包，供读取真实包的测试使用。
- `multi`：经由 `wolf-lang-packages[multi]` 安装共享多语言 G2P 模型后端包，同时带入端口的缺省包。
- `eng`：经由 `wolf-lang-packages[eng]` 安装英语语言包，同时带入多语言模型后端与端口的缺省包。
- `tests`：引入 Boost.Test。

## 测试

`-DWOLF_BUILD_TESTS=ON` 构建测试并注册到 CTest，`ctest --test-dir build` 运行它们。依赖数据的测试在数据缺席时以状态 77 退出，CTest 把它报告为跳过。

语言包来自 `WOLF_LANG_PACKAGES_SOURCE`（放着解包后语言包的目录），该变量为空时来自 `wolf-lang-packages` 端口安装的目录树。夹具包由脚本生成，不入库：

```sh
python3 scripts/make-test-fixtures.py --output build/test-fixtures
cmake -B build -DWOLF_TEST_FIXTURES_SOURCE=build/test-fixtures ...
```

`--check` 把一个已有目录与脚本对比。`scripts/make-voicebank-fixture.py` 生成宿主流程测试从 `WOLF_VOICEBANK_FIXTURE_SOURCE` 读取的声库夹具。端口钉住的发布版列在 [LinguistDistribution.md](LinguistDistribution.md) §4.1。

CI（`.github/workflows/ci.yml`）在 Linux 上以 `onnx`、`tests`、`lang-packages`、`multi` 与 `eng` 构建，在 Windows 上以 `onnx` 与 `tests` 构建。它生成夹具包，运行声明检查及其自测，运行 CTest，然后安装 wolf 并针对安装包构建与运行 `.github/consumer`，检查 `synthrt::wolf`、安装包中没有私有的 `src/util` 头文件，以及插件类别目录存在。

## 安装布局

`cmake --install` 写出的内容列在 [LinguistDistribution.md](LinguistDistribution.md) 的「wolf 的安装内容」一节，宿主传给 `SynthUnit::setPluginPaths` 的插件树描述在 [LinguistRuntime.md](LinguistRuntime.md) 的「插件安装布局」一节。

## Linguist 贡献

包在 `desc.json` 的 `contributions.linguist` 数组中列出 linguist。每个条目形如 `{ "id": ..., "path": ... }`，指向一份 linguist 清单。条目的形式是所有类别通用的（spec 2.4 §功能贡献），本类别的规定见 [LinguistDomainContract.md](LinguistDomainContract.md)。

```json
{
  "interface": "org.openvpi.wolf.linguist.WolfLinguist", "level": 1, "variant": "wolf",
  "language": "cmn", "scheme": "pinyin",
  "exports": { "phonemes": [ "a", "o", "e", "i", "u", "v" ] }, "configuration": {},
  "imports": [ { "role": "linguist/g2p", "ref": ":inference/g2p" },
               { "role": "linguist/s2p", "ref": ":inference/s2p" } ]
}
```

`(interface, level, variant)` 三元组经由 synthrt 的解释器发现选出一个 provider，provider 为该契约解释 `exports`、`configuration`、import options、执行工厂、校验器与扩展。`language`（ISO 639-3）与 `scheme` 是类别加给每份声明的字段，在选出 provider 之前读取。相对路径以声明文件所在目录为基准。

引用 linguist 与引用其他贡献一样，写成 `vendor/sample:linguist/mandarin`，引用发起引用的包自身的模块时写成 `:linguist/mandarin`。引用不带版本，它绑定的版本来自发起引用的包在 `dependencies` 中为该包写的条目（spec 2.4 §结构标识符与 ModuleReference 文法）。

## 提供 linguist

实现 `wolf::LinguistProvider`，并经由 `wolf::LinguistProviderPlugin` 暴露出来。provider 负责一切与契约相关的行为，包括 import options、执行工厂、校验器与 spec 扩展：

```cpp
class MyPlugin : public wolf::LinguistProviderPlugin {
public:
    srt::Expected<std::unique_ptr<srt::ContribInterpreter>>
        create(const srt::ContribContractTriplet &triplet) override;
};
STDC_EXPORT_PLUGIN(MyPlugin)
```

随附的实现位于 `src/plugins/linguistproviders/wolflinguist`：`WolfLinguistProvider` 支持 `org.openvpi.wolf.linguist.WolfLinguist` Level 1、variant `wolf`。wolf 库注册类别并定义 provider 抽象，但它自己不创建 Level 1 的运行时对象。宿主这样读取声明：`package->contribution("linguist", "mandarin")->as<wolf::LinguistSpec>()`。

## 链接而非加载

`SynthUnit` 在构造时收集一次已注册的类别。wolf 在 `main` 之前注册 `linguist`，所以之后构造的每个 unit 都有这个类别。插件做不到这一点：插件经由 unit 加载，此时那个 unit 早已收好了类别。只是链接也还不够：会丢弃未被引用库的链接器（`--as-needed` 下的 ELF 链接器，以及对每个导入库都这样做的 MSVC 链接器）会把 wolf 从一个只用类别、不引用任何 wolf 符号的宿主中丢掉，所以这样的宿主在构造 unit 之前调用一次 `wolf::linkLinguistCategory()`。这个函数体是空的，对它的引用让库留在链接命令里。

## 宿主接入

包的贡献分三类：`singer` 与 `inference` 由 synthrt 提供，`linguist` 由 wolf 提供。wolf 定义 `linguist` 契约，G2P、S2P 与 Onset 三份契约的规定见 [LinguistInferenceContract.md](LinguistInferenceContract.md)。

```cmake
cmake_minimum_required(VERSION 3.19)
project(example)
find_package(synthrt-wolf CONFIG REQUIRED)
add_executable(example main.cpp)
target_link_libraries(example synthrt::wolf)
```

宿主构造 `SynthUnit`，把包搜索路径交给 `SynthUnit::setPackagePaths`，把 `linguistproviders` 与 `inferenceinterpreters` 两个插件目录交给 `SynthUnit::setPluginPaths`，加载包，再用 `WolfPipelineExtension::from(singerSpec)` 取得歌手的 pipeline extension。`wolf::LinguistSession` 在同一个 unit 之上提供目录、就绪状态与执行体池。注册类别的正是对 wolf 的链接，所以即使一个程序只想让 linguist 贡献可用，也要直接链接 wolf，不能指望传递依赖把它带进来。

## 版本与 ABI

版本号见 [CMakeLists.txt](../CMakeLists.txt) 的 `project(VERSION)`。**1.0 之前不作任何 ABI 保证。** 宿主用到的大多数类型都是公开头文件中的值类型（`LanguageStatus`、`LanguageEntry`、`SingerEntry`、`SingerRef` 以及 `Api/` 下的所有载荷）：新增字段会改变这类类型的大小，新增虚函数会改变 `WolfPipelineExtension` 这类契约接口的虚表，混用以两个版本头文件编译出的对象属于未定义行为而不是链接错误，因此不会有任何诊断。

wolf 的版本一变，宿主就必须重新构建，因为每次破坏 ABI 的改动都在同一个提交里抬升版本。安装的 CMake 包以 `AnyNewerVersion` 兼容性写出，所以带版本的 `find_package(synthrt-wolf)` 也接受更新的版本，不会发现需要重新构建。`wolf::LinguistSession` 与 `wolf::CancelToken` 以 pimpl 持有实现，布局在各版本间稳定。公开头文件是 `Api/`、`Linguist/`、`Session/` 与 `Support/` 下的头文件，加上根头 `wolf/wolf_global.h`。插件共用的 `src/util` 辅助代码以隐藏可见性编入静态库，不安装，也没有任何二进制导出它们的符号，所以在本仓库之外构建的 provider 只依赖已安装的头文件与 synthrt。

## 文档地图

[LinguistArchitecture.md](LinguistArchitecture.md) 是语言域的索引，完整文档地图在那里，是唯一的权威清单，本文件的英文版见 [README.md](../README.md)。入口：

- [LinguistDomainContract.md](LinguistDomainContract.md)：语言身份、Level 1 组合契约与歌手语言映射。
- [LinguistRuntime.md](LinguistRuntime.md)：装配、任务、取消、失败语义与宿主接入。
- [LinguistVariants.md](LinguistVariants.md) 与 [LinguistDistribution.md](LinguistDistribution.md)：变体面、包、版本与端口。
- [Status.md](Status.md)：现状、验证记录与未决项。

## 许可与贡献

wolf 以 Apache License 2.0 授权，见 [LICENSE](../LICENSE)。提交信息各写一行，用英文，不带任何 AI 署名。开发约定（包括设计记录该放在哪里）见 [AGENTS.md](../AGENTS.md)。设计决策以 A 编号记录在 [LinguistDecisions.md](LinguistDecisions.md) 中，上位规范是 synthrt 仓库中的 spec 2.4（`docs/ds-spec-2.4.md`），本仓库不保存副本。
