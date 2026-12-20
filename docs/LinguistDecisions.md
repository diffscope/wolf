# wolf 语言域决策台账

本文是语言域决策的**索引台账**，每条只给三样东西：永久编号、仍成立的结论、结论细节所在的文档。规范文本以分层文档为准，本文不复述其中的取值、清单与算法，也不重复论证过程。要改行为的人读分层文档，要追「当初为什么这样定」的人读[历史归档](archive/LinguistDecisions-history.md)。

规则三条：

- **编号永久不复用，也不因清理而重排。** 被取代的编号仍占位，其论证随处置移入历史归档，新决策取新号。
- **每条只写结论与仍成立的理由。** 备选方案、否决过程、对旧实现的清点与实测记录属于决策过程，不进本文。
- **可证伪细节以分层文档为准。** 指针指向的标题就是该文档的当前小节，本文不维护第二份取值。

已归档的内容：被取代的旧形态、端口与条件构建史、取消口径的中间形态、版本口径与分批发布史、进程级词典根仲裁、L6 自检过程、已关闭的未决项、D 系列历史台账与旧复核轮次记录。行号锚点一律不写，改用符号名或错误文本，因为仓库变动后行号必然漂移。

## 现行实现提示

旧记录里提到的以下形态已被取代，按这里的口径读：

1. **歌手语言映射的载体**：不在 singer 类别的声明根上，而在 DiffSinger singer 的 `exports` 里，即 `languages`、`defaultLanguage` 与 `reservedPhonemes`，wolf 读 provider 解释出的 typed exports。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「歌手语言映射」。
2. **保留音素的归属**：集合由歌手在 `exports.reservedPhonemes` 声明，扫描时由 `SingerLanguages` 读入目录条目。它不是会话选项，也没有 `{SP, AP}` 缺省值。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「歌手语言映射」与「保留符号」。
3. **变体能力标志**：发音层是否独立于音素层，由被绑定 S2P 成员的 `S2p::L1::Exports::preservesSymbols` 决定，不按变体名白名单推断。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「层形状查询」。
4. **进程级词典根**：`cpp-pinyin` 2.x 的引擎在 `Engine::open(root, ref)` 以参数取根，进程内不再有全局词典根，两个包可以各带一个根并存，异根仲裁与随配置对象存活的根保留均已退役。见 `src/plugins/inferenceinterpreters/pinyin/PinyinEngines.h` 的 `Engine` 类注释。

## A 系列：现行架构决策

本节即索引。编号之后是要点，段末给指针或仍成立的理由，不重复论证。

### 仍生效的独立决策

**A6 — 文档按层一份，台账外置。** 规范文本内不保留决策编号、攻防记录与轮次叙事，论证只在本文与归档。理由：旧草案的台账节占其近半篇幅，跨文档漂移多数出在台账区，同一结论两处书写必然漂移。文档清单的唯一权威见 [LinguistArchitecture.md](LinguistArchitecture.md) 的「文档地图」。

**A17 — 运行时载荷的精简判据。** 判据一，非法状态不可表示：锁定层用 optional 而非「布尔加值」的配对，请求深度用单值 `Depth` 而非若干开关的乘积。判据二，按变化频率分置：`binding` 与 `g2pContribution` 在执行体内恒定，留在执行体级，只有 `hitStage` 逐词携带。通用判据沿用至今，一个字段进入载荷须同时满足三条：取值不可由同载荷其他字段推导，变化频率与载荷粒度相符，每种取值组合都是合法状态。见 [LinguistRuntime.md](LinguistRuntime.md) 的「输入模型：逐词锁定与深度截断」「输出形状」「诊断通道」。

**A28 — 转换产物不进 git。** 转换的中间产物与成品一律不入 wolf 的 git 历史，分发由 release 资产与端口里的 `assets.cmake` 承担。溯源纪律是硬要求：转换脚本必须固定源提交，并在首次 release notes 记录该提交，否则源分支被回收后转换无法复现。见 [LinguistDistribution.md](LinguistDistribution.md) 的「转换管线与产物去向」。

