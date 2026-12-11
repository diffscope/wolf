# wolf 语言域架构（索引）

本文是 wolf 语言域的索引，规定分层、跨层约束与校验落点。层内规则、词汇与错误语义在分层文档展开，可证伪事实以当前代码为准，契约规范以上游 spec 2.4 为准，决策与论证只在 [LinguistDecisions.md](LinguistDecisions.md) 维护。读者是维护语言域、编写语言包或接入宿主的开发者。

## 层栈

L0 至 L6 是主栈，变体面与发布面是两个正交平面，不属于主栈。

| 层 | 职责 | 权威文档 |
| :-- | :-- | :-- |
| L0 框架不变量 | synthrt 提供的贡献类别、加载事务、import 绑定与执行体监督树，wolf 只可依赖 | 本文「跨层硬约束」 |
| L1 语言域身份层 | 注册 `linguist` 类别（库加载时静态注册），解析 `(language, scheme)` 身份与可选 `defaultLyric`，规定贡献 ID 书写惯例 | [LinguistDomainContract.md](LinguistDomainContract.md) 的「语言域身份」 |
| L2 语言组合契约层 | `org.openvpi.wolf.linguist.WolfLinguist` 契约、三个固定 role（`linguist/g2p`、`linguist/s2p`、`linguist/onset`）、`exports.phonemes` 与 `openSet`、歌手语言映射 | 同文的「组合契约」「歌手语言映射」 |
| L3 链推理契约层 | G2P、S2P、Onset 三份 `inference` 契约的 IO 词汇与 exports | [LinguistInferenceContract.md](LinguistInferenceContract.md) |
| L4 运行时装配层 | pipeline extension 挂载、执行体树、二元组注入、深度截断与取消 | [LinguistRuntime.md](LinguistRuntime.md) 的「运行时装配层」 |
| L5 宿主接入层 | 解析次序、缺省语言与缺依赖呈现等宿主策略，属建议级，wolf 不实现 | 同文的「宿主接入层（建议级）」 |
| L6 会话层 | 目录快照、就绪三态与负缓存、执行体池、保留标记、取消句柄 | [LinguistSession.md](LinguistSession.md) 的「会话职责」「状态机与缓存」 |

正交面：

- 变体面：`configuration` 键汇与资源格式，见 [LinguistVariants.md](LinguistVariants.md) 的「变体治理」。
- 发布面：包身份、版本兼容区间与分发，见 [LinguistDistribution.md](LinguistDistribution.md) 的「版本兼容模型（规范性）」。

## 跨层硬约束

下表是 wolf 必须遵守的框架事实与设计约束，判据给出可核对的类、函数或行为。

| # | 约束 | 判据 |
| :-- | :-- | :-- |
| F1 | `inference` 是 synthrt 内置类别，其解释器插件实现 `srt::InferenceInterpreter`，插件 IID 为 `org.openvpi.synthrt.plugin.InferenceInterpreter`。wolf 不新增推理类别。 | synthrt 的 `InferenceCategory` 与 `InferenceInterpreterPlugin::IID`，wolf 的推理插件清单 `src/plugins/inferenceinterpreters/CMakeLists.txt` |
| F2 | 模块内 `imports[].role` 必须唯一，重复 role 使整次加载失败。linguist 的三个固定 role 因此基数上界为 1。 | synthrt 包加载器在重复 role 时报 `module import role must be unique` |
| F3 | 子执行体经 `createChild(role, runtimeOptions)` 从自身 spec 的 imports 创建并 adopt 进监督树，也可直接 adopt 已建的执行体。`adoptChild` 不限制同一 role 有多个子执行体，去重由使用方负责。 | `srt::ContribExecutive::createChild` 与 `adoptChild`，`wolf::LinguistExecutiveImpl` 为每个 role 只缓存一个子执行体 |
| F4 | 类别的 `createSpec` 在读声明时执行，早于 Probe 选择 provider 插件，此时 `ContribCreateContext` 已提供展开后的声明与 imports，因此身份与形状校验不依赖 provider。 | `LinguistCategory::createSpec` 只读 JSON |
| F5 | `vars` 由框架展开后从声明对象中删除，类别与解释器都读不到。 | synthrt 包加载器在创建 spec 前删除 `vars` |
| F6 | import 的运行时绑定与执行工厂只由 `imports` 条目产生，`desc.json` 的 `dependencies` 只影响包解析，不产生绑定。 | 框架的 `prepareImportBindings` 只遍历 `spec.imports()` |
| F7 | JSON 对象的成员顺序不可见，对象解析为按键排序的 map，声明顺序在类别与解释器层面已丢失。歌手语言映射的 `languages` 也因此不按书写序排列。 | `srt::JsonObject` 基于 `std::map`，DiffSinger 的 `Exports::languages` 为 `std::map` |
| F8 | Ready-2 的 validator 覆盖本次事务的全部 spec，但只来自本次已加载的解释器。wolf 的 validator 因此能校验 `singer` spec，也可能完全不执行。 | `ContribImportValidator::validateImports` 被逐个调用，validator 随解释器加载注册 |
| C1 | 执行体的 interface、level 与 variant 由被导入声明决定，不能经运行时选项选择。运行时选项的契约身份只有 interface 与 level，换选项不会改变执行体所属的变体。 | `ContribRuntimeOptions` 携带 `ContribContract`，只有 configuration 携带完整三元组 |
| C2 | 一个执行体同时只跑一次转换，k 路并发必须创建 k 个执行体。跨执行体共享解析产物因此在架构上是必需件，不是优化。 | `srt::InferenceExecutive::state()`，`wolf::ResourceCache`（见 [LinguistResourceCache.md](LinguistResourceCache.md) 的「缓存对象」） |
| C3 | 必须恒成立的规则不能只放在 Ready-2。依赖闭包内没有 wolf 的 linguist provider 插件时，wolf 的 import 校验不执行。 | F8 的覆盖面，`WolfLinguistProvider::createImportValidators` |

