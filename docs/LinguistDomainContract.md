# wolf 语言域契约（L1 + L2）

## 1. 目的与读者

本文规定**语言域身份层（L1）**与**语言组合契约层（L2）**：`linguist` 贡献类别、语言身份二元组 `(language, scheme)`、`defaultLyric`、歌手侧语言映射，以及 `org.openvpi.wolf.linguist.WolfLinguist` Level 1 的 `exports` / `imports` 契约与校验落点。

读者是语言包作者、声库作者、宿主与编辑器集成方。上位规范为 [spec 2.4](https://github.com/diffscope/synthrt/blob/main/docs/ds-spec-2.4.md)。分层与跨层不变量见 [LinguistArchitecture.md](LinguistArchitecture.md)，冲突时按该文所定的可信源顺序裁决。

本文只写能由代码或加载器证伪的规则。链推理契约（G2P / S2P / Onset）见 [LinguistInferenceContract.md](LinguistInferenceContract.md)，运行期与宿主接入见 [LinguistRuntime.md](LinguistRuntime.md)，会话与覆盖度裁决见 [LinguistSession.md](LinguistSession.md)。

## 2. 语言域身份

`linguist` 是 wolf 注册的模块贡献类别，类别名取裸名 `linguist`。

- wolf 是宿主直接链接的共享库。库加载时，库内的静态注册对象把该类别加入 synthrt 的类别注册表（`src/lib/Linguist/LinguistContrib.cpp` 末尾的静态注册对象），因此**链接即完成进程内注册**。宿主若不引用 wolf 的任何其他符号，丢弃未引用库的链接器（`--as-needed` 下的 ELF 链接器、处理导入库的 MSVC 链接器）会删去该依赖，此类宿主须在构造第一个 `SynthUnit` 之前调用一次 `wolf::linkLinguistCategory()`（`include/wolf/Linguist/LinguistContrib.h`）。
- 类别未注册时，含该类别贡献的 Package 在候选发现阶段被加载器整体拒绝。注册表在 `SynthUnit` 构造时收集，先于任何 Package 解析。
- 注册内容含类别名、声明模式（模块声明）与 provider 插件的 IID `org.openvpi.wolf.plugin.LinguistProvider`。有序插件搜索路径不随注册携带，由宿主按类别经 `SynthUnit::setPluginPaths` 配置。

### 2.1 身份二元组

身份由声明根的两个**类别追加字段**承载。匹配键恒为二元组，而不是单独的 `scheme`。

| 字段 | 类型 | 必选 | 文法 |
| :-- | :-- | :-- | :-- |
| `language` | string | 是 | ISO 639-3 代码，`[a-z]{3}`（含私用区 `qaa`–`qtz`） |
| `scheme` | string | 是 | `[a-z0-9]+(-[a-z0-9]+)*` |

`scheme` 由 `language` 定域：`(cmn, pinyin)` 与 `(deu, pinyin)` 是两个互不相干的二元组，同名不构成任何互换约定，同一个 `scheme` 名也可以在不同语言下各自表示。

> 在**同一 `language` 下**，两个模块声明同一 `scheme`，即表示其 `pronunciation` 串可互相消费。

`scheme` 的取值不由本文限定。官方体系名由 wolf 维护，第三方使用反向域名或厂商前缀以避免同名歧义。

### 2.2 贡献条目、引用与 ID

贡献条目由 `id` 与 `path` 两个键构成，`path` 约定为 `linguists/<id>/linguist.json`。模块引用语法由框架定义，形如 `<packageId>:<category>/<contributionId>`，`packageId` 留空表示当前包，例如 `wolf/lang-jpn:linguist/jpn-romaji` 与 `:linguist/cmn-pinyin`。引用其他 Package 时须在 `desc.json` 的 `dependencies` 中声明依赖。

ID 的书写惯例是 `id = <language> "-" <scheme> [ "-" <qualifier> ]`。`qualifier` 无语义，不参与任何匹配，其作用是让同一二元组的多个贡献在同一包内并存。

- **该惯例是书写约定，不是加载条件。** 加载器与本文的匹配都不读 ID，不符合惯例只在打包期 lint 告警。
- ID 的字符集由框架约束：贡献 ID 必须是合法 segment `[A-Za-z0-9_-]+`，区分大小写。
- 声明字段是真值，ID 是冗余副本。`scheme` 内部的连字符因此不产生歧义：`cmn-pinyin-lite` 在 (`scheme=pinyin`, `qualifier=lite`) 与 (`scheme=pinyin-lite`, 无 qualifier) 两种声明下都合法且各自自洽。

### 2.3 `defaultLyric`

声明根可带一个**可选**字符串字段 `defaultLyric`。它是本类别追加的第三个根字段，**不属于语言身份**，不参与任何匹配，也不影响 `level`。

- **作者是写出本模块的包**：语言包自带 linguist 时该值是该语言的引擎默认层，声库自建 linguist 时该值是声库的默认层。两层共用同一字段，消费方按自己读到的那个模块取值。
- **消费优先级由消费方规定**，推荐「用户显式设置 > 本字段 > 消费方内置值」。消费方须能区分「存储值恰好等于内置值」与「用户显式选择」，否则内置值会永久压制本字段。
- **容错**：非字符串报一条警告并忽略（`null` 视为未声明），值按空白裁剪，裁剪后为空视为未声明。以上情形都不使加载失败。
- **不为可发音性担保**：值是 `scheme` 下的歌词，能否合成取决于所用声库的模型音素表与该语言的路由是否齐备，wolf 只报告取值。

### 2.4 保留符号

`exports.phonemes` 不列保留音素（如 `SP`、`AP`、`EP`），该清单只描述内容音素。保留符号的集合由歌手在 `exports.reservedPhonemes` 声明，见下一小节。

### 2.5 歌手语言映射

DiffSinger 歌手在声明文件的 `exports` 中用三个键把语言句柄映射到本声明内的 import role。这三个键不在 `singer` 类别的根字段内，由 DiffSinger provider 解释成 typed exports，`SingerCategory` 不解析它们。

| 字段 | 类型 | 必选 | 说明 |
| :-- | :-- | :-- | :-- |
| `languages` | map&lt;string, string&gt; | 否 | **语言句柄 → 本声明内的 import role** |
| `defaultLanguage` | string | `languages` 非空时必选 | 缺省语言句柄，必须是 `languages` 的键 |
| `reservedPhonemes` | array&lt;string&gt; | 否 | 保留音素，元素为互不相同的非空字符串 |

- 映射值只能取 role：import binding 只由 `imports` 数组产生，数组之外的模块引用运行时取不到执行工厂。
- role 是纯粹的本地槽位名，语言身份由 `languages` 的键承载，不由 role 后缀编码。`linguist/` 前缀只是书写建议，无规范效力。
- **同一声库中每个语言同时只支持一种注音体系。** 该约束结构性成立：`languages` 是 JSON object，每个句柄至多一条映射，因而至多对应一个语言导入与一种 `scheme`。框架按 JSON profile 拒绝同一对象内的重复键，该不变量不依赖额外的校验代码。
- `defaultLanguage` 无加载期与运行时语义，只作为宿主策略的输入。它必须显式给出而不能取「第一个」键，因为 object 的成员按键排序，声明顺序不保留。
- 未被 `languages` 引用的 linguist import 合法但不参与语言域，只在打包期 lint 告警。

wolf 在 Ready-2 校验映射语义：每个值须命中本声明的某个 role，其绑定目标须为 `linguist` 类别、三元组为 (`WolfLinguist`, 1, `wolf`)、具备执行工厂，且目标声明的 `language` 等于映射键。键自身的 `[a-z]{3}` 形状不单独校验，末尾的相等判定已经蕴含它。对没有被 DiffSinger provider 解释的歌手声明（如测试桩），wolf 直接读展开后的 `exports` 并按同一组规则校验。

## 3. 组合契约

语言组合的三元组固定为 (`org.openvpi.wolf.linguist.WolfLinguist`, 1, `wolf`)。声明根使用框架公共字段（`interface` / `level` / `variant` / `name` / `exports` / `imports` / `configuration`）与本文〈语言域身份〉的三个类别追加字段，`name` 缺省取贡献 ID。

### 3.1 `exports`

`exports` 必填，只允许两个键。

| name | type | 必填 | 语义 |
| :-: | :-: | :-: | :-- |
| `phonemes` | path \| array&lt;string&gt; | 是 | 本语言默认封闭链（自带 G2P + S2P）末端可能产出的**内容音素清单**。`openSet` 为假时即全集 |
| `openSet` | boolean | 否 | 缺省 `false`。为真表示产出可能落在清单之外 |

- 写为路径时指向内容为 `array<string>` 的 JSON 文件，相对路径以**声明文件所在目录**为基准，反斜杠按分隔符归一。元素须为非空且互不重复的字符串。
- 保留音素不列入清单，见本文的〈保留符号〉。
- `phonemes` 是链末端与消费方的对齐基准：宿主据此核验实际组装链的 S2P 产物，模型侧据此对照各 stage 音素表。声库逐项覆写链路成员导致清单与实际产物不符的，属内容缺陷，**Level 1 不做加载期强制校验**。
- 未知键、缺少 `phonemes`、`phonemes` 既非数组也非路径、元素为空或重复，一律 `InvalidFormat`，整次加载失败。
- `openSet` 不是布尔值同样 `InvalidFormat`，**不按 `false` 处理**。

### 3.2 `openSet`：非全集清单的声明

本节是 `openSet` 的**唯一权威定义**。其他文档描述该字段时指向本节，不复述语义。

`phonemes` 是必填项，而链的末步可以是「查不到即输出原词」（`fallback` 步的 `useOriginal`），此时产出包含用户输入的任意文本，任何清单都不可能是全集。没有这个字段，此类语言只能留空清单（不提供任何信息）或声明一个与事实不符的集合。

| `openSet` | 清单的含义 | 消费方可据此执行的操作 |
| :-- | :-- | :-- |
| `false`（缺省） | **全集** | 静态比对具有权威性：清单外的音素即缺陷 |
| `true` | **已知部分** | 静态比对不完整：可提示「本语言可能产出声库无法识别的音素」 |

- **取值由链结构决定，不依赖作者判断**：G2P 链含 `fallback` 步且该步的 `useOriginal` 为真（缺省即为真）时应为真。
- `scripts/convert-g2p-packages.py` 生成声明时按此写值。`scripts/check-declarations.py` 在链可能输出原词而声明未置位时报一条警告。
- 该字段只描述清单是否完备，不声明音素表的覆盖度。覆盖度由消费方计算，会话侧的取值与判据见 [LinguistSession.md](LinguistSession.md)。

### 3.3 `imports`

Level 1 的 role 集合固定如下。

| role | 目标契约 | 基数 | 语义 |
| :-: | :-- | :-: | :-- |
| `linguist/g2p` | `org.openvpi.wolf.inference.G2P` | 恰好 1 | 歌词 → 发音 |
| `linguist/s2p` | `org.openvpi.wolf.inference.S2P` | 0..1 | 发音 → 音素，缺席时最深只到 `Depth::Pronunciation` |
| `linguist/onset` | `org.openvpi.wolf.inference.Onset` | 0..1 | 音素 → onset，缺席时逐位 `false` |
| 其他 | 不限 | 任意 | 本文未定义用途。加载器记一条警告后忽略，打包期 lint 判错 |

```json
"imports": [
    { "role": "linguist/g2p",   "ref": ":inference/cmn-pinyin-g2p" },
    { "role": "linguist/s2p",   "ref": ":inference/cmn-pinyin-s2p" },
    { "role": "linguist/onset", "ref": ":inference/cmn-onset" }
]
```

- **上界由框架保证**：role 在模块内唯一，重复 role 在 Probe 即被拒绝。三个固定 role 各至多出现一次，wolf 不重复校验。
- **下界由 wolf 校验**：缺少 `linguist/g2p` 即加载失败。缺少 `linguist/s2p` 或 `linguist/onset` 不导致失败，按上表降级。
- 被引用目标须能被某个 provider 插件解释，找不到解释器即整次加载失败。role 的目标 interface 与 level 由 wolf 在 Ready-2 核对，本表给三者定的都是 Level 1，变体不限。
- 语言不感知 G2P 的内部组合，因此 role 表固定不变。

### 3.4 二元组命中

> 语言自身的 `(language, scheme)` 必须命中其 `linguist/g2p` 与 `linguist/s2p` 目标声明的 `exports.languages`，未命中即加载失败。**只判定已声明的 role**，`linguist/s2p` 缺席时不存在第二侧。

- 判等是**二元组整体相等**，`language` 与 `scheme` 两个字段均相等。
- 目标省略 `exports.languages`（或给空数组）时跳过该侧判定，该组合可加载，宿主应告警。省略条款的语义见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「exports 的三种要素」。
- 由此 G2P / S2P 作者无需知道任何 linguist 的 ID，第三方语言贡献只要 `scheme` 相同即自动对接官方 G2P。错配（如拼音 G2P 接粤拼 S2P）在**加载期即失败**，不会在运行时表现为大面积未命中。

### 3.5 缺席时的规定产出

**`linguist/s2p` 缺席**：该语言的最深深度是 `Depth::Pronunciation`。宿主请求更深的 `depth` 时，转换在发音层结束，不报错。

该形态是合法的语言形态而非容错：语言包提供 G2P、声库提供 S2P 与 onset 的组合中，缺少声库那一半时正确行为就是停在发音层。深度上限在初始化期即可从 `imports` 集合读出（`WolfPipelineExtension::maxDepth`），**无需先执行一次转换**。

**`linguist/onset` 缺席**：`onsets` 与 `phonemes` 等长，逐位为 `false`。

该取值既非「未定义」也不交由宿主决定。`onsets` 与 `phonemes` 等长是既有约束，长度已经确定，剩余自由度只有取值。若交由宿主决定，两个宿主会对同一语言包给出不同切分。实现（`src/plugins/linguistproviders/wolflinguist/LinguistExecutiveImpl.cpp`）始终按此结论产出。

**发布口径**：随包发布的部署组合（语言包 + 声库）必须让每个声明语言达到 `Depth::Onsets`。双方都无法提供规则资源时，发布方必须把该语言显式登记为「无卡拍层（已知限制）」，不允许默默缺层。生效的是歌手实际绑定到的那个 linguist，因此「语言包或声库任一方提供即可」不成立。

该要求约束发布方而不是引擎，**不新增加载期校验**，更浅的组合仍是合法的语言形态。三档深度的行为由 `src/tests/auto/Session/test_LinguistSession.cpp` 的三个用例固定，其中 `test_LinguistSession_ReportsTheOnsetLayerAsTheDeepestLayer` 在声库夹具组合上对该歌手声明的每个语言断言 `maxDepth == Depth::Onsets`。逐语言的现状核对清单见 [LinguistDistribution.md](LinguistDistribution.md) 的「逐语言达标核对表（发布清单）」。

### 3.6 层形状查询

`WolfPipelineExtension::hasSeparatePronunciationLayer` 回答「发音层是不是独立于音素层的一层」。判据是被绑定 S2P 成员的 `exports.preservesSymbols` 能力，**不是变体名白名单**。

| 组合形态 | 发音层与音素层 | 取值 |
| :-- | :-- | :-- |
| 无 S2P 成员（见〈缺席时的规定产出〉） | 发音即最深可达层 | `false` |
| S2P 成员保持输入符号（内置 `direct` 变体） | 只按保留分隔符切分，符号相同 | `false` |
| S2P 成员改写符号（内置 `dict` / `mapping` / `lua` 变体） | 改写字素 | `true` |

- **音素层始终存在**：最深可达层的符号即音素层。该判定与 `maxDepth` 正交，可达 `Depth::Onsets` 的组合两种取值都有。
- 查询只读声明，不创建对象。表内容恒等这类内容级事实不由运行期判定，只由打包期 lint 告警。
- 粒度是整个组合，不到音节。混合表（多数行改写、少数行恒等）按 `true` 上报，消费方**不得**把 `true` 读成「每个音节的发音层都独立」。
- `preservesSymbols` 缺省 `false`，未知或条件性行为一律保持 `false`。宁可多呈现一层发音，不把发音误判成音素。

### 3.7 Import options、`configuration` 与变量

- **Import options**：无。Level 1 不定义 options 词汇。导入方省略该键时框架交付空 object，显式给出 `null` 或其他非 object、或给出含任何键的 object，一律 `InvalidFormat`。机器可读 schema 为 `docs/schemas/linguist-1-import-options.schema.json`。
- **`configuration`**：`wolf` 变体要求必须显式写为空对象 `{}`，出现任何键或值不是 object 即加载失败。省略该字段时框架交付缺省值 Null，provider 以非 object 拒绝。
- **变量**：无。语言不承载逐单元推理 IO，语言的运行时角色是装配：为每条导入提供执行工厂，产物是聚合了 G2P / S2P / Onset 子执行体的 `LinguistExecutive`。运行时的语言选定不经 import options，由组合 provider 经 `RuntimeOptions` 注入二元组，见 [LinguistRuntime.md](LinguistRuntime.md) 的「二元组注入」。

## 4. DataOnly 可读面与 Probe 文法

### 4.1 Probe 的两项文法

`LinguistCategory::createSpec` 在 Probe 期执行，任一项失败即整次加载失败。

1. 贡献条目引用的声明文件存在。
2. `language` 存在、为字符串、匹配 `[a-z]{3}`。
3. `scheme` 存在、为字符串、匹配 `[a-z0-9]+(-[a-z0-9]+)*`。

- 条目中的未知键、声明根上既不属于框架公共字段也不属于类别追加字段的键，各记一条警告并忽略，不判加载失败。理由是为后续版本新增的字段保留前向加载能力，spec 2.4 的 JSON profile 规定未知字段不得使文档无效。
- **ID 形态不在 Probe 校验**，属打包期 lint 项，见本文的〈贡献条目、引用与 ID〉。
- Probe **不**校验 `exports`、`imports`、`configuration` 的内容，这些由 provider 在后续阶段校验，见本文的〈校验分层与 lint 判据〉。

### 4.2 DataOnly 可读面

`LinguistSpec` 的 `language()`、`scheme()`、`defaultLyric()` 与 `locator().contributionId()` 都在 Probe 期解析，`DataOnly` 模式下同样可用。`DataOnly` 不发现也不加载 provider，因此 `exports()`、`configuration()`、`binding()`、`options()` 一律为 `nullptr`。

由此：

- 语言清单、缺依赖预检与安装引导可只用 Probe 结果实现。
- 歌手语言映射可经 `SingerLanguages::read()` 读取。Load 之后读 DiffSinger provider 解释出的 typed exports，`DataOnly` 下读展开后的 `exports` 清单。
- 「歌手把某语言映射到哪一个 linguist」需要 import binding，`DataOnly` 下没有 binding，因此该路径必须走 Load，本文不为它在 `DataOnly` 下担保。

## 5. 校验分层与 lint 判据

框架**没有「仅告警」通道**：凡进入加载事务的校验，失败即整次加载失败（spec 2.4 §加载事务）。wolf 在类别自己的日志里记警告，例如未知键与未知 role，这些记录不改变加载结果。更宽的提示级检查由打包期 lint 与宿主日志承担。

### 5.1 落点

| 阶段 | 执行者 | 校验内容 |
| :-- | :-- | :-- |
| Probe | `LinguistCategory::createSpec` | 声明存在。`language` 与 `scheme` 的形状。未知条目键与未知根键记为警告 |
| Probe | 框架 | `role` 在模块内唯一，`ref` 形式合法，跨包引用必须在 `dependencies` 中声明 |
| Acquire | 组合 provider `createExports` | `exports` 为 object 且只含 `phonemes` 与 `openSet`。`phonemes` 存在且元素非空不重复。`openSet` 为布尔 |
| Acquire | 组合 provider `createConfiguration` | `configuration` 为 object 且为空 |
| Ready-1 | 目标模块的 provider `createImportOptions` | 本契约的 import `options` 为空 object |
| Ready-2 | wolf import validator | 缺 `linguist/g2p` 即失败。各 role 的目标接口与 level 相符且有执行工厂。二元组命中 G2P / S2P 的 `exports.languages`。未知 role 记警告并忽略。歌手语言映射的 role 解析、目标类别与语种相等 |
| Ready-3 | 组合 provider `createExtensions` | 为声明了语言的歌手挂载 pipeline extension，方法面见 [LinguistRuntime.md](LinguistRuntime.md) 的「Pipeline extension」 |
| 运行期 | 编辑器 / 会话 | `phonemes` 对声库模型音素表的覆盖裁决、实际组装链的产物比对（不在加载事务内） |

### 5.2 Ready-2 的盲区

`ContribImportValidator` 只来自**已加载的解释器**，而解释器只在事务内有贡献选中其三元组时才加载。因此**依赖闭包内不含任何 linguist 贡献时，wolf 的歌手侧校验完全不执行**：映射的 role 解析、目标类别与语种相等都不判定，这样的歌手可以完成加载，其语言映射直到被消费者读取时才可能报错。

本文因此把只依赖单侧声明的判定（形状、文法、`openSet` 取值）放在声明被读取的一方，不让它们依赖 wolf 是否在场，Ready-2 只承载需要跨模块信息的判定。

### 5.3 打包期 lint 判据

`scripts/check-declarations.py` 由 `scripts/make-lang-release.py` 在打包前调用，非零退出码（即存在 error）时中止打包。与 L1 / L2 有关的判据如下。

| 判据 | 级别 |
| :-- | :-- |
| `exports` / import `options` 不符 `docs/schemas/` 中的 schema | error |
| `language`、`scheme` 不符文法 | error |
| 缺少 `linguist/g2p`，或出现本文未绑定的 role | error |
| role 的目标接口与该 role 对应的契约不符 | error |
| G2P / S2P 声明了 `exports.languages` 但不含本语言的二元组 | error |
| 歌手的语言路由到非 linguist 模块，或目标语言与映射键不符 | error |
| 贡献 ID 不符 `<language>-<scheme>[-<qualifier>]`（前缀比对，不解析） | 警告 |
| 链可能输出原词而 `openSet` 未置位 | 警告 |
| `dict` / `mapping` 表的可用行全部保持键的符号，或 `mapping` 表无可用行 | 警告 |
| 声明的 `phonemes` 未被本包模型音素表覆盖（声明了 `openSet` 时跳过） | 警告 |
| 未被 `languages` 引用的 linguist import | 警告 |
| 接口无法识别（lint 没有该接口的 schema） | 警告 |

需要读取 import 目标的检查只在目标包位于命令行给出的包集合内时执行，否则跳过而**不作推测**。

有两条规则 lint 比加载器严格，且都判 error：依赖版本须等于目标包的兼容下界，歌手语言路由到非 linguist 模块（加载器只在同一事务内加载到 linguist provider 时才拒绝）。

对照关系由测试固定：`src/tests/auto/loader-verdicts.json` 记录每个测试包在加载器下的结论，`scripts/test_check_declarations.py` 要求 lint 必须拒绝加载器拒绝的包，例外仅限记录中注明理由的条目。

## 6. 指针

- 上位规范：[spec 2.4](https://github.com/diffscope/synthrt/blob/main/docs/ds-spec-2.4.md)
- 分层、可信源顺序、跨层校验矩阵：[LinguistArchitecture.md](LinguistArchitecture.md) 的「校验矩阵」
- G2P / S2P / Onset 契约与 `exports` 省略条款：[LinguistInferenceContract.md](LinguistInferenceContract.md)
- 运行期装配、pipeline extension、深度查询、二元组注入、缺省语言：[LinguistRuntime.md](LinguistRuntime.md)
- 会话、覆盖度裁决、保留标记的缺省值：[LinguistSession.md](LinguistSession.md)
- 变体治理与 `configuration` 公约：[LinguistVariants.md](LinguistVariants.md)
- 发布物形态、逐语言达标核对：[LinguistDistribution.md](LinguistDistribution.md)
- 决策台账（A 编号与作废记录）：[LinguistDecisions.md](LinguistDecisions.md)
- 机器可读 schema：`docs/schemas/language-scheme.schema.json`、`docs/schemas/linguist-1-exports.schema.json`、`docs/schemas/linguist-1-import-options.schema.json`