**A36 — 驱动归属决定降级边界。** ONNX 驱动由宿主创建、初始化并注册为 Runtime Service，模块只按后端名查询，从不自行加载驱动。缺驱动是安装环境属性，包照常加载并逐词报告 `DriverUnavailable`，由链的兜底步收敛。模型打不开是包属性，表现为会话期执行体创建失败，包仍为已加载。理由：缺驱动若判加载失败，共用同一后端的九个语言包会同时失效。模型损坏在加载期无从发现，加载事务只校验声明。见 [LinguistVariants.md](LinguistVariants.md) 的「`multig2p-onnx`（模型后端 G2P）」与 [LinguistRuntime.md](LinguistRuntime.md) 的「批级与词级」「会话期失败」。

**A37 — 只做贪心解码。** `beamSize` 或 `topK` 大于 1、`lengthPenalty` 不为 0，一律加载失败并在诊断中指明不支持。理由两条：唯一现有资源不需要该功能，接受键却忽略其值会错误表述模块能力，旧栈那份无对照输出的 beam search 不可验证。将来补充属实现增强，键汇、`formatVersion` 与 `level` 都不变，放宽不是破坏性变更。见 [LinguistVariants.md](LinguistVariants.md) 的「`multig2p-onnx`（模型后端 G2P）」。

**A38 — 保留符号按名称查询。** bundle 词表的 `<unk>`、`<pad>`、`<bos>`、`<eos>` 按名称查找，缺少任一即加载失败，`lookup` 改用哈希表。理由：按下标硬编码是导出惯例而非格式约束，调整过位置的词表不会报错，而会以四个错误的 id 完成解码，产出看似合理的音素序列。见 [LinguistVariants.md](LinguistVariants.md) 的「`bundle.json`」。

**A42 — 脚本沙箱必须关闭 JIT 并移除 `jit` 全局。** 关闭动作放在 `luaL_openlibs` 之后，因为开库会重新打开编译器。这是实测结论：JIT 开启时裸死循环永久挂起，钩子在编译出的 trace 内不触发，因此运行时间足够长、值得被 JIT 编译的循环恰恰最需要能被中断。见 [LinguistVariants.md](LinguistVariants.md) 的「`lua`（脚本类 S2P / Onset）」。

**A61 — 空词与含空白词归模块。** 空串或仅含空白的词判 `mode=skip`，含空白的非空词原词透传并置 `error=InvalidInput`，两条都是 G2P 契约义务。判定抽为 `wolf::classifyLyric()` 只实现一次，三个 G2P 变体在任何步骤之前调用，理由是一条规则的两份副本终将产生分歧。见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「输入合法性判定次序」。保留记号词的归属见〈现行实现提示〉第 2 条。

**A74 — 导出的链接接口只允许出现 config 会引入的目标。** 私有依赖归 `LINKS_PRIVATE`，`src/lib/CMakeLists.txt` 在配置期断言公开链接接口里每个带 `::` 的目标都出现在 config 会引入的名单中，否则配置失败并给出修正方法。理由：这类漂移的修改在一处、失效在安装后的消费方，仓内测试从不经过安装后的 config，断言是唯一能让修改者立即发现问题的位置。链接方式见 [PluginInternals.md](PluginInternals.md) 的「骨架与构建」。

**A79 — 测试桩声明一个不与真实变体竞争的三元组。** 桩无条件声明 G2P 的 `stub-miscount` 变体，再按构建条件补充真实变体。三层短批次拒绝在生产资源里没有提供者，只有桩按声明刻意违约才能证明检查可以触发。用新变体名而不复用现有名，是为了让该用例在两种构建下都能运行，且永不与真实实现竞争同一个三元组。登记见 [Status.md](Status.md) 的「外部基线」。

**A83 — 产出变化也算一次打包修订。** 打包修订号的判据从「声明形状变化」扩展为「声明形状或产出变化」，同一输入产生不同读音时抬第四位，`compatVersion` 不动。理由：上位规范的兼容承诺只点名六项公开表面，产出不在其中，而消费方真正依赖的是「这段歌词唱出来还是那个音」，这件事坏了无法从版本号看出。见 [LinguistDistribution.md](LinguistDistribution.md) 的「第四位版本号：打包修订号」与「wolf 的发布规则」。

