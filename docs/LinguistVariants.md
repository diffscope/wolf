# wolf 语言域变体参考（正交面）

## 目的与读者

本文是变体面，记录各 `variant` 的 `configuration` 键集与资源格式。它与分层主栈正交：契约层只规定「`configuration` 由 `variant` 全权规定」（spec 2.4 的「interface 契约规范」），键集、取值与资源形状由本文规定。

**读者**：编写变体与语言资源的作者，维护解释器的人，以及读取资源格式的打包与 lint 工具作者。逐词语义与错误值域不属本文，见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「3.6 错误值域与输出共现」。

**口径**：本文描述本仓库当前的实现。每个键、缺省值与拒绝条件都能在 `src/plugins/inferenceinterpreters/` 与 `src/util/linguistutil/` 的源码里逐条对照。

本文属 wolf 实现文档，不是对外契约。上位规范为 [spec 2.4](https://github.com/diffscope/synthrt/blob/main/docs/ds-spec-2.4.md)，分层见 [LinguistArchitecture.md](LinguistArchitecture.md)，设计决策见 [LinguistDecisions.md](LinguistDecisions.md)。

## 变体治理

**命名**：`variant` 由实现方定义，加载器按 (`interface`, `level`, `variant`) 三元组全匹配选择 provider，选择与 `configuration` 内容无关（spec 2.4 的「关于 `interface` 与 `variant`」与「模块 provider 发现」）。wolf 收录的变体按契约分别命名：

- G2P 的编排类用 `pipe-` 前缀（`pipe-chain`），规则算法类用 `algo-` 前缀（`algo-pinyin`），模型后端把后端名写进变体名（`multig2p-onnx`）。
- S2P 的三个表与切分类变体取各自方式的名字（`dict`、`direct`、`mapping`），脚本类统一叫 `lua`。
- Onset 的规则类叫 `rule`，脚本类同为 `lua`。

**裸变体名保留**：wolf 定义的三个契约下，不含点号的裸名由 wolf 保留。第三方为这些契约提供变体时使用反向域名（如 `com.vendor.myengine`），与 spec 2.4 的「关于 `interface` 与 `variant`」一致。同一变体名只由一个插件承载是 wolf 的收录纪律，框架本身只规定首个全匹配者当选，后续相同三元组不参与选择。

**新增变体不改契约**：新增一种实现即新增一个变体，`interface` 与 `level` 都不动，既有变体的键集也不受影响，因此新变体可以与旧变体并存于同一契约下。只有能力真正跨界时才动契约，判据同 spec 2.4 的「何时递增 Level」：只与解释器有关就写入 `configuration`，导入方需要而现有词汇够用就用现有词汇表达，导入方需要而词汇表缺词才递增 `level`，输入输出已根本不同才另起 `interface`。

**后端不另立契约**：模型后端与词典查询是编排的内部事务。`multig2p-onnx` 与 `algo-pinyin` 都声明 `G2P` 契约，由 `pipe-chain` 的 `model` 步经 `imports` 使用（见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「3.2 imports 与 options」），因此「纯模型、无编排」是合法的语言链配置。

## `configuration` 公约

`configuration` 的语法完全由变体掌握，契约不设统一的外层形态，也不为它保留公共字段（spec 2.4 的「interface 契约规范」）。本族约定以下几条。

**路径基准**：声明中的路径以该字段所在声明文件的目录为基准解析，`/` 与反斜杠都按分隔符处理，解释器统一经同一个归一化函数转换后再交给文件系统（spec 2.4 的「声明路径」）。`${...}` 变量由加载器在交付声明前统一展开，解释器不得对已展开的字符串再次展开（spec 2.4 的「字符串变量」）。除声明目录外只有一级额外基准：`bundle.json` 记录的文件名以该清单自身所在目录为基准，见下文「`bundle.json`」。

**未知键**：各变体的读取器遇到不认识的键即报错并加载失败，不留缺省值，以免拼写错误静默生效。这是 spec 2.4 的「JSON profile」末句允许的：贡献类别、`interface` 与 `variant` 定义的 object 按各自 schema 处理。拒绝发生在 `configuration` 顶层、`steps` 的步骤条目与各 step 的 `params`、`verify` 条目、`languageMap` 条目，以及 Onset 的规则文件。`bundle.json` 与 `vocabulary.json` 相反，只读取自己认识的键，其余顶层键留给发布侧。

**版本字段**：

| 变体 | 字段 | 必选 | 上限 | 超限 |
| :-- | :-- | :-: | :-: | :-- |
| `pipe-chain` | `configuration.formatVersion` | 是 | 1 | `FeatureNotSupported` |
| `algo-pinyin` | `configuration.formatVersion` | 是 | 1 | `FeatureNotSupported` |
| `multig2p-onnx` | `bundle.json` 的 `bundle_version` | 是 | 1 | `FeatureNotSupported` |
| Onset `rule` | 规则文件的 `formatVersion` | 否 | 1 | `FeatureNotSupported` |
| S2P `dict`、`direct`、`mapping` 与 `lua` | 无版本字段 | — | — | — |

- 版本值是正整数。缺键（在必选的变体上）、非正整数、超过上限都按加载失败处理，不回退，也不按缺省值读。
- Onset 规则文件的 `formatVersion` 省略时按 1 读。该文件在 Acquire 期解析，解析失败即包级加载失败，因此这个键保持可选，缺省视作 1。
- `level` 管理契约能力，`formatVersion` 管理变体内部格式的演进，两层互不替代。
- 发布侧联动：资源格式版本提升视同所在包的破坏性更新，`compatVersion` 必须同步提升（见 [LinguistDistribution.md](LinguistDistribution.md) 的「3.4 wolf 的发布规则」）。

## 收录变体清单

收录的变体共九项登记，其中 `lua` 在 S2P 与 Onset 下同名，由同一个插件按契约分别注册。

| 契约 | 变体 | 承载资源 | 要点 |
| :-- | :-- | :-- | :-- |
| G2P | `pipe-chain` | 词典 TSV、`verify` 词表 | 线性编排，唯一经 `imports` 暴露依赖的变体 |
| G2P | `multig2p-onnx` | `bundle.json`、`vocabulary.json`、三个 ONNX | 贪心解码的 seq2seq 模型后端 |
| G2P | `algo-pinyin` | 引擎词典根 | cpp-pinyin 查表加规则转换 |
| S2P | `dict` | TSV | 整串查表 |
| S2P | `direct` | 无 | 按空格切分 |
| S2P | `mapping` | TSV | 逐音素替换 |
| S2P | `lua` | Lua 脚本 | 脚本转换 |
| Onset | `rule` | JSON 规则 | 模式匹配标记 |
| Onset | `lua` | Lua 脚本 | 脚本标记 |

三个契约的 `exports` 键集不同：G2P 是 `languages`、`symbols`、`openSet`，S2P 是 `languages`、`phonemes`、`openSet`，Onset 只有 `knownPhonemes`。同一 (`interface`, `level`) 下所有变体共享这套语法，内容由各变体自行声明（spec 2.4 的「三个语法块的归属」）。

### G2P（`org.openvpi.wolf.inference.G2P`）

三个变体都声明 G2P，因此都必须满足 G2P 的全部义务（`mode`、`copy`、`skip`、`error`）。两个后端变体（`multig2p-onnx`、`algo-pinyin`）必须声明 `exports.languages` 并与各自的 `languageMap` 逐项对账，二元组集合不一致即加载失败。编排类的 `pipe-chain` 不强制该键，由作者按导入方的需要声明。

### `pipe-chain`（编排类 G2P）

把词依次交给若干 step，最先产出发音的步胜出。`configuration` 是内联块，不引用外部 chain 文件，其中的路径基准只有声明目录一级。

| key | 类型 | 必选 | 说明 |
| :-- | :-- | :-: | :-- |
| `formatVersion` | int | 是 | 正整数，上限 1 |
| `steps` | array | 是 | 有序步骤表，非空，上限 50 步 |

每个步骤条目的键集是 `step`（必选，非空字符串）、`enabled`（缺省 `true`）、`params`（缺省空对象）。`enabled=false` 的步骤不进入管道，但步骤类型仍受校验，其中 `format`、`model`、`fallback` 的 `params` 照常校验，`dict` 与 `verify` 则不读资源。同一类型可重复出现。步序受两条约束，违反即加载失败：`verify` 必须位于所有产出步（`dict`、`model`、`fallback`）之前，两个 `model` 步不得点名同一 `role`。步骤条目与各步的 `params` 都拒绝未知键。

| step | `params` 键 | 作用 |
| :-- | :-- | :-- |
| `verify` | `entries`（必选） | 逐词打标，决定后续产出步处理哪些词 |
| `dict` | `file`（必选） | 词典查表 |
| `format` | `operations`、`stripTrailingSpace`、`addSpaceBetweenPhones` | 文本规整 |
| `model` | `role`（必选）、`batchSize` | 调用 `role` 点名的 G2P 导入 |
| `fallback` | `useOriginal`、`defaultPronunciation` | 兜底 |

**`verify`**：`entries` 是 `{type, value, mode}` 的数组，三键都必选，键必须存在，缺失时加载失败。空数组合法，表示所有词都按 `copy` 产出。`type` 取 `regex`、`array`、`dict`，三种都已实现，未知值加载失败。`regex` 是多条 RE2 正则，各自包入 `(?:…)` 后合并为择一，整串 full match，内联标志只作用于本条。`array` 是字面词表。`dict` 是 TSV 路径，取每行首列为词，可列多个路径。`mode` 取 `convert` 或 `copy`。未命中任何条目的词取 `copy`，多条命中同一词时取声明序中最后一条的 `mode`。

**`dict`**：`file` 指向严格两列的 TSV，重复词按文件序合并为候选组。命中时 `pronunciation` 取首个候选，`candidates` 取整个候选组，`hitSource` 为 `dict`。

**`format`**：`operations` 目前只有 `lowercase` 一个值，未知操作加载失败。`lowercase` 逐码点做小写映射，覆盖 ASCII、Latin-1 补充、拉丁文扩展 A 与基本西里尔字母，其余码点不变。它只作用于可产出的词。`stripTrailingSpace` 与 `addSpaceBetweenPhones` 作用于所有已有发音的词，改写 `pronunciation` 时同步改写 `candidates` 的每个元素，使发音始终是首个候选。

**`model`**：`role` 点名本模块 `imports` 中的一个条目，其目标契约必须是 G2P，未绑定或目标契约不符时本模块加载失败。`batchSize` 为正整数且能放进 int，超出 int 范围加载失败，缺省不切分。送入后端时按原词序中的极大连续段切分，不把过滤后的词拼成一张表，因为后端可以跨相邻词取上下文。分块在每块开始前检查停止请求，停止后不再启动后续块。步内不写引用串，也不写语言参数，二元组由本模块自身的绑定注入。

后端逐词返回的 `error` 按原名透传，本链不增加错误值域，缺驱动的后端报告的 `DriverUnavailable` 同样透传。执行体无法创建或后端 `start()` 返回整批错误时该批失败，除非期间收到停止请求，后续的 `fallback` 不执行。返回条目数与请求不符时按是否被停止区分：后端处于 `Canceled` 时保留已完成词，只把余下词标 `ModelInferenceFailed`，未停止的短答与超长答案才把该段全部词标 `ModelInferenceFailed`。

**`fallback`**：`useOriginal` 缺省 `true`，`defaultPronunciation` 缺省空串。它只处理未经输入判定、`mode=convert` 且发音仍为空的词，包括前面已被标记错误的词。兜底产出发音时 `error` 必须为空，`hitSource` 为 `fallback`，`candidates` 为该兜底值。只有兜底也产不出（`useOriginal=false` 且 `defaultPronunciation` 为空）时才以 `PhonemeGenerationFailed`、空发音与空候选产出，不回填原词。链里没有 `fallback` 步时，未产出发音又没带其他错误的词同样以 `PhonemeGenerationFailed` 产出。

三个产出步一律只处理可产出的词（未经输入判定、`mode=convert`、发音为空），因此每个词的候选只来自单一最终来源：词典候选组、后端候选序列或兜底单值。Level 1 不做跨源合并、不去重、不设数量上限，该性质与步序无关，所以同一条链可以有多个同类型的步。输入判定的次序见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「3.5 输入合法性判定次序」。

### `multig2p-onnx`（模型后端 G2P）

| key | 类型 | 必选 | 说明 |
| :-- | :-- | :-: | :-- |
| `languageMap` | array | 是 | 契约二元组到 bundle 内语言引用的映射，非空 |
| `maxLen` | int | 否 | 解码步数上限，正整数且能放进 int，缺省 48 |
| `beamSize` | int | 否 | 只接受 1 |
| `topK` | int | 否 | 只接受 1 |
| `lengthPenalty` | number | 否 | 只接受 0 |

`languageMap` 条目只允许 `language`、`scheme`、`ref` 三个键，值都是非空字符串，二元组不得重复。除这三键约束外还有文法校验：`language` 必须恰是三个小写 ASCII 字母，`scheme` 必须匹配 `[a-z0-9]+("-"[a-z0-9]+)*`，不合文法即加载失败。`ref` 必须命中 `bundle.json` 的 `languages` 中的一项，由 provider 在 Acquire 期解析成语言下标。`exports.languages` 必须与 `languageMap` 的二元组集合逐项一致，两者不能相互推导，因此必须各自声明并对账。

**没有缺省语言**：执行体创建时绑定单一二元组，绑定值不在 `languageMap` 中时以 `FeatureNotSupported` 失败。`beamSize`、`topK` 大于 1 或 `lengthPenalty` 非 0 时同样以 `FeatureNotSupported` 失败并指明不支持的键。本实现只做贪心解码，每个词只产出一个候选，即发音本身。

**驱动归宿主所有**：宿主创建 ONNX 驱动并以 Runtime Service 注册，模块按后端名 `onnx` 查询，不自行加载驱动。进程里没有驱动时包照常加载，只有本应解码的词带 `DriverUnavailable`，按输入判定 skip 或 copy 的位置不带任何错误（见 [LinguistRuntime.md](LinguistRuntime.md) 的「4.2 缺席与不可用」）。驱动存在但模型打不开属于包的问题，执行体创建失败。单次推理失败时该批全部可解码词标 `ModelInferenceFailed`。

**`maxLen` 是解码步数上限**，触顶时把已产出的符号串作为读音上报，词级 `error` 仍为空，因此触顶与正常结束在结果上不可区分，本变体也不写诊断。解码结果为空时该词以 `PhonemeGenerationFailed` 产出，`hitSource` 为 `Model`。

### `algo-pinyin`（规则算法后端 G2P）

| key | 类型 | 必选 | 说明 |
| :-- | :-- | :-: | :-- |
| `formatVersion` | int | 是 | 正整数，上限 1 |
| `dictRoot` | path | 是 | 引擎词典根，相对声明目录解析，必须是已存在的目录 |
| `languageMap` | array | 是 | 契约二元组到引擎的映射，非空 |

`ref` 的值域是编译期闭集 `mandarin` 与 `cantonese`，其余值以 `FeatureNotSupported` 失败。`dictRoot` 下按 `ref` 分目录，该目录必须存在且非空，否则以 `FileNotFound` 失败。`languageMap` 的条目文法与 `multig2p-onnx` 相同，`exports.languages` 必选并与它逐项对账。

本变体不设 `verify` 键，打标由 `pipe-chain` 的 `verify` 步承担，因此后端与语言无关。直接用作 `linguist/g2p` 时全部词按 convert 处理，混排输入由链上的 `fallback` 收敛。

行为约束：每个执行体各持一个引擎实例。词按输入判定后的连续段整段送入引擎，相邻关系是语义的一部分。按词整体判定成败，任一码点没有读音即整词 `PhonemeGenerationFailed`，不为失败码点编造读音。引擎无法回答整批（例如 NotReady）时以 `FeatureNotSupported` 失败，其余引擎错误与读音数不符以 `InvalidFormat` 失败，不再降级为逐字未转换。候选以发音为首项，单字词在其后附加引擎的其余候选，多字词只有发音本身，`hitSource` 为 `Rule`。

词典根不随二进制部署，安装位置由宿主决定（见 [LinguistDistribution.md](LinguistDistribution.md) 的「5.5 `cpp-pinyin2` 端口」）。

### S2P（`org.openvpi.wolf.inference.S2P`）

`configuration` 只有一个键 `file`（path，相对声明目录解析），除它以外的键都拒绝。

| 变体 | `file` | 作用 |
| :-- | :-- | :-- |
| `dict` | 必选 | 按整个发音查表，每行 `发音\t音素1 音素2 …` |
| `direct` | 可省略，出现也不读取 | 按 ASCII 空格把发音切成音素，空段丢弃，制表符不是分隔符 |
| `mapping` | 必选 | 逐音素替换，每行 `原音素\t目标音素` |
| `lua` | 必选 | 脚本转换，见下文 |

- `dict`：整串查表，未命中时产出空音素序列。重复的发音、音素列为空都是加载失败。
- `mapping`：目标列必须恰好一个音素，写成含空格的多个音素即加载失败，否则它会被当作单个元素原样带出。重复的原音素是加载失败，表里没有的音素原样透传。

两个表共用同一套行约束，见下文「表文件」。

**层形状由能力标志读出**：`direct` 的产出与输入同符号，解释器为它声明 `exports.preservesSymbols = true`，其余三个变体为 `false`。宿主经 `WolfPipelineExtension::hasSeparatePronunciationLayer` 读取这个标志（见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「3.6 层形状查询」）。表内容与层形状不符时 `scripts/check-declarations.py` 报 warning，例如 `dict` 的每一可用行都只做等同或切分，或 `mapping` 没有可用行，此时提示改用 `direct`，加载器不据此拒绝。

`exports.phonemes` 由作者声明：`dict` 可取音素列的并集，`mapping` 只能给出目标列与透传域的上界，`direct` 与 `lua` 无法静态推导。声明只是下界时用 `openSet` 标记（见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「3.2 `openSet`：非全集清单的声明」）。

### Onset（`org.openvpi.wolf.inference.Onset`）

`configuration` 只有一个键 `file`（必选，规则 JSON 路径，相对声明目录解析），其余键都拒绝。`exports` 只允许 `knownPhonemes`，不含 `languages` 与 `openSet`。

行为约束：每个词输出与输入音素表等长的布尔表。匹配自左向右，每个位置选出最长匹配的规则，长度相同时依次比较字面段数、类型段数、首个字面段的位置，命中后跳过该规则覆盖的区间。同一字符串既是字面音素又是登记的类型名时按字面处理，字面比类型特异。未被任何规则覆盖的位置输出 `false`，整条无匹配时输出全 `false`，这是目标语义而不是错误。

`exports.knownPhonemes` 是识别集的下界：通配段覆盖任意输入，派生集不必等于实际匹配集，识别集偏小不构成缺陷。规则文件的结构见下文「规则 JSON」。脚本类的 Onset 见下文。

### `lua`（脚本类 S2P / Onset）

S2P 与 Onset 各有一个 `lua` 变体，由同一个插件承载，共用同一套沙箱。

| 契约 | 入口全局函数 | 签名 |
| :-- | :-- | :-- |
| S2P | `s2p` | `(发音) -> list<string>` |
| Onset | `markonset` | `(音素表) -> list<boolean>`，与输入等长 |

`configuration` 只有 `file` 一个键（必选，相对声明目录解析），拒绝其他键。脚本在 Acquire 期读入、编译并运行一次，检查入口函数是否存在。脚本为空、编译失败、顶层执行失败或没有定义入口函数，都使包加载失败，不推迟到首次转换。Onset 的返回表长度与输入不符时报错，S2P 的返回表元素不是字符串时报错。

**沙箱**：打开标准库之后移除 `io`、`os`、`debug`、`package`、`require`、`module`、`dofile`、`loadfile`、`load`、`loadstring`、`collectgarbage`、`jit`。语言包是数据，数据不该具备打开文件或加载更多代码的能力，而 `jit.on()` 会重新开启编译器并让中断失效，因此该全局量也必须移除。

**`utf8` 库**：解释器是 LuaJIT，语言级别为 Lua 5.1，不带 `utf8`。沙箱补上标准接口 `char`、`codepoint`、`codes`、`len`、`offset`、`charpattern`，处理非 ASCII 记法的脚本因此可以遍历自己的输入。

**取消**：count hook 每 10000 条指令检查一次中断标志，被中断的调用报告为取消而不是失败，`state()` 取 `Canceled`，已完成的词照常返回，结算后中断标志复位。沙箱关闭 JIT 引擎，且在 `luaL_openlibs` 之后关闭，因为打开标准库会重新启用编译器，而编译器生成的 trace 内 count hook 不触发，运行时间足够长、值得编译的循环恰恰是最难停止的循环。代价可忽略，这些脚本每个词只做少量字符串操作。

**并发与缓存**：`lua_State` 不可共享，每个执行体各编译一份，源文本在 Acquire 期读入一次后共用。脚本不进 `ResourceCache`，被共享的将是执行上下文而不是只读解析产物。

## 资源格式

### `bundle.json`

| key | 说明 |
| :-- | :-- |
| `bundle_version` | 资源格式版本，正整数，上限 1 |
| `files` | 逻辑名到模型文件名的映射，必须有 `encoder`、`decoder_step_init`、`decoder_step` 三项 |
| `languages` | bundle 收录的内部语言引用清单，非空，`languageMap` 的 `ref` 必须命中其中一项 |

`files` 的值必须是相对文件名：绝对路径或含 `..` 段的路径以 `InvalidFormat` 拒绝，诊断指明该逻辑名对应的模型必须位于 bundle 目录内。模型文件的检查在 Acquire 期完成，文件缺失报 `FileNotFound`，路径存在但无法检查（权限、类型等宿主故障）报 `FileNotOpen`。这一约束比 spec 2.4 的「声明路径」更严，后者允许规范化后的路径落在 Package root 之外。

其余顶层键（`schema_version`、`model_version`、`vocab_hash`、`opset_version`、`export_flags`、`generated_at`）是发布侧元数据，本变体不解释。

`vocabulary.json` 的 `symbols` 是非空字符串数组，不得重复。保留符号 `<unk>`、`<pad>`、`<bos>`、`<eos>` 按名称在表中查找，缺少任一即加载失败，因此它们在表中的位置不影响读数。音素符号写成语言与变体前缀加符号的形式，输出时只取最后一段。

### 表文件

`pipe-chain` 的 `dict` 步、S2P 的 `dict` 与 `mapping` 都读严格两列的 TSV：每行恰好一个制表符，两列都不为空，空行忽略，首行的 UTF-8 BOM 与每行行尾的 CR 被剥离，不合规范的行报 `InvalidFormat` 并带文件名与行号。`pipe-chain` 的词典在 Acquire 期解析，不含任何条目的词典加载失败，词尾形如 `(2)` 的 CMU 式变体后缀被剥离后与基词并入同一候选组，否则这些键永远查不到。`verify` 的 `dict` 条目另成一路，只取每行首列，空列丢弃。

规范由作者负责，读入端不放宽。不合规范的存量词典由转换管线归一化，见 [LinguistDistribution.md](LinguistDistribution.md) 的「2.4 转换管线与产物去向」。

表与规则经共享资源缓存解析，语法变更时递增缓存代际常量（`g2p-dict-tsv@1`、`s2p-dict-tsv@1`、`s2p-mapping-tsv@1`、`onset-rule-json@1`、`multig2p-bundle-json@1`、`multig2p-vocabulary-json@1`），旧代际的条目因此不再命中。

### 脚本

Lua 脚本以 LuaJIT 解释，语言级别为 Lua 5.1。非 ASCII 记法的脚本依赖沙箱补的 `utf8` 库。脚本必须定义所属契约的入口全局函数，其余内容由作者决定。空脚本、语法错误与顶层运行错误都在 Acquire 期使包加载失败。

### 规则 JSON

顶层只允许 `formatVersion`、`phonemeTypes`、`rules` 三个键，每条规则只允许 `pattern` 与 `onsets` 两个键，未知键加载失败。

```json
{
    "formatVersion": 1,
    "phonemeTypes": { "b": "consonant", "a": "vowel" },
    "rules": [ { "pattern": ["vowel"], "onsets": [0] } ]
}
```

- `phonemeTypes`：非空 object，音素到自定义类型名，类型名为非空字符串且不得为保留词 `*`。
- `rules`：数组。`pattern` 是非空序列，每段可以是字面音素、已登记的类型名或通配 `*`，`onsets` 给出匹配区间中处于 onset 位置的下标，下标必须落在 `pattern` 范围内。
- 未登记于 `phonemeTypes` 的音素不匹配任何类型段，只能匹配字面音素段与通配 `*`。

## 指针

- 契约词汇、`exports` 与二元组匹配：[LinguistDomainContract.md](LinguistDomainContract.md) 的「3.1 `exports`」与「3.4 二元组命中」。
- 逐词语义、错误值域与输入判定：[LinguistInferenceContract.md](LinguistInferenceContract.md) 的「3.6 错误值域与输出共现」与「3.5 输入合法性判定次序」。
- S2P 与 Onset 的契约约束：[LinguistInferenceContract.md](LinguistInferenceContract.md) 的「4.5 约束」与「5.5 约束」。
- 停止语义与批级、词级失败的归属：[LinguistRuntime.md](LinguistRuntime.md) 的「3.3 停止语义」与「4.1 批级与词级」。
- 包切分、资源格式版本与 `compatVersion` 的联动：[LinguistDistribution.md](LinguistDistribution.md) 的「3.4 wolf 的发布规则」。
