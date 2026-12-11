# wolf 链推理契约（L3）

## 1. 目的与读者

本文是 G2P、S2P、Onset 三份推理契约的 Level 1 规范，规定模块声明哪些键、宿主与解释器每次调用交换什么、C++ 面用哪些类型承载。任务的创建、并发、取消、停等与失败降级不在本文范围，见 [LinguistRuntime.md](LinguistRuntime.md)。上位规范为 [spec 2.4](https://github.com/diffscope/synthrt/blob/main/docs/ds-spec-2.4.md)。读者有两类。编写推理解释器与语言包的作者，需要知道必须实现什么、可以声明什么。对接 wolf 的宿主开发者，需要知道能依赖哪些类型与取值。

三份契约都只发布 Level 1，模块属于 synthrt 内置 `inference` 类别：解释器派生 `srt::InferenceInterpreter`，插件嵌入 IID `org.openvpi.synthrt.plugin.InferenceInterpreter`。wolf 只为这些契约发布头文件与解释器插件，不注册新类别（插件安装布局见 [LinguistRuntime.md](LinguistRuntime.md) 的「插件安装布局」）。role 名与基数由语言组合规定，见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「imports（组合规则）」。各变体的 `configuration` 与行为见 [LinguistVariants.md](LinguistVariants.md) 的「收录变体清单」。

各 (interface, level) 的 `exports` 与 `imports[].options` 有机器可读 schema，位于 `docs/schemas/`：`g2p-1-exports.schema.json`、`s2p-1-exports.schema.json`、`onset-1-exports.schema.json` 与三份 `*-1-import-options.schema.json`，共享定义 `language-scheme.schema.json` 与 `string-set.schema.json`。

| interface | 语言侧 role | 转换 | 收录变体 |
| :-- | :-- | :-- | :-- |
| `org.openvpi.wolf.inference.G2P` | `linguist/g2p`（恰好 1） | 歌词 → 发音 | `pipe-chain`、`algo-pinyin`、`multig2p-onnx` |
| `org.openvpi.wolf.inference.S2P` | `linguist/s2p`（0..1） | 发音 → 音素序列 | `dict`、`direct`、`mapping`、`lua` |
| `org.openvpi.wolf.inference.Onset` | `linguist/onset`（0..1） | 音素 → onset 标记 | `rule`、`lua` |

## 2. 共同模型

### 2.1 角色绑定

三份契约本身不定义 role 词汇，也不感知调用方。一次转换中 G2P 吃歌词、S2P 吃 G2P 的发音、Onset 吃 S2P 的音素序列，这是运行时装配的结果，不是契约之间的依赖，三份契约互不引用对方的类型。

### 2.2 Level

`(interface, level)` 决定 `exports` 与 `imports[].options` 的词汇。三份契约当前只有 Level 1，头文件位于 `include/wolf/Api/Inferences/<Contract>/1/`。目标 level 不改变 role 与匹配规则，见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「目标契约与 level」。递增 Level 或另立 interface 的判据见 spec 2.4 与 [LinguistVariants.md](LinguistVariants.md) 的「变体治理」。

### 2.3 执行体接口

三份契约的执行体方法面相同。`initialize(const InitArgs &)` 初始化。`start(const StartInput &)` 同步执行一批，返回 `srt::Expected<std::unique_ptr<Result>>`。`startAsync(std::shared_ptr<const StartInput>, AsyncCallback)` 异步执行同一批，经回调交付结果。一个执行体只承载一个在飞任务，并发靠创建多个执行体实现，不靠在同一执行体上并发启动。停止时返回已完成的部分，见 [LinguistRuntime.md](LinguistRuntime.md) 的「单任务模型：一条链对应一棵子树与一个在飞任务」与「停止语义」。

### 2.4 批次形状

输入与输出都是有序序列，逐元素一一对应：G2P 一批词，S2P 一批发音串，Onset 一批音素序列。单个单元失败或未命中不改变序位。批级异常（驱动不可用、资源失效、脚本崩溃）以 `Expected` 错误整体返回，不用空产出顶替。逐单元 error 通道只有 G2P 有，S2P 与 Onset 的未命中是良定义产出，见各自小节。

### 2.5 共享语言键

`LanguageScheme`（`wolf::Api::Common::L1`）是 `(language, scheme)` 二元组：`language` 为 ISO 639-3 代码（`[a-z]{3}`），`scheme` 匹配 `[a-z0-9]+(-[a-z0-9]+)*`。同一 `scheme` 名在两个 `language` 下不代表可互换的体系，比较因此覆盖两个字段。它是本契约族唯一的匹配键，贡献 ID 不参与匹配。G2P 与 S2P 的 `exports.languages` 和执行体绑定的二元组都用它，Onset 不用。实现内部的子资源标识（如 `eng/default`）不越出模块边界。

### 2.6 exports 的三种要素

三份契约的 `exports` 都从三种要素取子集，`exports` 块可整体省略：

| 要素 | 出现的契约 | 说明 |
| :-- | :-- | :-- |
| `languages` | G2P、S2P | 二元组数组，元素互不重复 |
| 字符串集 | 三者各有一个键名 | G2P `symbols`、S2P `phonemes`、Onset `knownPhonemes` |
| `openSet` | G2P、S2P | 布尔，缺省 `false` |

字符串集可写成内联数组或指向 JSON 数组的路径，路径相对声明文件所在目录，元素非空且互不重复。三个字符串集都可省略，省略不阻碍加载，只是少一侧可做静态比对，宿主应告警。`openSet` 缺省 `false` 表示字符串集是全集，`true` 表示它是已知部分。它的含义与宿主可据此做什么，见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「`openSet`：非全集清单的声明」。本文只记录哪个契约有这个键以及缺省值。`exports` 出现未知键、字符串集元素为空或重复、`languages` 格式不符、`openSet` 非布尔，都是加载期失败（`InvalidFormat`），不是告警。

### 2.7 空格定界

空格是发音层的保留定界符。含空格的串是以空格定界的序列，逐段处理。不含空格的串是单一待处理的发音单元。字符串集按同一切分计数，因此 G2P 的输出形状可直接作为 S2P 的输入形状。参与该约定的只有 G2P 的产出与 S2P 的输入，Onset 的音素序列已经是数组。

## 3. `org.openvpi.wolf.inference.G2P`

歌词文本 → 发音（grapheme-to-phoneme）。宿主面的主转换器，直接占据语言的 `linguist/g2p` role。

### 3.1 exports

| name | type | 必选 | 说明 |
| :-: | :-: | :-: | :-- |
| `languages` | array&lt;{language, scheme}&gt; | 否 | 本模块**能产出**的二元组 |
| `symbols` | path \| array&lt;string&gt; | 否 | 可能输出的原子符号清单 |
| `openSet` | boolean | 否 | 缺省 `false` |

`symbols` 的产出含空格时按空格拆分后计入，不含空格时整串为一个符号，音节这类发音单元也可以是符号。省略 `symbols` 时宿主无法比对产出与语言链末端音素，应告警。`symbols` 与音素类清单不做跨键比对，理由与执行方见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「归编辑期 lint 的比对」。

### 3.2 imports 与 options

`imports[].options` **无词汇**。省略 `options` 时框架交付空 object，显式给 `null` 或任何键都返回 `InvalidFormat`，校验由 `requireNoImportOptions` 统一执行。`imports` 的 role 词汇也不由本契约规定，`pipe-chain` 用 model step 的 `role` 指向自身 `imports` 中绑定到 G2P 的后端，见 [LinguistVariants.md](LinguistVariants.md) 的「`pipe-chain`（编排类 G2P）」。

语言不经 import options 选定。执行体创建时经 `RuntimeOptions.binding` 注入一个二元组，生命周期内不变，运行时 IO 与 `exports` 都不重复语言参数。宿主需要多个语言时创建多个执行体。

### 3.3 configuration

由变体全权规定，路径相对声明文件所在目录。键汇见 [LinguistVariants.md](LinguistVariants.md) 的「`configuration` 公约」与各变体小节。

### 3.4 variables

| variable | I/O | type | 说明 |
| :-: | :-: | :-: | :-- |
| `lyric` | input | string | 歌词单元，一个词或一个分片 |
| `pronunciation` | output | string | 主发音 |
| `candidates` | output | array&lt;string&gt; | 候选发音，首个元素即主发音 |
| `mode` | output | enum | `convert` 转换 / `copy` 原词保留 / `skip` 空词跳过 |
| `error` | output | enum | 失败类型，值域见「错误值域与输出共现」 |
| `hitSource` | output | enum | 可选诊断：`dict` / `model` / `rule` / `fallback` |

`hitSource` 只在 `mode=convert` 且模块能判定来源时出现，省略时 C++ 面取 `HitSource::Unspecified`，宿主不得依赖它存在。变体只可使用这四个取值。`copy` 不是转换来源，`fallback` 专指转换词经兜底步产出的结果。

### 3.5 输入合法性判定次序

先命中者生效，均未命中则正常受理。第一，空串或仅含空白字符（`classifyLyric` 按 ASCII 空白判定）的词按 `mode=skip` 产出，无发音与候选。第二，其余含空白字符的词把原词写入 `pronunciation`，携带 `error=InvalidInput`，`mode` 与 `candidates` 无定义。

### 3.6 错误值域与输出共现

`error` 为空即成功，非空即失败。成功在 C++ 面为 `Error::None`（`G2pApiL1.h:40-48` 的 `Error`）。Level 1 固定六个失败取值：

| 值 | 含义 |
| :-- | :-- |
| `InvalidInput` | 输入非法，如含空白的词 |
| `ModelInferenceFailed` | 后端推理失败 |
| `PhonemeGenerationFailed` | 转换与兜底都没有产出 |
| `DriverUnavailable` | 推理驱动不可用 |
| `NotInitialized` | 模块未初始化 |
| `UnknownError` | 其他未分类失败 |

变体不得自定义取值。各取值的具体触发条件见 [LinguistVariants.md](LinguistVariants.md) 的变体小节。失败的词保留序位，`mode` 与 `candidates` 无定义，如何处置失败词由宿主决定。

成功产出（`error` 为空）的共现约束：

| `mode` | 约束 |
| :-- | :-- |
| `skip` | `pronunciation` 与 `candidates` 均为空 |
| `copy` | `pronunciation` 为原词，不带 `candidates` |
| `convert` | `pronunciation` 即 `candidates` 的首个元素 |

## 4. `org.openvpi.wolf.inference.S2P`

发音字符串 → 音素序列。输入形态已由空格定界统一，宿主已有音素序列、只需切分或映射时也应调用本接口。

### 4.1 exports

| name | type | 必选 | 说明 |
| :-: | :-: | :-: | :-- |
| `languages` | array&lt;{language, scheme}&gt; | 否 | 本模块**能消费**的二元组 |
| `phonemes` | path \| array&lt;string&gt; | 否 | 可能产出的音素清单（产出集） |
| `openSet` | boolean | 否 | 缺省 `false` |

`phonemes` 是产出集，不是识别集，保留音素不列入。它只服务宿主的静态比对与告警，方向为产出集 ⊆ 语言链末端的 `phonemes`，比对结果不构成加载失败，见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「对齐基准」与「归编辑期 lint 的比对」。`dict` 与 `mapping` 的清单可由表静态推导，`direct` 与 `lua` 不能，后两者由作者显式补齐或省略。

### 4.2 imports 与 options

`imports[].options` **无词汇**，校验规则与 G2P 相同，非空 object 返回 `InvalidFormat`。`RuntimeOptions.binding` 携带执行体绑定的二元组，运行时 IO 不带语言参数。

### 4.3 configuration

由变体规定，见 [LinguistVariants.md](LinguistVariants.md) 的「`configuration` 公约」与「收录变体清单」中 S2P 一节。

### 4.4 variables 与失败语义

| variable | I/O | type | 说明 |
| :-: | :-: | :-: | :-- |
| `pronunciation` | input | string | 发音字符串 |
| `phonemes` | output | array&lt;string&gt; | 该发音的音素序列 |

Level 1 不定义逐单元 error 通道。一个发音没有命中时产出空序列，**未命中不是失败**。批无法进行时由 `start` 返回 `Expected` 错误。实现应使真正的异常路径走整批失败，以便宿主区分正常未命中与异常静默。

### 4.5 约束

- 逐单元输出是音素列表，不与输入等长：`direct` 按空格切分，`dict` 按整串查表，`mapping` 逐音素替换，`lua` 由脚本给出。
- `mapping` 的目标列只允许一个音素，多音素的目标列在加载期判错（`S2pTables.cpp:117-121`），因此替换不改变单元数。
- 输出不含候选、分数或语境信息。

## 5. `org.openvpi.wolf.inference.Onset`

音素序列 → onset 位置标记。

### 5.1 exports

| name | type | 必选 | 说明 |
| :-: | :-: | :-: | :-- |
| `knownPhonemes` | path \| array&lt;string&gt; | 否 | 可识别并参与匹配的音素集（识别集） |

本契约不声明 `languages`，也不设 `openSet`（`OnsetInterpreter.cpp:34` 的 exports 形状不含这两个键）。`knownPhonemes` 从定义起就是下界：通配段覆盖清单外的音素，识别集低估不构成缺陷。省略该键不阻碍加载，只是无法做覆盖比对，宿主应告警。

### 5.2 imports 与 options

`imports[].options` **无词汇**，非空 object 返回 `InvalidFormat`。`RuntimeOptions` 不携带 `binding`：Onset 不参与注音体系匹配，调用方无需绑定二元组。

### 5.3 configuration

`rule` 读规则 JSON，`lua` 读脚本，见 [LinguistVariants.md](LinguistVariants.md) 的「Onset（`org.openvpi.wolf.inference.Onset`）」与「`lua`（脚本类 S2P / Onset）」。

### 5.4 variables 与失败语义

| variable | I/O | type | 说明 |
| :-: | :-: | :-: | :-- |
| `phonemes` | input | array&lt;string&gt; | 音素序列 |
| `onsets` | output | array&lt;boolean&gt; | 与输入等长的 onset 标记 |

未覆盖的位置输出 `false`，这是合法的目标语义，不是错误，规则细节见 [LinguistVariants.md](LinguistVariants.md) 的「Onset（`org.openvpi.wolf.inference.Onset`）」。Level 1 不定义逐单元 error 通道，批无法进行时由 `start` 返回 `Expected` 错误。

### 5.5 约束

- `onsets` 与输入等长。`true` 的位置是一个词的起点，`false` 的音素归入前一个词（见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「Onset 缺席时的规定产出」）。
- `knownPhonemes` 是识别集，与 S2P `phonemes` 的产出集含义不同，两键的比对逻辑不得混用。
- 覆盖比对只按已声明下界解释，且仅告警。被通配 `"*"` 覆盖的音素不得告警，见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「归编辑期 lint 的比对」。

## 6. C++ 面

契约头文件位于 `include/wolf/Api/Inferences/`，共享类型在 `Common/1/CommonApiL1.h`。

| 契约 | 命名空间 | 头文件 |
| :-- | :-- | :-- |
| G2P | `wolf::Api::G2p::L1` | `G2p/1/G2pApiL1.h` |
| S2P | `wolf::Api::S2p::L1` | `S2p/1/S2pApiL1.h` |
| Onset | `wolf::Api::Onset::L1` | `Onset/1/OnsetApiL1.h` |

三份契约的类型名相同，都不带契约名前缀，由命名空间区分。各头文件另有 `Contract` 常量，值为本契约的 `(interface, 1)`。

| 类 | 基类 | G2P 承载 | S2P 承载 | Onset 承载 |
| :-- | :-- | :-- | :-- | :-- |
| `Exports` | `srt::ContribExports` | `languages`、`symbols`、`openSet` | `languages`、`phonemes`、`openSet`、`preservesSymbols` | `knownPhonemes` |
| `ImportOptions` | `srt::ContribImportOptions` | 空 | 空 | 空 |
| `RuntimeOptions` | `srt::InferenceRuntimeOptions` | `binding` | `binding` | 空 |
| `InitArgs` | `srt::InferenceInitArgs` | 空 | 空 | 空 |
| `StartInput` | `srt::TaskStartInput` | `lyrics` | `pronunciations` | `phonemes` |
| `Result` | `srt::TaskResult` | `words`（`WordOutput`） | `phonemes` | `onsets` |
| `Executive` | `srt::InferenceExecutive` | `initialize` / `start` / `startAsync` | 同左 | 同左 |

`WordOutput` 是 G2P 的逐词结构，字段为 `pronunciation`、`candidates`、`mode`、`error`、`hitSource`。`S2p::L1::Exports::preservesSymbols` 是解释器生成的能力标志，不是清单键（`docs/schemas/s2p-1-exports.schema.json` 不含该键）。该标志对 `direct` 为 `true`，其余变体为 `false`（`S2pInterpreter.cpp:201`）。宿主用它判断组合是否有独立的发音层，见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「发音层是否独立于音素层」。

`Exports`、`ImportOptions`、`RuntimeOptions`、`InitArgs`、`StartInput`、`Result` 的构造函数不接受变体名，只把 `Contract` 交给基类。变体信息在 `configuration` 里以完整三元组声明。

## 7. 指针

语言身份、组合规则、二元组命中与校验分层见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「语言身份」「imports（组合规则）」「二元组命中（本层的核心裁决）」「校验的分层落点」。变体清单、`configuration` 公约与逐变体行为见 [LinguistVariants.md](LinguistVariants.md) 的「收录变体清单」「`configuration` 公约」「变体治理」。执行体树、任务与并发、失败降级、诊断通道见 [LinguistRuntime.md](LinguistRuntime.md) 的「执行体监督树」「任务与并发模型」「失败与降级语义」「诊断通道」。分层索引与文档地图见 [LinguistArchitecture.md](LinguistArchitecture.md) 的「层栈」。