**A85 — 依赖目标可指向兼容区间内任意版本。** 用户决策 D1 把 wolf 的打包修订号定为第三方声库可依赖的最低版本。依赖方的 `dependencies[].version` 允许落在目标包某个候选的 `[compatVersion, version]` 闭区间内任意位置，不再要求等于兼容下沿。取区间下界是最宽松的写法，取更高修订让声库能要求 A83 定义的产出修复，提供方仍以抬升 `compatVersion` 淘汰破坏性旧目标。取舍在于放弃「依赖目标必须等于下沿」的单一规则，改由 lint 按同 id 的候选集合逐个区间核对并在失败时列出候选区间，跨包引用同时按声明的目标版本解析并在未声明依赖时报错。见 [LinguistDistribution.md](LinguistDistribution.md) 的「`compatVersion` 取值与强制」与「第四位版本号：打包修订号」。

### 已并入：语言域身份与组合

**A3 — 语言身份是声明的 `(language, scheme)` 二元组。** 匹配键恒为二元组，贡献 ID 从不被解析。由此 G2P 与 S2P 作者无须知道任何 linguist 的 ID，第三方语言只要 `scheme` 相同即自动对接官方模块，错配在加载期硬失败。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「身份二元组」。

**A4 — 贡献 ID 的 `<language>-<scheme>[-<qualifier>]` 是书写惯例。** 只做前缀比对，只在打包期 lint 告警，不作加载期校验。理由：ID 是不携带信息的冗余副本，真值在两个字段里，硬校验的收益只是「ID 可预测」，代价却是 Package 的命名自由。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「贡献条目、引用与 ID」。

**A5 — G2P 与 S2P 同形声明 `exports.languages`，且可省略。** 语义互为对偶，一侧能产出、一侧能消费，省略即放弃该侧的静态保障并应告警。理由：通用变体强制声明只会产生虚假声明。见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「exports 的三种要素」。

**A7 — 二元组作为类别追加字段写在声明根。** 由类别在 Probe 期解析，因此校验不依赖 provider 是否在场，代价只是声明白名单里的两个字符串。写进 `exports` 的备选被否决，因为它会把身份绑到单一 interface，并把校验时机推迟到 Acquire。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「身份二元组」。

**A9 — `configuration` 必须显式写为空对象。** 省略时框架交付 Null 并判格式非法。这是契约层对公共可选字段的加严，改文本的成本低于改已被测试固定的行为。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「Import options、`configuration` 与变量」。

**A12 — 「同一声库每个语言只支持一种注音体系」由映射键唯一性承载。** `languages` 是 JSON object，每个句柄至多一条映射，因而至多一个语言导入、至多一种 `scheme`，wolf 不另写该校验。框架按 JSON profile 拒绝同一对象内的重复键（`JsonProfileValidator(text).hasDuplicateObjectKey()`），整份声明因此无效，不存在「重复键被静默折叠」的缺口。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「歌手语言映射」。

**A13 — `defaultLanguage` 无加载期与运行时语义。** 除「必须是 `languages` 的键」外不参与任何裁决，语言域从不读取它，它只是作者向宿主表达的意图。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「歌手语言映射」。

**A60 — `exports` 增加开放位 `openSet`。** 缺省 `false` 即清单为全集，`true` 表示清单只是已知部分，取值由打包期 lint 从链的兜底步推导。理由：链末步是「查不到即输出原词」时产出无界，任何清单都不可能是全集，而必填字段只是建议值这一不一致必须消除。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「`openSet`：非全集清单的声明」。

**A64 — 开放位只加在声明为全集的三处。** 域契约的 `phonemes` 与两份推理契约的 `symbols`、`phonemes` 各加一个，Onset 的 `knownPhonemes` 不加，其清单从定义起就是覆盖面的下界。Onset 缺席时 `onsets` 逐位 `false` 也不能交给宿主决定，两个宿主会对同一个语言包给出不同切分。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「缺席时的规定产出」。