## 校验矩阵

一次加载事务由 Probe（含读声明与依赖解析）、Acquire（解释 exports 与 configuration）、Ready 三遍（准备绑定、校验、挂载扩展）与 Commit 组成，任何一步失败都使整次加载失败。警告只写入 wolf 日志类别，不改变加载结果。

下表是跨层索引，只回答「哪一层在哪个阶段被校验、权威细节在哪份文档」。逐条判据、取值与错误行为由分层文档维护，本文不重复，避免同一规则两处书写后漂移。

| 阶段 | 校验内容 | 权威细节 |
| :-- | :-- | :-- |
| Probe（读声明） | 声明存在、L1 身份字段文法、贡献条目键集 | [LinguistDomainContract.md](LinguistDomainContract.md) 的「校验分层与 lint 判据」 |
| Probe（依赖解析） | `role` 在模块内唯一、`ref` 形式合法、跨包引用须在 `dependencies` 中声明 | 同上，以及本文 F2、F6 |
| Acquire | L2 的 `exports` 与 `configuration`，L3 三份契约各自的 `exports` | DomainContract 与 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的对应小节 |
| Ready-1 | import 的 `options`，以及三份推理契约的空 options 规则 | 同上两份文档 |
| Ready-2 | `linguist/g2p` 必须存在，出现的 role 其目标契约与执行工厂、二元组命中、歌手语言映射 | DomainContract 的「校验分层与 lint 判据」，覆盖面见本文 F8 与 C3 |
| Ready-3 | pipeline extension 的挂载条件 | [LinguistRuntime.md](LinguistRuntime.md) 的「Pipeline extension」 |
| 运行期 | 深度截断、锁定层的音素与 onset 等长、每个阶段的批次条数等于输入条数 | Runtime 的「失败与降级语义」 |
| 打包与编辑期 | 声明对照 `docs/schemas/`、依赖下沿、`openSet` 推导、S2P 表形状与音素覆盖提示 | `scripts/check-declarations.py` |

## 文档地图

下表是仓库文档清单的唯一权威，[Status.md](Status.md) 只给指针，不另列清单。

| 文档 | 覆盖 |
| :-- | :-- |
| 本文 | 索引、层栈、跨层约束与校验落点 |
| [LinguistDomainContract.md](LinguistDomainContract.md) | L1 与 L2：类别、身份、组合、歌手语言映射、校验落点 |
| [LinguistInferenceContract.md](LinguistInferenceContract.md) | L3：G2P、S2P、Onset 的 IO 词汇、exports 与 Schema |
| [LinguistRuntime.md](LinguistRuntime.md) | L4 与 L5：执行体树、任务与取消、降级、宿主接入 |
| [LinguistSession.md](LinguistSession.md) | L6：目录、就绪态、执行体池、保留词、取消 |
| [LinguistVariants.md](LinguistVariants.md) | 变体面：`configuration` 键汇、收录变体与资源格式 |
| [LinguistDistribution.md](LinguistDistribution.md) | 发布面：包切分、版本兼容、发布渠道与端口 |
| [LinguistResourceCache.md](LinguistResourceCache.md) | 资源缓存：键、归属与生命周期 |
| [PluginInternals.md](PluginInternals.md) | 插件内部规范：骨架、身份分派、诊断与演进检查 |
| [LinguistDecisions.md](LinguistDecisions.md) | 决策台账：全部结论与论证 |
| [schemas/](schemas/) | 四份契约的 `exports` 与 `imports[].options` JSON Schema，加两份共享定义 |
| [Status.md](Status.md) | 现状、验证记录与未决项，文档清单见本文 |
| [README.zh_CN.md](README.zh_CN.md) | 宿主使用、构建与安装 |

## 代码指针

| 位置 | 内容 |
| :-- | :-- |
| `include/wolf/Api/Linguists/` | L1 与 L2 契约面：Contract、role、Exports、Executive、PipelineExtension |
| `include/wolf/Api/Inferences/` | L3 三份契约，`Common/` 为二元组 |
| `include/wolf/Linguist/` | `LinguistCategory`、`LinguistSpec`、provider 与 pipeline 基类、`SingerLanguages` |
| `include/wolf/Session/` | L6 的 `LinguistSession`、目录、就绪态与取消令牌 |
| `include/wolf/Support/` | `ResourceCache`、wolf 日志类别、`ErrorCode` |
| `src/lib/` | 类别、provider 基类、歌手语言读取、会话与 Support 的实现 |
| `src/plugins/linguistproviders/wolflinguist/` | wolf linguist provider：validator、pipeline extension、执行体 |
| `src/plugins/inferenceinterpreters/` | 推理插件：`chain`、`pinyin`、`multig2p`、`s2p`、`onset`、`lua` |
| `src/util/` | 静态库 `linguistutil` 与 `textutil`，以及只有头文件的 `executiveutil` |
| `scripts/` | 声明 lint 与包转换、打包脚本 |
| `docs/schemas/` | 四份契约的 JSON Schema |
