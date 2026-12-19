# wolf 语言域运行时与宿主接入（L4 + L5）

## 1. 目的与读者

本文规定**运行时装配层（L4）**与**宿主接入层（L5）**：pipeline extension 的挂载与取用、执行体监督树、任务与并发模型、失败与降级语义、诊断通道，以及宿主的解析次序与呈现策略。读者是维护语言域、编写语言包与接入宿主的开发者。

L4 是规范内容，宿主依赖其调用面与可观察语义。L5 是建议级内容，宿主可以自定策略，本文只给推荐做法及其依据。

分层与跨层不变量见 [LinguistArchitecture.md](LinguistArchitecture.md) 的「层栈」，声明形态与加载期裁决见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「校验分层与 lint 判据」，逐调用 IO 词汇见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「共同模型」，目录、就绪态、执行体池与保留词见 [LinguistSession.md](LinguistSession.md) 的「会话职责」。上位规范为 [spec 2.4](https://github.com/diffscope/synthrt/blob/main/docs/ds-spec-2.4.md)。

# L4 —— 运行时装配层

## 2. 运行时装配

宿主按下述次序装配，之后才谈得上转换：

1. **链接 wolf**。wolf 是共享库，CMake 包 `synthrt-wolf` 导出目标 `synthrt::wolf`。库加载时的静态初始化把 `linguist` 类别连同 provider 工厂加入 synthrt 的类别注册表，链接即完成注册。只引用该类别、不引用 wolf 其他符号的宿主须在构造第一个 `SynthUnit` 之前调用一次 `wolf::linkLinguistCategory()`，否则丢弃未引用库的链接器会删掉这条依赖（`include/wolf/Linguist/LinguistContrib.h`）。该类别未注册时，含语言贡献的包整体被拒（[LinguistDomainContract.md](LinguistDomainContract.md) 的「语言域身份」）。
2. **构造 `SynthUnit`**。注册表在构造时收集，先于任何包解析。
3. **配置路径**。`SynthUnit::setPackagePaths` 给出包搜索路径，公共语言包路径须排在声库内置包路径之前（依据见 [LinguistDistribution.md](LinguistDistribution.md) 的「包搜索路径顺序」）。`SynthUnit::setPluginPaths` 按类别给出插件路径：语言域需要 `linguist`（wolf 的组合 provider）与 `inference`（G2P / S2P / Onset 解释器）两个类别。`inference` 与 dsinfer 的推理插件共用同一类别与同一插件 IID，两个库的插件目录列在同一个序列里。
4. **加载包**。以 `Load` 模式打开包得到 `PackageHandle`，句柄生命周期即运行时资源的归属期。`DataOnly` 只读清单、不涉及运行时，缺依赖预检与语言清单呈现用它完成（[LinguistDomainContract.md](LinguistDomainContract.md) 的「DataOnly 可读面」）。

### 2.1 Pipeline extension

wolf 为满足下列条件的 Singer spec 挂载 pipeline extension：

> `languages` 映射中至少有一项所指的 import 目标为 linguist 贡献，且目标三元组为 (`org.openvpi.wolf.linguist.WolfLinguist`, 1, `wolf`)。

挂载发生在加载事务的 Ready-3，此时全部 import binding 与执行工厂均已就绪（阶段划分见 [LinguistArchitecture.md](LinguistArchitecture.md) 的「校验矩阵」）。trait ID 为 `org.openvpi.wolf.extension.LinguistPipeline`，经 `ContribSpecExtensionTraits<SingerSpec, WolfPipelineExecutive>` 特化注册。

extension 只挂载满足该条件的映射项。Ready-2 的 validator 已经拒绝指向其他目标的映射项，因此到达挂载的映射整张通过，这层过滤仍然保留，因为框架不保证 validator 先于 extension 创建执行（[LinguistArchitecture.md](LinguistArchitecture.md) 的「跨层硬约束」）。**挂载判定不依据 role 名**，语言身份由 `languages` 映射的键承载，role 是自由命名的本地槽位（[LinguistDomainContract.md](LinguistDomainContract.md) 的「歌手语言映射」）。

取用方式是公共头中的内联静态函数：

```cpp
auto *ext = wolf::Api::Linguist::L1::WolfPipelineExtension::from(singerSpec);
```

它等价于 `findFromSpec<WolfPipelineExecutive>(singer)` 后下转为 `WolfPipelineExtension`。返回 `nullptr` 表示该歌手未声明任何指向 linguist 贡献的语言，语言功能整体不可用。这是正常状态，不是错误。extension 的语言集合在 Commit 后不再变化，可全程缓存，仅在包加载或卸载时失效。

### 2.2 方法面

extension 上的查询都在构造时读出，调用时不创建执行体：

- `languages()` 与 `defaultLanguage()` 给出语言句柄列表与缺省句柄。
- `locate()`、`binding()`、`exports()` 给出贡献定位符、绑定的二元组、声明的音素清单与 `openSet`，未声明的句柄返回 `nullptr`。
- `maxDepth()` 给出组合可达的最深层，由 imports 集合读出，未声明的句柄返回 `Pronunciation`。
- `hasSeparatePronunciationLayer()` 给出发音层是否独立于音素层，由 S2P 成员的 `exports.preservesSymbols` 读出（[LinguistDomainContract.md](LinguistDomainContract.md) 的「层形状查询」）。

`exports()` 返回的指针指向 linguist spec 的 `exports`，可能属于另一个包。它在宿主持有歌手包的 `PackageHandle` 期间有效，需要跨越该期间保留时，调用方应复制其中的值。

创建路径：

```cpp
namespace LinguistApi = wolf::Api::Linguist::L1;
auto pipeline = ext->createPipeline(LinguistApi::WolfPipelineRuntimeOptions{});
auto *wolfPipeline = (*pipeline)->as<LinguistApi::WolfPipelineExecutive>();
auto linguist = wolfPipeline->createOwnedLinguist("cmn", LinguistApi::RuntimeOptions{});
```

`createPipeline` 对契约标识不符的 runtime options 返回 `InvalidArgument`。`createLinguist` 返回 pipeline 名下的裸指针，调用方须自行 `delete`，否则执行体连同其字典与模型在 pipeline 存续期内累积，`createOwnedLinguist` 是同一创建路径的所有权封装，其指针须在 pipeline 销毁之前释放。两者对不在 `languages` 里的句柄返回 `InvalidArgument`。

### 2.3 插件安装布局

插件按 `lib/synthrt-wolf/plugins/<category>/<name>/` 安装，构建树同形，`linguistproviders` 与 `inferenceinterpreters` 两个类别目录分别交给 `setPluginPaths` 的 `linguist` 与 `inference`。安装树里装了哪些插件、各自缺什么依赖的后果见 [LinguistDistribution.md](LinguistDistribution.md) 的「wolf 的安装内容」。

### 2.4 执行体监督树

```
SingerSpec ──extension──▶ WolfPipelineExecutive
                              └─ createChild(languages[handle]) ─▶ LinguistExecutive
                                     ├─ createChild("linguist/g2p")   ─▶ G2pExecutive    ┐
                                     ├─ createChild("linguist/s2p")   ─▶ S2pExecutive    ├ srt::InferenceExecutive
                                     └─ createChild("linguist/onset") ─▶ OnsetExecutive  ┘
```

整棵树经 `ContribExecutive::createChild(role, runtimeOptions)` 构建，不需要改动框架。每一层的机制相同：按 role 在本执行体自身 spec 的 imports 中取执行工厂，创建子执行体后纳入监督树（[LinguistArchitecture.md](LinguistArchitecture.md) 的「跨层硬约束」）。

- 第一层的 role 来自歌手 `languages` 映射的值，工厂由 `linguist` 类别提供。
- 第二层的 role 是 `linguist/g2p` 等固定名，工厂由 `inference` 类别提供。子执行体在首次需要时创建，`linguist/s2p` 与 `linguist/onset` 在对应 role 缺席时不创建。

执行体之间必须共享解析产物：k 路并发对应 k 棵子树，缓存的对象、键与归属见 [LinguistResourceCache.md](LinguistResourceCache.md) 的「缓存对象」。

### 2.5 二元组注入

`LinguistExecutive` 创建 G2P 与 S2P 子执行体时，把自身 spec 的 `(language, scheme)` 写入各自 `RuntimeOptions` 的 `binding`。Onset 的 runtime options 不携带二元组，因为 Onset 不参与注音体系匹配（[LinguistInferenceContract.md](LinguistInferenceContract.md) 的「共享语言键」）。RuntimeOptions 只携带契约身份，构造时不需要 variant。

### 2.6 生命周期

- **所有权**：子执行体归父执行体所有。宿主可以提前 `delete`，子执行体在析构时先从父执行体的子表中移除。
- **停止与等待**：框架的 `stop()` 与 `waitForFinished()` 沿监督树递归到子执行体。各层实现不得依赖自身递归完成传播，但可在 `onStop()` 中直接停止已发布的子执行体，以覆盖子执行体创建与停止并发的窗口；同一执行体被重复 `stop()` 必须幂等。执行体在析构时先调 `quit()` 再调 `wait()`，早于其成员销毁，否则批次体可能读到已销毁的成员。
- 同一 role 允许创建多个子执行体，去重由使用方负责。
- 调用方必须在释放包前停止并等待该包的全部执行体；当前 synthrt 发现残留执行体时只报告 fatal，不代为停止。

## 3. 任务与并发模型

### 3.1 单任务模型：一条链对应一棵子树与一个在飞任务

`srt::InferenceExecutive` 是单任务面，G2P / S2P / Onset 执行体各自只承载一个在飞任务。`LinguistExecutive` 与之同构：同一时刻只允许一次转换在飞，理由是其三个子执行体本身无法并发受理任务，多任务接口无法兑现其语义。

> **并发靠创建多个执行体实现，而非启动多个任务。** 需要 k 路并发时调用 k 次 `createOwnedLinguist`，得到 k 棵相互独立的子树（[LinguistArchitecture.md](LinguistArchitecture.md) 的「跨层硬约束」）。

方法面：

```cpp
using AsyncCallback = std::function<void(srt::Expected<std::unique_ptr<ConvertResult>>)>;
srt::Expected<std::unique_ptr<ConvertResult>> start(const ConvertInput &input);
srt::Expected<void> startAsync(std::shared_ptr<const ConvertInput>, AsyncCallback);
srt::ITask::State state() const noexcept;
const Api::Common::L1::LanguageScheme &binding() const noexcept;   // 执行体级诊断
const srt::ContribLocator &g2pContribution() const noexcept;       // 执行体级诊断
```

停止与等待沿用基类的 `stop()` 与 `waitForFinished()`，`quit()` 与 `wait()` 是实现覆盖的钩子。本执行体**没有** `initialize`：创建时已由 `RuntimeOptions` 完成全部绑定，Level 1 没有第二组初始化参数，子执行体各自的 `initialize` 由 wolf provider 内部调用。

### 3.2 同步与异步入口

两个入口共用 synthrt 的 `srt::ITask` 内核，wolf 侧由 `wolf::ExecutiveTask` 与 `wolf::ExecutiveBase` 接入（`src/util/executiveutil`）：

- **互斥**：一次执行构成一次 claim，第二次并发启动被内核拒绝，`start()` 与 `startAsync()` 不会同时跑。
- `start()` 在调用线程上跑完整个批次。`startAsync()` 在 worker 线程上执行批次，回调也在实现线程上触发，宿主须自行转发到 UI 线程。
- **停止按代（generation）生效**：`stop()` 只影响已经建立的 claim，一次运行结束后停止标志即被消费，因此一次请求只作用于一次转换。
- 批次体抛出的异常由内核拦截，不会穿进框架。`waitForFinished()` 不改变执行体的存活状态。

### 3.3 停止语义

- **被取消的转换不是失败**：`state()` 取 `Canceled`，`start()` 与异步回调返回已完成的词并保留序位，未处理的词以未转换的形状返回。调用方依据 `state()` 而非错误区分停止与完成。
- 该语义与构建在 synthrt 上的分析执行体有意不同：一批歌词由彼此独立的词构成，其余词未转换时已完成的词仍然正确，编辑器应显示而非丢弃。中途停止的分析结果不是更短的正确结果，因此分析执行体返回错误。两个库各自保留自己的语义。
- **响应位置**：实现须在词边界或阶段边界响应。在批次入口读到未消费的停止请求时同样按取消处理，因此转换开始前到达的请求也生效。
- **向下传递**：每个阶段对整批只调用一次 `start`，仅停止本层不足以打断该调用，因此 `LinguistExecutive::stop()` 同时停止已创建的子执行体。synthrt 的监督树递归与执行体 `onStop()` 的直接停止可能对同一子执行体重复调用 `stop()`，各实现必须保持幂等。
- **遗留请求**：子执行体在入口读到未消费的停止请求时以 `Canceled` 返回。若该请求不是本次转换发出的，执行体把该阶段重跑一次。

### 3.4 输入模型：逐词锁定与深度截断

编辑器的歌词、发音、音素三层都可随时被用户手动修改，接口因此不限定为只能整链重算。

```cpp
ConvertInput : TaskStartInput { words: [ WordInput ], depth = Depth::Onsets }
WordInput      { lyric: string, pronunciation: optional<string>, locked: optional<LockedPhonemes> }
LockedPhonemes { phonemes: array<string>, onsets: array<bool> }   // 等长
```

**锁定层用 optional 表达，而不是「布尔值 + 值」配对**：给出即锁定，未给出即未锁定，空串与空数组因此是有意义的锁定值（锁定为空），不会与未锁定混淆。`phonemes` 与 `onsets` 必须同时给出且等长，合并为一个 optional 后，二者之一单独缺席的非法状态在类型上即无法表示。

| 锁定状态 | 执行体动作 |
| :-- | :-- |
| 全未锁定 | 全链：G2P 段 → S2P 段 → Onset 段 |
| 给出 `pronunciation` | 跳过 G2P 段，由锁定发音直接进入 S2P 段 → Onset 段 |
| 给出 `locked` | 三段全部跳过，原样透传，仅做形状校验 |

形状非法的锁定层使该词 `error` 为 `InvalidInput`，其余词照常转换。锁定层按请求深度授予：`depth` 不低于 `Phonemes` 时给出音素，`depth` 为 `Onsets` 时再给出 onset。

`depth` 是**单值截断点而非若干开关**：onset 标记与音素序列等长对齐，「需要 onset 但不需要音素」不是合法状态，用单值表达可使非法组合在类型上无法表示。请求深度可以超过组合可达深度，无 S2P 成员时转换在发音层结束且不报错，宿主应先读 `maxDepth()` 再决定请求深度。

**输入不携带语言参数**：执行体在创建时已绑定单一二元组（见「二元组注入」）。保留标记词（缺省 `SP` / `AP`）由 L6 会话层在派发前拦截，不进入执行体，见 [LinguistSession.md](LinguistSession.md) 的「保留词与空词」。工程模型自己的标记（连音符、`+` 续音符）仍归宿主处置。时长偏移属于推理 DSP 与时长模型的输入域，不在本文范围。

### 3.5 输出形状

```cpp
ConvertResult : TaskResult { words: [ WordOutput ] }
WordOutput { pronunciation, candidates, mode, error, phonemes, onsets, hitStage }
```

- 输出与输入等长且逐词对应，单个词失败不改变序位。
- `mode` 取 `Convert` / `Copy` / `Skip`，锁定层透传时为 `Copy`，`candidates` 的首个元素即主发音，锁定层不回填。
- `phonemes` 只在请求 `Phonemes` 及以上时填充，`onsets` 只在请求 `Onsets` 时填充，两者都受组合可达深度限制。
- `error` 是词级通道，`None` 表示成功，值域见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「错误值域与输出共现」。

## 4. 失败与降级语义

### 4.1 批级与词级

| 级别 | 通道 | 适用情形 |
| :-- | :-- | :-- |
| **词级** | `WordOutput::error` | 单个词失败，或某个后端、子阶段只影响部分词。整批继续 |
| **批级** | `start` / `startAsync` 返回 `Expected` 错误 | 该阶段无法进行，整批拿不到结果 |
| **加载级** | Package `Load` 失败 | 声明、exports、configuration、options、imports 任一校验失败（[LinguistDomainContract.md](LinguistDomainContract.md) 的「校验分层与 lint 判据」） |

**驱动不可用属词级，不属批级。** `multig2p-onnx` 在进程内没有驱动时，只把本来要解码的词逐个标为 `DriverUnavailable`，整批不算失败，链因此仍可退回兜底步（`src/plugins/inferenceinterpreters/multig2p/MultiG2pInterpreter.cpp`）。批级留给「驱动缺失导致整批无法解码」这类整体失败，典型情形是链的 model 步在仍有待转换词时无法构建后端，整批以 `Expected` 错误返回。

**条目数与输入数不符**在两个边界上归属不同：

- 子阶段（G2P / S2P / Onset）返回的条目数与请求不符时，语言执行体拒绝整个结果并返回 `InvalidFormat`（批级），唯一例外是停止在途，此时保留已完成的部分（`src/plugins/linguistproviders/wolflinguist/LinguistExecutiveImpl.cpp`）。
- 链变体的后端 `start()` 返回整批 `Expected` 错误时，链返回该错误并让整批失败，后续 `fallback` 不执行，停止在途时仍优先返回已完成部分。后端条目数与发送数不符仍按词级处理：链把该 run 的词标为 `ModelInferenceFailed`，后端 `Canceled` 时保留已完成的词，只把余下的词标该错误，只有未停止的短答才说明后端违约（`src/plugins/inferenceinterpreters/chain/ChainInterpreter.cpp`）。

**S2P 与 Onset 没有独立的逐词错误通道**。后段无产出表现为该词 `phonemes` 为空且不带 `error`，与「未命中不是失败」一致。空产出的告警由宿主策略决定，实现仍应让真正的异常路径走批级 `Expected`，以便宿主区分正常未命中与异常静默。

### 4.2 缺席与不可用

- **`linguist/s2p` 缺席**：该语言最深只到发音层，请求更深的 `depth` 时转换在发音层结束且不报错。这是合法的语言形态而不是容错，深度上限用 `maxDepth()` 在转换前读出（[LinguistDomainContract.md](LinguistDomainContract.md) 的「缺席时的规定产出」）。
- **`linguist/onset` 缺席**：`onsets` 与 `phonemes` 等长，逐位为 `false`，不交由宿主决定。
- **语言不可用**：歌手未声明该句柄时，extension 的查询返回 `nullptr` 或最浅深度，`createLinguist` 返回 `InvalidArgument`。歌手完全不声明语言时不挂载 extension，宿主按「该歌手无语言功能」处置，照常加载与合成，仅置灰语言相关 UI。
- `createPipeline` 与 `createLinguist` 的参数错误只作为可观察诊断，不构成新的加载期失败事由。

### 4.3 会话期失败

模型打不开、进程里缺哪个库，是安装属性，只能由一次尝试判定。这类失败不走 L4 的批级通道：L6 会话在 `warm()` 尝试后把该（歌手, 语言）路由记为 `Unavailable`，并在 `LanguageStatus::reason` 写明原因，转换前即可读出（[LinguistSession.md](LinguistSession.md) 的「状态机与缓存」）。宿主据此提示安装依赖或禁用该语言，而不是把整条链判为加载失败。

## 5. 诊断通道

诊断不进入词级 `error`，并按变化频率分置，同一执行体内恒定的信息不逐词复制。

- `hitStage`（逐词）：`dict` / `model` / `rule` / `fallback` / `locked`。前四个来自 G2P 的可选输出 `hitSource`，模块未提供时为 `Unspecified`，`locked` 标注由锁定层透传的词。宿主不读该字段不影响功能。
- `binding()`（执行体级）：该执行体生效的二元组，生命周期内恒定。
- `g2pContribution()`（执行体级）：其 G2P 子执行体的贡献定位符，宿主可据此查询包元数据。

# L5 —— 宿主接入层（建议级）

本层全部内容为建议。宿主可以自定策略，这里给出推荐做法及其依据，以便多个宿主行为一致。

## 6. 宿主接入

### 6.1 解析次序

前提是包已完成 `Load`，`DataOnly` 下 import binding 为空（[LinguistDomainContract.md](LinguistDomainContract.md) 的「DataOnly 可读面」）：

1. 由歌手包的 `SingerSpec` 取得 `WolfPipelineExtension`。无 extension 表示该歌手无语言功能，属正常状态。
2. 在 `extension->languages()` 中直接查找目标句柄，命中即可，不必遍历 imports，也不必解析任何 ID。
3. 由 `extension->createPipeline(...)` 取得 pipeline，再下转为 `WolfPipelineExecutive`。
4. 由 `pipeline->createOwnedLinguist(handle, ...)` 取得该语言的执行体，一个句柄一个执行体。

### 6.2 缺省语言

「跟随歌手」取 `extension->defaultLanguage()`，未声明时为空串。该值由 `SingerLanguages::read()` 在读声明时校验，必定是 `languages` 的键，声明了语言却缺省缺失的歌手在加载期即失败。它不参与匹配，也没有加载期与运行时语义，只记录作者向宿主表达的意图（字段语义见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「歌手语言映射」）。

### 6.3 缺依赖呈现

声库声明的依赖是强制依赖，任一缺失即整个声库 `Load` 失败，且不退回其他候选版本。**失败单位是包，不是语言**：声库声明的任一语言包缺失，该声库整体失败，不会出现「同一声库的其余语言照常可用」。宿主的义务是把失败部分逐条点名呈现。

推荐接入形态：

1. 用 `DataOnly` 预先扫描全部候选包，按 spec 2.4 的依赖选择规则自行计算依赖闭包，缺失集合即闭包与已装集合的差集。
2. 呈现粒度为 **「声库 × 语言」**。受影响的语言用缺失包 ID 反查歌手 `languages` 映射的键得出，映射键本身即语言句柄，`DataOnly` 下即可读，不必打开缺失的包。
3. 把该声库标为「待安装依赖」并阻止装入，给出逐语言缺口报告。补齐依赖后即可恢复，无需重装声库。

「缺失语言单独置灰、同一声库的其余语言照常可用」需要上位规范提供可选导入或软导入，Level 1 不提供。

包已安装但不可加载（典型情形：资源格式版本超出当前插件支持）同样不退回其他候选版本，按同一粒度硬失败。文案区分两种引导：属于正常发布、需要更新解释器能力时提示升级编辑器，`compatVersion` 声明不实时提示安装真正满足目标版本的旧版并与之并存。

## 7. 指针

- 分层、跨层约束与校验落点：[LinguistArchitecture.md](LinguistArchitecture.md) 的「层栈」「跨层硬约束」「校验矩阵」
- 声明形态、校验落点与打包期 lint：[LinguistDomainContract.md](LinguistDomainContract.md) 的「校验分层与 lint 判据」
- G2P / S2P / Onset 的 IO 词汇与 exports：[LinguistInferenceContract.md](LinguistInferenceContract.md) 的「共同模型」
- 目录、就绪态、执行体池、保留词与取消：[LinguistSession.md](LinguistSession.md) 的「会话职责」「状态机与缓存」「保留词与空词」
- 变体与 `configuration`：[LinguistVariants.md](LinguistVariants.md) 的「收录变体清单」
- 安装清单与运行期依赖：[LinguistDistribution.md](LinguistDistribution.md) 的「wolf 的安装内容」
- 资源缓存：[LinguistResourceCache.md](LinguistResourceCache.md) 的「缓存对象」
- 决策与论证：[LinguistDecisions.md](LinguistDecisions.md) 的「A 系列：现行架构决策」