**A69 — 不做能力晚绑定。** 语言模块的绑定由声明中的 `imports[].ref` 在加载期完全确定，声库初始化完成时每个语言是否可用、可用到哪一层都必须已有结论。理由：依赖是强制的，把「目标不可用」推迟到预热会让声库装得上却用不了，而缺包本身已使声库无法安装。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「`imports`」与 [LinguistRuntime.md](LinguistRuntime.md) 的「缺依赖呈现」。

**A77 — 声明根的未知键改为警告。** 声明根是上位规范定义的对象，未知字段不得导致拒绝。类别在此处拒绝，会使框架日后新增的公共字段在较早的 wolf 构建上加载失败，这是 wolf 无权对上游施加的前向兼容破坏。`exports`、`configuration` 与 `imports[].options` 仍严格校验，因为这三处的 schema 归 wolf 规定。警告写入 wolf 日志类别。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「Probe 的两项文法」。

### 已并入：链推理契约

**A1 — 三份推理契约沿用 synthrt 内置 `inference` 类别。** 解释器派生 `srt::InferenceInterpreter`，插件嵌入框架既有的插件 IID，wolf 只发布契约头与解释器插件，不注册新类别。理由：自注册类别要求宿主多配一条插件路径，须自建执行体体系，并放弃现成的兼容性校验钩子。见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「目的与读者」。

**A2 — Level 1 只固定 G2P、S2P、Onset 三份契约。** 模型后端与词典查询不设契约，降为 `pipe-chain` 变体的内部事务，因为两者在两侧均为零实现、零消费方，把既无实现也无消费方的契约放进发布承诺面收益为零。重启判据是出现需要跨实现互操作的模型后端或词典服务。见 [LinguistVariants.md](LinguistVariants.md) 的「变体治理」。

**A43 — 转换词的 `pronunciation` 即 `candidates` 首项。** 链与后端都保证这条不变式，链在消费后端结果时也就地归一化，因为链把后端结果作为自身输出重新发出，不能依赖每个后端都正确实现。见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「错误值域与输出共现」。

**A50 — 保留「查不到即输出原词」，放弃加载期音素比对。** 十二个语言包的链保留 `useOriginal`，因而不声明 `symbols`，静态比对的不完整由 `openSet` 如实声明。理由：行为一致性优先，原词输出是旧栈一贯的行为，改变它会改变全部十二个包的可观察输出，收益只是把一类诊断从运行期提前到加载期。见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「`openSet`：非全集清单的声明」。

**A52 — 契约 Schema 是发布物，且必须与加载器一致。** 四份契约的 `exports` 与 `imports[].options` Schema 位于 `docs/schemas/`，由 `check-declarations.py` 对真实包执行。严格度按加载器对齐：schema 不符判错误，只依赖声明本身的 lint 项判警告，发布脚本在有错误时拒绝打包。见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「目的与读者」与 [LinguistArchitecture.md](LinguistArchitecture.md) 的「校验矩阵」。

### 已并入：运行时

**A14 — 并发由多个执行体承载，不由多个任务承载。** 一条链等于一棵执行体子树等于一个在飞任务，`LinguistExecutive` 与 `srt::InferenceExecutive` 保持同构的单任务面。连带结论：资源缓存从优化升为架构必需件。见 [LinguistRuntime.md](LinguistRuntime.md) 的「单任务模型：一条链对应一棵子树与一个在飞任务」。

**A16 — 运行时 IO 不携带语言参数。** 执行体创建时经 `RuntimeOptions` 的 `binding` 绑定单一二元组，生命周期内不变，多语言须为每个语言各创建一个执行体。见 [LinguistRuntime.md](LinguistRuntime.md) 的「二元组注入」。

