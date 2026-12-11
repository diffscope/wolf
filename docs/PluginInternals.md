# 插件内部规范

## 1. 目的与读者

**状态：V1（待评审）**。本文规定 `src/plugins/` 内部的写法与约定：骨架与链接、版本与身份、配置与资源解析、错误与诊断、取消与生命周期、契约分派、演进检查。层语义、契约词汇、变体键汇与发布面各有专文，本文只引用。读者是新增或修改插件、审阅插件改动的人。

约定：**[规范性]** 是要求，违反即违规。**[现状]** 是对当前实现的事实描述，不构成要求。冲突时的权威顺序为 [spec 2.4](https://github.com/diffscope/synthrt/blob/main/docs/ds-spec-2.4.md) > `LinguistVariants.md` 等面文档 > 本文 > 代码注释。定位方式：引用文档给逐字的小节标题，引用代码给文件与符号，行号只描述当前检视，不作锚点。R1–R26 适用于 `src/plugins/`、`src/util/` 与 `src/lib/Support/` 中被插件使用的部分，库的一般约定不在本文。

## 2. 骨架与构建

**[现状]** 六个推理解释器插件结构相同：`Configuration : srt::ContribConfiguration`、`Executive : ExecutiveBase<XxxApi::Executive, Input, Result>`、`Interpreter : srt::InferenceInterpreter` 与插件类。配置与执行体放在解释器同名 `.cpp` 的匿名命名空间，只由解释器创建，测试经 `createInference()` 够到。解释器类声明在 `<X>Interpreter.h`（lua 的两个解释器在 `LuaInterpreters.h`）。`main.cpp` 只放插件类，其 `create()` 判定三元组。执行体实现 `runBatch()`，析构时先 `quit()` 后 `wait()`。

**[现状]** 连同 linguist provider，七个插件的 CMake 一律经 `src/plugins/CMakeLists.txt` 的 `wolf_add_interpreter_plugin(<target> [LINKS ...] [LINKS_PRIVATE ...])` 声明。它组合 `wolf_add_plugin()`、synthrt 的 `synthrt_add_plugin_objects()` 与 `synthrt_configure_plugin_manifest()`、stdcorelib-plugin 的 `stdc_add_plugin_metadata()`，以所在目录名为插件名与 include 命名空间，`main.cpp` 以外的源编成 OBJECT 库 `<target>_objects` 供插件与测试共用。`LINKS` 给头文件用到的依赖，`LINKS_PRIVATE` 给只有源文件用到的依赖。插件安装在 `lib/synthrt-wolf/plugins/<category>/<name>/`。

**[规范性]** 无状态工具放在 `src/util`，分三个不安装的库：`linguistutil`（`ManifestValues`、`ContractValues`、`Verifier`、`InputRules`）与 `textutil`（`Files`、`Utf8`）是静态库，`executiveutil`（`ExecutiveBase`、`ExecutiveTask`）只有头文件。libwolf 与每个插件各自私有链接用到的库。必须进程内唯一的 `ResourceCache` 与 `logCategory()` 属于公开的 `include/wolf/Support`，在 libwolf 中实现并以 `WOLF_EXPORT` 导出。新增的有状态共享设施归入 libwolf 的 `Support`，新增的无状态工具按功能归入 `src/util`。

**[现状]** 修改 `src/plugins/**` 后至少完成两项检查。两棵已配置的树增量构建：`cmake --build build/cmake`（Release）与 `cmake --build build/cmake-debug`（Debug），两者均为 `WOLF_BUILD_TESTS=ON`。随后运行 `ctest --test-dir build/cmake`。注册清单与数据变量见 `src/tests/auto/CMakeLists.txt`，当前结果见 Status.md 的「验证」。

**[现状]** 测试按层放在 `src/tests/auto/` 的 `util`、`Support`、`Linguist`、`Session`、`Core`、`Api` 与 `plugins` 目录，各层职责写在该目录 `CMakeLists.txt` 的注释中。新增用例用 `wolf_add_test(<层>/<文件> synthrt-wolf ...)` 注册，该宏把目标记入统一设置环境的清单。插件测试在 `src/tests/auto/plugins/<插件名>/`，链接 `<target>_objects`。解释器测试以 `STDC_EXPORT_STATIC_PLUGIN` 注册静态插件，元数据读自插件目录发布的 `plugin.json`（`TestSupport.h` 的 `readPluginManifest()`），因此包加载的是测试链接的解释器而非构建出的插件库。生成物的自洽性由 `test_LinguistSession_ConvertedPackages` 走查，修改声明或生成脚本后必须运行。与宿主的联动不属于本仓。

## 3. 版本与身份

**[规范性] R1 三态处置**：任何由资源声明的版本字段（`formatVersion`、`bundle_version`）按三态处置。必填字段缺失或任何字段非正整数 ⇒ `InvalidFormat`。超过实现上限 ⇒ `FeatureNotSupported`，诊断须同时给出声明值、支持上限与升级指引（见 LinguistVariants.md 的「2.2 格式版本自验」）。字段是否必填见 R2 与 R3。实现为 `readFormatVersion`（`ContractValues.h`，chain 与 pinyin 调用）、`RuleTable::load` 的 `formatVersion` 分支与 `Bundle::load`，上限分别是各插件的 `FORMAT_VERSION`、`RuleTable::FORMAT_VERSION` 与 `Bundle.h` 的 `SUPPORTED_VERSION`。

**[规范性] R1a kind 世代常量不是版本字段**：形如 `s2p-dict-tsv@1` 的世代常量是解析器的缓存身份，资源侧没有承载它的字段。它作为 `parserGeneration` 参与缓存键（`include/wolf/Support/ResourceCache.h` 的 `acquire`，见 LinguistResourceCache.md 的「缓存对象」），提升它本身就是失效机制（R5），因此不适用三态处置。不合法的形状由解析层的严格性拒绝：未知键（R6）、字段数双向严格（R10）、文本规整（R11）。

**[规范性] R2 载体归属**：

| 资源 | 版本载体 |
| :-- | :-- |
| `pipe-chain`、`algo-pinyin` 的 `configuration` | `formatVersion`（必填） |
| S2P、Onset、lua 的 `configuration` | 无（只接受 `file` 键，其余键按 R6 拒绝） |
| Onset `rule` 文件 | 可选 `formatVersion`，缺省视为 1 |
| 资源 bundle（`bundle.json`，multig2p 的 `configuration` 本身无版本字段） | `bundle_version`，上限为 `Bundle.h` 的 `SUPPORTED_VERSION` |
| s2p dict/mapping 与 chain 词典 TSV | kind 语法世代常量（R1a） |
| wolf linguist 的 `configuration` | 无（必须为空 object，`WolfLinguistProvider.cpp` 拒绝非空） |
| Lua 脚本 | 无（脚本即代码） |

**[规范性] R3 版本字段是否必填按存量判定**：只有在新增必填键不会导致既有分发产物加载失败时，`formatVersion` 才可以设为必填。据此 Onset `rule` 文件的 `formatVersion` 为可选，缺省视为 1，声明时按 R1 校验，实现见 `RuleTable::load` 与 `RuleTable::FORMAT_VERSION`。形状演进由缓存世代常量承载（`RULE_KIND`），拼写演进由 R6 约束。

**[规范性] R4 单一真相源**：同一版本或世代常量在一个插件内只定义一处，其余位置引用该定义，上限常量的注释必须说明提升它的后果。**[现状]** chain 的 `DICT_KIND` 与 `FORMAT_VERSION`、s2p 的 `DICT_KIND` 与 `MAPPING_KIND`、onset 的 `RULE_KIND` 各在解释器源文件内。multig2p 的 `BUNDLE_KIND` 与 `VOCABULARY_KIND` 在 `MultiG2pInterpreter.cpp`，`SUPPORTED_VERSION` 在 `Bundle.h`。

**[规范性] R5 形状变更只通过提升世代实现**：一套世代覆盖声明与 `configuration`，另一套覆盖 `configuration` 之外的表与资源（R2）。两套世代各自独立提升，任一方的形状变更必须提升对应的那一份。同一世代内的字段数按 R10 严格校验，新增列属于新世代。不得通过放宽解析器实现形状变更。

## 4. 配置与资源解析

**[规范性] R6 拒绝未知键**：`configuration`、`exports` 与规则对象一律拒绝未知键，诊断须指出上下文与键名，形如 `unknown <上下文> key: <key>` 或 `<上下文> has an unknown key: <key>`（见 LinguistVariants.md 的「2.3 未知键的拒绝」）。实现为 `rejectUnknownKeys`（`ManifestValues.cpp`）、`ContractExports::read`（`ContractValues.cpp`）与各 `createConfiguration` 的键循环。

**[规范性] R7 打开失败的错误码**：资源或表文件缺失 ⇒ `FileNotFound`。文件存在但无法打开或读取中断 ⇒ `FileNotOpen`。存在性不可判定 ⇒ `FileNotOpen`，不得当作缺失。判定依据是带 `error_code` 的 `fs::exists`，实现为 `fileErrorCode(path)`（`Files.cpp`）。`fileError(path, what)` 生成 `<what> not found: <路径>` 与 `failed to open the <what>: <路径>`。`readWholeFile` 的短读生成 `failed to read the <what>: <路径>`。`openForReading` 在打开前把目录判为 `FileNotOpen`。修改错误码属于对外可观察的行为变更。

**[规范性] R8 诊断必须包含文件身份**：格式为「完整路径（经 `stdc::path::to_utf8`）与位置：原因」，行式文件给行号，JSON 给出解析器报告的 `line` 与 `column`。**[现状]** chain 与 s2p 的 `parseError` 给出 `line N`，onset 的 `invalid` 附 `stdc::json::ParseError::message()`。边界如下。文件缺失或不可读通常在解析之前由 `ResourceCache` 报告：`statFile` 的 `failed to size a resource` 与 `failed to stat a resource`，`hashFile` 的 `failed to open a resource for hashing` 与 `failed to read a resource for hashing`，消息均以路径开头，错误码经 `fileErrorCode`。内容非法才由插件报告。`acquireErased` 先 `statFile` 再解析，因此插件侧的 `fileError` 分支是防御性代码。

**[规范性] R9 空表判为失败仅限 TSV 表，且按使用者判定**：chain 词典为空 ⇒ `InvalidFormat`（`ChainDictionary::load` 的 `the dictionary holds no entries`）。s2p 的 dict/mapping 不判空，空表表示无映射，词级失败交由链的兜底处理（见 LinguistVariants.md 的「4.2 step 词汇」）。Onset 规则的空 `rules` 是合法语义，`RuleTable::load` 只要求 `phonemeTypes` 非空。

**[规范性] R10 同一世代内字段数双向严格**：缺列与多列均拒绝，样板为 `S2pTables.cpp` 的 `twoColumns`，消息为 `missing tab separator`、`multiple tab separators`、`empty first column`、`empty second column`。**[现状]** chain 在 `ChainDictionary::load` 内用相同四条消息校验，并把首个制表符之后的全部内容归入发音。

**[规范性] R11 文本规整**：只剥除首行 BOM 与行尾 `\r`（`stripLineDecorations`）。不支持注释行。不得对键列做隐式 trim，空白属于数据。**[现状]** chain 与 s2p 的表读取在每行调用该函数。

**[规范性] R12 读取完整性**：整文件读取必须比较实际读到的字节数与 `fs::file_size` 的结果，短读报 `FileNotOpen`。不得依赖流的状态位，因为经 `rdbuf()` 的复制绕过流提取器，短读不会置位。实现为 `readWholeFile`（`Files.h`），样板为其全部调用方：`DictionaryTable::load`、`MappingTable::load`、`ChainDictionary::load`、`RuleTable::load`、`Bundle::load`、`readScript`、`loadWords` 与 `readJsonFile`。

**[规范性] R13 JSON 读取收敛到单一实现**：帮助函数放在库侧并带上下文参数，以保留各处既有的诊断措辞。**[现状]** 清单与契约值的读取集中在 `linguistutil`（`readJsonFile`、`ContractValues`）。`Bundle.cpp` 的 `readJson` 尚未收敛，落点与签名待定。

**[规范性] R14 大小写折叠按 Unicode 表执行**，或把声明面收窄到可确定的区间。禁止用未经区间与特例核对的奇偶规则代替 Unicode 语义。**[现状]** `lowercaseCodePoint`（`ChainTables.cpp`）分段处理 Latin-1、Latin Extended-A 与西里尔基本区，U+0130、U+0138、U+0139–U+0148、U+0178、U+0179–U+017E 单独处理，其余码位原样返回。

**[规范性] R15 值用作路径前先经闭集校验**：形如 `ref` 的短标识符在拼入路径前必须经白名单校验，样板为 `PinyinEngineRegistry::isKnownRef` 及其调用处 `createEngine`。**[现状]** bundle 的 `files` 条目经 `Decoder::resolveModels` 拒绝绝对路径与 `..` 段（`InvalidFormat`）。`pathFromManifest` 只把反斜杠归一为斜杠，不是越界防护。

## 5. 错误与诊断

**[规范性] R16 失败按三级通道归属**：词级 ⇒ `G2pApi::WordOutput::error`。批级 ⇒ `start` 与 `startAsync` 返回的 `Expected`。加载级 ⇒ Package `Load` 失败（见 LinguistRuntime.md 的「4.1 批级与词级」）。异常路径必须经批级 `Expected` 报告，不得表现为产出为空且无 error。**[现状]** lua 的运行期失败仍使用加载级的 `InvalidFormat`（`LuaSandbox.cpp` 的 `callForStrings` 与 `callForFlags`）。

**[规范性] R17 词级诊断只经 `hitStage` 报告**，不得写入词级 `error`。G2P 模块经 `hitSource` 提供来源，语言执行体映射为 `LinguistApi::HitStage`。兜底成功时 `error` 必须为 `None` 且 `hitSource = Fallback`（见 LinguistVariants.md 的「4.2 step 词汇」）。**[现状]** `runFallback`（`ChainInterpreter.cpp`）按此设置。

**[规范性] R18 日志**统一使用 `wolf::logCategory()`（`include/wolf/Support/Logging.h`）。插件侧只记录不变量，历史沿革在文档而不在注释。**[现状]** `WolfLinguistProvider.cpp` 对未绑定 role 的告警使用该类别。

**[规范性] R21 禁止静默丢项**：对契约枚举的 `switch` 必须穷尽列举全部枚举值（依赖编译期检查）或显式以 `default` 报错，禁止 `default: break;`。**[现状]** `ChainInterpreter.cpp` 的 `classifyLyric` 与 `step.kind`、`PinyinInterpreter.cpp` 的 `verdicts[i]`、`LinguistExecutiveImpl.cpp` 的 `hitSource` 均穷尽全部枚举值，`src/plugins` 内没有 `default` 分支。

## 6. 线程与取消

**[规范性] R19 取消时返回与输入等长的结果并逐词标注**：已完成词保留序位，未处理词以未转换的形状返回，任务状态为 `Canceled`（见 LinguistRuntime.md 的「3.3 停止语义」）。**[现状]** chain 的 `collect(words)` 与 multig2p 的 `result->words.resize` 返回等长结果。pinyin、s2p、onset 与 lua 的 `runBatch` 在停止时返回已完成前缀，即较短的 `Result`，尚未对齐。

**[规范性] R20 停止标志只在 `ExecutiveBase` 中定义与消费**：执行体经 `stopRequested()` 或 `stopFlag()` 读取，`onStop()` 与 `onSettled()` 是钩子。每次 run 结束后以 `m_stopRequested.exchange(false)` 消费，遗留请求不污染下一次 run。**[现状]** 该实现只在 `src/util/executiveutil/ExecutiveBase.h`。

## 7. 契约身份与分派

**[规范性] R22 role 的命名空间**：以 `linguist/` 开头的 role 名属于本契约族的保留命名空间，核心集为 `linguist/g2p`、`linguist/s2p` 与 `linguist/onset`（`LinguistApiL1.h` 的 `ROLE_G2P`、`ROLE_S2P`、`ROLE_ONSET`）。新增核心 role 必须递增契约 `Contract.level`，不得以 `configuration` 键或资源 `formatVersion` 承载。Level 1 的 wolf linguist `configuration` 必须为空 object（`WolfLinguistProvider.cpp`）。validator 对未识别的 role 记一条 `logCategory().srtWarning` 后忽略（`WolfLinguistProvider.cpp` 中三个 role 分支的 `else`），这是承重行为，不得改为拒绝（见 LinguistDomainContract.md 的「3.3 `imports`」）。

**[规范性] R23 `level` 判定写成集合成员判定**，不得写成与单一常量的等值比较。**[现状]** 插件与测试用 `Contract.level()` 等值比较（chain 的 model 步导入校验，s2p 与 lua 的 `create()`），当前 `Contract` 均为 Level 1。引入更高 level 之前须改为集合判定。

**[规范性] R24 manifest 与代码的对应关系由构建或测试保证**：`plugin.json` 的 `interpreters` 条目应由受支持档位集合生成或比对，不手工抄写。**[现状]** 插件 `plugin.json` 手写，与 `create()` 接受的集合之间没有自动比对。先例是测试桩 `stubinference/main.cpp` 的 `g2pDeclaration()` 按构建条件生成声明。

## 8. 格式与演进检查

**[规范性] R25 格式**：全部 C++ 文件符合仓库根目录的 `.clang-format`（基于 LLVM、4 空格缩进、100 列、`PointerAlignment: Right`、`SortIncludes: Never`）。CI 没有格式检查，由本地格式化与评审保证。

**[规范性] R26 注释**：只写不变量与设计理由，不写历史沿革的副本。中英文按文件现状，不整篇改写。

**演进检查清单**：

1. 新增 level 或变体：同步 `plugin.json` 三元组、代码中的 `VARIANT` 与接口常量、目录名、CMake 类别与契约头常量。`create()` 用一次组合判定，诊断含三个分量，偏差样本为 `lua/main.cpp` 的先单独判定变体。
2. 同一插件的多个变体共用参数化的 `Configuration`。正例为测试桩 `stubinference/StubExecutives.cpp` 的 `StubConfiguration`，反例为 `lua/LuaInterpreters.cpp` 的 `S2pConfiguration` 与 `OnsetConfiguration`。
3. 修改 TSV 表语法：提升 kind 世代常量（R5）。
4. 修改规则文件格式：按 R3 判定是否必填，并同步 schema 段与实现。
5. 增加 role 或层级：role 名与 Depth 阶梯集中为单一常量，并更新 validator 与相关检查。
6. 新增枚举值：检查全部 `switch`（R21）。
7. 清理死代码前先全仓搜索，只命中声明与定义的即为死代码。只供测试观察的状态不进入库的导出面，样板为 `ResourceCacheProbe` 与 `ResourceCache_p.h`。
8. 修改分批与邻接语义：后端自行按「原词序中的极大连续可转换段」分批，不得假定调用方已切分（见 LinguistVariants.md 的「4.2 step 词汇」）。
9. 新增被引用的文件：先按 R8 的边界确认故障归属，并按 R2 与 R5 检查版本载体与世代常量。
10. 执行第 2 节的验证通道。新增插件或变体时同时增加 `wolf_add_test`。

## 9. 指针

| 位置 | 内容 |
| :-- | :-- |
| `src/plugins/CMakeLists.txt` | `wolf_add_interpreter_plugin` 与插件安装布局 |
| `src/util/textutil/Files.h` | `fileErrorCode`、`fileError`、`openForReading`、`readWholeFile`、`stripLineDecorations` |
| `src/lib/Support/ResourceCache.cpp` | 尺寸与散列检查、短读报告 |
| `src/tests/auto/CMakeLists.txt` | `wolf_add_test`、分层与测试环境 |
| `src/tests/auto/plugins/CMakeLists.txt` | 插件测试、静态插件与 `<target>_objects` |

文档索引见 [LinguistArchitecture.md](LinguistArchitecture.md) 的「文档地图」。构建、依赖与当前验证结果见 [Status.md](Status.md) 的「验证」。