**A51 — `stop()` 向下传递到子执行体。** 语言执行体把整批词一次交给某个阶段，只停本层不足以打断该次调用。三个子执行体指针同时改为原子类型，因为停止请求可能与创建子执行体并发到达。见 [LinguistRuntime.md](LinguistRuntime.md) 的「停止语义」。

**A73 — `stop()` 取消当前或下一次转换。** 取消位在批次入口以 `exchange` 消费，入口读到即以 `Canceled` 返回，运行中读到则返回已完成部分，会话的取消令牌已置位时该批不启动。子执行体同口径，陈旧停止由父级识别并重试该阶段。见 [LinguistRuntime.md](LinguistRuntime.md) 的「停止语义」。

**A75 — 执行体一律持有 `srt::ITask`。** 抽出 `wolf::ExecutiveTask` 使十一个执行体共用一份任务实现，并删除 `quit()` 与 `wait()` 的空覆盖，使基类的转发生效。理由：十一份手写副本已证明会以完全相同的方式同时出错，其中 `waitForFinished()` 直接返回会使卸载包时的等待立即被满足，而转换仍在运行。见 [LinguistRuntime.md](LinguistRuntime.md) 的「同步与异步入口」。

### 已并入：会话层

**A56 — 层栈增 L6 会话层。** `wolf::LinguistSession` 位于 L5 之上，承载歌手到语言快照、就绪状态与负缓存、执行体池、保留记号词与取消句柄。理由：失败缓存保留多久、并发创建几个执行体这类只有一个正确答案的问题，不应由每个宿主各自实现，而框架本身不提供这一层。见 [LinguistArchitecture.md](LinguistArchitecture.md) 的「层栈」与 [LinguistSession.md](LinguistSession.md) 的「会话职责」。

**A57 — 会话借用 `SynthUnit`，不另立数据模型。** 包的打开与关闭取决于宿主，歌手用 `SingerRef` 标识（框架 locator 加包版本），转换 IO 沿用运行时层的类型，不再另立一套。见 [LinguistSession.md](LinguistSession.md) 的「会话职责」。

**A58 — 就绪三态与双向缓存。** `Ready`、`Cold`、`Unavailable` 三态，`probe()` 无副作用，成功与失败同样缓存，失败缓存的唯一失效点是 `refresh()`，`release()` 保留已缓存的失败。理由：一次语言级失败会变成每个音符一次重试，而界面每帧查询不应触发模型加载。见 [LinguistSession.md](LinguistSession.md) 的「状态机与缓存」。

**A59 — 执行体池不设默认上限。** 池按歌手键与语言句柄分键，无空闲时新建，随 `refresh()` 换代。理由：并发度是宿主线程池的属性，写死的上限在宿主并发更高时成为隐性的串行点，而开销最大的模型会话已由驱动层按文件去重。pinyin 引擎词典与 Lua `lua_State` 仍是执行体私有状态，不由驱动共享；不设上限的前提是宿主按并发需求控制池规模并及时 `release()` 或 `refresh()`。见 [LinguistSession.md](LinguistSession.md) 的「执行体池与租约」。

**A63 — L6 落地时对设计的三处修正。** 歌手键必须含版本，因为 locator 不含包版本而同一歌库的两个版本可以并存。绑定须经扩展的查询取得，不能解析 `locate()` 的结果，后者返回的是目标贡献自身的 locator。执行体创建必须在会话锁外进行，否则每帧的 `probe()` 会被模型加载阻塞。三处都是设计判断错误而非实现简化。见 [LinguistSession.md](LinguistSession.md) 的「会话职责」「执行体池与租约」「并发与线程约束」。

**A70 — 降级只保留链级与音素级。** `linguist/s2p` 由恰好 1 放宽为 0..1，缺席时最深到发音层。音素级给出覆盖度与缺失清单而不设阈值，唯一例外是清单声明为全集而覆盖度为零，那是错误路由而非降级。两者都在初始化期确定。见 [LinguistSession.md](LinguistSession.md) 的「状态机与缓存」。

**A71 — 「初始化即确定」指绑定与形状，不包括预热。** `Cold` 收紧为「绑定已确定、深度与覆盖度已算出，仅未预热」。理由：预热的开销是每执行体一份、无法共享的引擎、模型会话与脚本状态，一个声明十二种语言的声库不应在初始化期一次性承担这十二份开销。见 [LinguistSession.md](LinguistSession.md) 的「状态机与缓存」。

### 已并入：变体面与资源缓存

**A22 — 变体键汇的三处合并。** 打标条目统一为 `{type, value, mode}` 并改用同一组件，`enabled` 只保留步项级，`cleaner` 扁平化为 `operations` 并删除从未使用的 `normalizeTones`。合并的顺带效果是两类原被静默丢弃的打标类型开始生效。见 [LinguistVariants.md](LinguistVariants.md) 的「`pipe-chain`（编排类 G2P）」与「`format`」。

**A23 — `algo-pinyin` 的引擎由绑定推导。** 引擎由本模块绑定的二元组经必选的 `languageMap` 选定，`configuration` 不设选择键，因为显式选择只会产生可表示的非法状态。见 [LinguistVariants.md](LinguistVariants.md) 的「`algo-pinyin`（规则算法后端 G2P）」。

**A24 — `multig2p-onnx` 的三处收敛。** 不设 `bundle` 路径键，`languageMap` 必选并与 `exports.languages` 逐项对账，不设缺省语言。理由：一份声明对应一个 bundle，路径可由声明位置确定，而契约面与实现面的信息无法互相推导，必须各自声明。见 [LinguistVariants.md](LinguistVariants.md) 的「`multig2p-onnx`（模型后端 G2P）」。

**A30 — `algo-pinyin` 改为共享后端包。** 引擎与词典树发布为独立包 `wolf/g2p-pinyin`，`lang-cmn` 与 `lang-yue` 改为 `pipe-chain` 经私有 role 消费它，`dictPath` 更名 `dictRoot` 并新增 `languageMap`。理由：词典是引擎载荷而非语言内容，出现在语言包中本身就是分层错误。当时的结构理由「一个进程一个词典根」已随引擎改为以参数取根而消失，见〈现行实现提示〉第 4 条，拆包结论不变。见 [LinguistVariants.md](LinguistVariants.md) 的「`algo-pinyin`（规则算法后端 G2P）」。

**A32 — 引擎实例每执行体一份，且不进资源缓存。** 上游引擎的转换方法虽是 `const` 却改写实例内暂存区，单实例不能承接并发转换。缓存的契约是只读解析产物，与其让缓存隐式破例，不如把该变体排除在外并写明理由。见 [LinguistRuntime.md](LinguistRuntime.md) 的「任务与并发模型」与 [LinguistResourceCache.md](LinguistResourceCache.md) 的「缓存对象」。

**A33 — `model` 步按极大连续段分批。** 只对可产出的词分批，但按原词序中的极大连续段切分，不把过滤后的词压平成一张表，`batchSize` 缺省时不切分。理由：后端可以跨相邻词取上下文，相邻性是语义的一部分。见 [LinguistVariants.md](LinguistVariants.md) 的「`pipe-chain`（编排类 G2P）」。

**A34 — 不合式词典由转换管线归一化，读入端保持严格。** 分隔符只接受制表符，行内缺列即加载失败，存量不合式的词典在转换期改写。理由：转换管线的职责正是把旧资源迁入新格式，静默跳过改为加载失败后，同类问题今后首次出现即被发现。见 [LinguistVariants.md](LinguistVariants.md) 的「表文件」。

**A39 — 脚本沙箱的边界与 `utf8`。** 移除全部对外通道，含旧栈遗漏的 `load` 与 `loadstring`，补齐 Lua 5.3 的完整 `utf8` 接口，脚本在 Acquire 期编译并校验入口，`lua_State` 每执行体一份且不进缓存。见 [LinguistVariants.md](LinguistVariants.md) 的「`lua`（脚本类 S2P / Onset）」与「`utf8` 库」。

**A44 — 无 `fallback` 步时仍须上报未产出。** 链在结果装配处增加一道判定：`mode=convert`、发音为空、`error` 为空的词一律置为 `PhonemeGenerationFailed`。理由：否则未查到的词以「发音为空且无错误」产出，调用方无法区分「未查到」与「读音为空」，同时违反转换词发音即候选首项这条约束。见 [LinguistVariants.md](LinguistVariants.md) 的「`pipe-chain`（编排类 G2P）」。

**A46 — bundle 的全部语言引用都进 `languageMap`。** 契约只要求映射的 `ref` 存在于 bundle，但无映射的音素集无法被任何声库选用，隐藏它们不节省字节，只会使其不可用。见 [LinguistDistribution.md](LinguistDistribution.md) 的「三类资产」。

**A47 — `verify` 步不得出现在产出步之后。** 分类决定产出步可作用于哪些词，后置的 `verify` 会把已获得发音的词改判为 `copy` 并静默丢弃词典命中。选择拒绝而非定义语义，因为两种可能语义各有依据，且没有任何现有链需要它。`format` 不是产出步，排在它之后合法。见 [LinguistVariants.md](LinguistVariants.md) 的「`pipe-chain`（编排类 G2P）」。

### 已并入：发布面

**A18 — 发布物是解包即得的目录。** release 资产为每个包一个 zip，解包后即 Package root 目录，包搜索路径下每个子目录是一个 Package。理由：加载器只受理目录，main 线不依赖解压库，`.dspk` 单文件目前无法被加载。见 [LinguistDistribution.md](LinguistDistribution.md) 的「发布物形态：解包即目录」。

**A19 — 发布宿主为 wolf 仓 Release。** 资源 tag 用 `lang-v<bundleVersion>`，与代码 tag 分属两个命名空间，一次 release 即一次全量快照，各包版本独立演进。理由：tag 命名空间隔离已实现资源节奏与代码发布解耦，`manifest.json` 的可机检边界已实现许可证隔离，无须增加第二个仓库。见 [LinguistDistribution.md](LinguistDistribution.md) 的「发布渠道与发布表」。

**A20 — 共享模型后端声明 G2P 契约。** 共享大模型必须成为独立包中的模块，模块必须有契约，既然该模块须有契约，声明 G2P 即可，不另立后端专用契约。因此「纯模型、无编排」的语言链是合法配置。见 [LinguistVariants.md](LinguistVariants.md) 的「`multig2p-onnx`（模型后端 G2P）」。

**A21 — 三端口拓扑，synthrt 端口需分线。** synthrt 的 main 线与 wolf 走源码构建，`wolf-lang-packages` 是纯数据端口。wolf 需要 main 线，lite 消费的是 refactor 线，两条线产出的包集不同，不能共用端口名。见 [LinguistDistribution.md](LinguistDistribution.md) 的「vcpkg 端口拓扑」。

**A25 — Num、Punc、Unknown 合并为直通包。** 三者都是纯直通、零资源，合并为一个贡献 `zxx-passthrough` 不丢信息，`zxx` 是「无语言内容」的正式 ISO 代码，无须为它们破坏 `language` 的三字母规则。该包内容是零资源，却覆盖整条链路，因此是发布链的引导包。见 [LinguistDistribution.md](LinguistDistribution.md) 的「三类资产」。

**A27 — `scheme` 由 `language` 定域，取值逐语言定案。** 互换承诺只在同一语言内成立，同一个 `scheme` 名在不同语言下互不相干。`eng` 取记法名 `arpabet` 而非词典来源名 `cmu`，因为字段语义是记法，两者正交。见 [LinguistDistribution.md](LinguistDistribution.md) 的「命名与版本」。

**A29 — wolf 自带仓内 overlay，只承载自己消费的端口。** 本仓 overlay 排在共享 overlay 之前，端口名显式取 `synthrt-main`，以免同名端口被静默遮蔽且遮蔽在 manifest 上不可见。作用域原则：其他仓所需的端口由该仓在自己的 vcpkg 中提供。见 [LinguistDistribution.md](LinguistDistribution.md) 的「vcpkg 端口拓扑」。

**A45 — `scheme` 命名规则。** `<base>` 必须描述音素集本身，禁止来源、生态、版本与「默认」类词，`<qualifier>` 只表示同族派生，并列的两套音素集各取自己的 `<base>`。理由：可表示的虚假从属关系比缺少名称危害更大。见 [LinguistDistribution.md](LinguistDistribution.md) 的「命名与版本」。

**A49 — 只落地有确凿证据的定名。** `por`、`kor`、`ita` 三种按规则定名，其余五种保留 `ds` 占位，并在发布文档附逐套音素清点。理由：空缺明确表示待办，错误的名称会被当作事实引用，因此只落地证据确凿的三条。见 [LinguistDistribution.md](LinguistDistribution.md) 的「命名与版本」。

**A53 — 第四位版本号是打包修订号。** 包版本形如源版本三位加打包修订号，管线对同一输入产出不同结果时递增第四位。否则内容不同的两个包共用版本号，按目标版本求解的消费方拿到哪一个取决于下载到的是哪一个，这类问题最难复现。见 [LinguistDistribution.md](LinguistDistribution.md) 的「第四位版本号：打包修订号」。

**A66 — 音节到音素的词典属于歌手包。** 该词典写在歌手配置侧并按歌手目录解析，语言包只提供 G2P 是最终形态而非缺口。教训：阻塞项记录的是当时的理解，须定期复核。见 [LinguistDistribution.md](LinguistDistribution.md) 的「三类资产」。

**A68 — 语言包的 `compatVersion` 同取修订号下沿。** 与后端包口径一致，取兼容区间下沿，实践中即修订号 0。打包修订不破坏上位规范列出的六项公开表面，写「等于自身版本」等于声明与此前任何版本都不兼容，属于承诺不实。见 [LinguistDistribution.md](LinguistDistribution.md) 的「第四位版本号：打包修订号」。

**A80 — ONNX Runtime 由端口供给，synthrt 不再部署运行库。** synthrt 只消费头文件，运行库与驱动插件由宿主按部署面就位，部署归拥有应用的一方。效果是两个仓库中不再出现 ORT 版本号，唯一来源是端口的 `versions.cmake`。见 [LinguistDistribution.md](LinguistDistribution.md) 的「`synthrt-main` 端口」。

### 契约 API 迁移

**A84 — 契约 payload 与实现身份分离。** 契约头文件以 Contract 统一 interface 与 level，exports、import options 与 runtime options 不再接收 variant，`configuration` 保存完整三元组并由具体实现解释。契约类型去掉命名空间中已表达的前缀，既有公开配置移入平铺头。S2P 的符号保持能力改由解释器的 `exports.preservesSymbols` 声明，`wolflinguist` 读能力而不按变体名推断层关系。此条取代按变体白名单判定层形状的旧口径，不改变包清单或语言数据。见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「C++ 面」、[LinguistDomainContract.md](LinguistDomainContract.md) 的「层形状查询」与 [ContractApiMigration.md](codex/ContractApiMigration.md)。

## 未决项

只保留仍开放的条目，已关闭项的来龙去脉在[历史归档](archive/LinguistDecisions-history.md)。

| # | 项 | 状态 |
| :-- | :-- | :-- |
| Q1 | 未被 `languages` 引用的 linguist import | 已定为打包期 lint 警告，不判加载失败，可复议 |
| Q5 | DiffSinger 歌手的 `configuration` 仍强制要求 `dict` 路径 | 属旧 G2P 栈遗留，语言域迁移完成后退役，不在本轮范围 |
| Q6 | 歌手语言映射字段的上游合并时点 | 已并入 synthrt 主线，`synthrt-main` 端口固定主线提交，不再分线 |
| Q8 | S2P 层形状的内容级例外 | 已定，可复议。`dict` 与 `mapping` 表逐行恒等由打包期 lint 告警，`lua` 一律按独立层。新增读表变体时，变体清单仍散在解释器实现、lint 脚本与变体文档三处且无交叉校验。若将来出现需要显式声明的用例，再评估新增声明字段 |
