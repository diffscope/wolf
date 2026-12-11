# wolf 语言域决策历史归档

> 归档文档。本文收录被取代的决策、只对历史版本成立的形态与决策过程记录，不描述当前行为。当前结论见 [LinguistDecisions.md](../LinguistDecisions.md)。

## 1. 被取代的旧形态

### A11 — 歌手侧新增 `languages` 与 `defaultLanguage`

**决策**：歌手声明根增加两个类别追加字段，由 `SingerCategory`（synthrt 侧）解析：

- `languages`: `map<语言句柄, 本声明内的 import role>`；
- `defaultLanguage`: 句柄，必须是 `languages` 的键；`languages` 非空时必填。

歌手 `role` 恢复自由命名，`linguist/` 前缀降为书写建议。

**动因**：
1. 编辑器需要一个可选用的缺省语种字段；
2. 需要显式表达「标准 ISO 代码 ↔ 实际 linguist 贡献 ID」的对应关系。

**结构性收益**：`role` 回归 spec 2.4 §`imports` 的定义，即「导入方为该条目指定的本地 slot」。原设计把语言句柄编码进 role 后缀，是因为歌手声明白名单不允许新字段；该方案出于限制，而非更优。

**值取 role 而不取 ModuleReference 的理由**：ImportBinding 只从 `imports` 数组产生（`PackageLoader.cpp:894-917`），数组之外的 ref 不产生绑定，运行时无法获得执行工厂。这是框架事实，而非风格选择。

**`defaultLanguage` 必须显式的理由**：`JsonObject = std::map<std::string, Value, std::less<>>`（stdcorelib `support/json.h:68`），成员按键排序，声明顺序丢失，object 中不存在「第一个」成员。

**职责切分**：synthrt 只校验形状与「role 在本声明的 imports 中存在」（`ContribCreateContext::imports()`，`ContribCategory.h:60`），**不涉及任何 linguist 语义**；「键形如 `[a-z]{3}`」「目标类别为 `linguist`」「目标 `language` == 键」三条归 wolf 的 Ready-2 validator。因此两个字段对任何语言体系通用，框架中不引入 wolf 的领域知识。

**成本**：synthrt `SingerContrib.{h,cpp}` 白名单增 2 项、解析增 2 处、访问器增 2 个。这是本轮唯一动用「synthrt 个别刚需字段」额度之处。

**取代**：D9、D29 的 role 后缀方案；A8。

---


### A15 — `RuntimeOptions` 必须携带目标变体

**决策**：G2P / S2P / Onset 的 `RuntimeOptions` 类由构造参数接收目标变体，不得硬编码。

**依据**：`synthrt/lib/SVS/InferenceContrib.cpp:25-30` 逐一比对 `runtimeOptions.variant() != target.variant()`。dsinfer 的 `DurationRuntimeOptions` 硬编码 `"onnx"`，原因是该契约只有单一变体，**不可照搬**：本契约族的三份契约都是多变体。

---


### A48 — 链模块的 `exports.symbols` 是各步产出的并集

**决策**：一条 `pipe-chain` 的 `exports.symbols` 按**各产出步音素集的并集**声明；`dict` 与 `model` 两步的音素集**不要求一致**。

**成因**：A34 使 fil 的词典首次可读，随即暴露出「同一条链产出两套音素」的问题。逐包清点表明这并非 fil 独有：

| 语言 | 词典行含模型不产出的记号的比例 |
| :-- | :-- |
| `fil` | 100%（整套大写集，与模型的小写集几乎不相交） |
| `ita` | 75%（`a1 e1 i1 o1 u1` 重音标记） |
| `eng` | 44%（`ax dx`，即 `eng/plus` 的扩充符号；另有 `_r`） |
| 其余六种 | 0 |

**关键事实：`eng` 与 `ita` 的错配早已存在，且已随 `lang-v0.1.0.0` 发布**，因为它们的词典一直有效。只有 fil 的词典此前从未被读取。因此「关闭 fil 的词典以保持输出统一」缺乏依据：这会保留两个更大的错配，只隐藏最显眼的一个。

**处置**：词典保持可读。这是包的内容缺陷，归 M5；在发布前暴露优于发布后发现。

**但「M5 按并集声明 `exports.symbols`」这一推论只有一半成立**，补正如下。链的符号全集是各产出步输出的并集**再加上兜底步可能产出的内容**，而链推理契约 §3.1 要求 `symbols` 是「可能输出的原子符号**全集**」，不完整的声明即为虚假声明。因此：

> **`exports.symbols` 与 `useOriginal` 原词兜底互斥。** 原词兜底可把任意歌词作为发音产出，符号集因此无界，`symbols` 只能省略（§3.1 允许省略，宿主应告警）。

实测**全部 12 条转换出的链都使用 `useOriginal`**，因此它们目前都不能声明 `symbols`。需要静态可比对的语言包必须先放弃原词兜底（改用固定的 `defaultPronunciation`，或不配置兜底步）；这是 M5 须先作出的取舍，而非是否编写一份清单的问题。（此后 `openSet` 使宿主能够获知这一情况，见 A60。）

声库侧的义务不变：其音素表须覆盖链实际产出的并集，否则问题会推迟到运行期。

**附带的 P7 输入**：`eng` 词典使用的是比 `arpabet` 略丰富的变体，语言包应绑定 `(eng, arpabet)` 还是 `(eng, arpabet-plus)` 需要生态知识，与其余五种 `ds` 的造名一并确定。


### A81 — 发音层是否独立于音素层由 S2P 变体判定，内容级例外只做 lint

**决策**：新增事前查询 `WolfPipelineExtension::hasSeparatePronunciationLayer`，并随 `maxDepth` 的同一条链路暴露到 `LanguageStatus` 与 `LanguageEntry`。取值口径：**S2P 成员不存在或为恒等切分 ⇒ `false`，其余 ⇒ `true`**。音素层始终存在——最深可达层的符号即音素层。

**版本口径**：**包的 `compatVersion` 不动**（语言包与后端包都没有因此改变契约，这仍是纯增量，先例 A70 讲的是包的区间）；但**库 ABI 版本必须同批抬升**——公开值类型各增一个字段、契约接口新增一个纯虚函数，混用两个版本的头文件是无诊断的未定义行为。按 README《Versioning and ABI》与本计划 D1，本轮随批把 `WOLF_VERSION` 由 `0.1.0.0` 抬到 `0.2.0.0`（先例 A70 的那一批 `ad2d356` 同样在加虚函数的同一批次里抬了库版本，正是本条的依据）。`API_LEVEL` 是变体接口自身的等级，不受本条影响。

**为什么需要新属性**：`maxDepth` 只回答「能到多深」，不回答「发音与音素是不是两层」。eng 的 S2P 是 `direct`（按保留分隔符切分、不改符号），发音层就是音素层；cmn 的声库侧 S2P 是 `dict`（真分解），发音层是独立一层。两者的 `maxDepth` 相同，`imports` 集合区分不出来，宿主此前没有判据：lite 侧唯一相关的代码是按 `onsets.size() != phonemes.size()` 兜底的启发式，其注释也已自陈应当先读会话状态。

~~**判据只读 variant 的理由**：该查询必须与 `maxDepth` 同源、不创建对象，而 `dict` / `mapping` 的表与 `lua` 脚本要到 Acquire 期才由插件读入，声明期不可见。`direct` 的语义由接口定义（`S2pApiL1.h` 的 `VARIANT_DIRECT` 与 `variantKeepsSymbols()`），是唯一可静态断言的恒等变体。~~ 本项由 A84 的 exports 能力声明取代。

**内容级例外的处理**（"内容推导优先、不可推导由作者声明"的落地）：

- `dict` / `mapping` 的表可在打包期读：逐行只做等同或切分时 `check-declarations.py` 报 warning，由作者改用 `direct`（§3.2、§12）；
- `lua` 的输出无法静态判定 ⇒ 一律按 `true`（保守方向：宁可多呈现一层发音，不把发音误判成音素）；
- **本轮不引入显式声明字段**：那要动两份 schema、`ContractValues.cpp:24-32` 的未知键白名单与 15 个已装包，而现网没有触发该例外的声明。留待 Q8 复议。

**不做的**：不把该值放进 `LinguistConvertResult`（组合级常量塞进每次结果属过度设计，且与 `LinguistApiL1.h:96-99`、`:211-215` 的「宿主在转换前查询，不从输出推断」取向相反）；不新增 `Depth` 取值。

**依据**：`WolfLinguistProvider.cpp` 构造 extension 时已读 S2P 目标的 variant（与 `maxDepth` 同一处）；`docs/LinguistVariants.md` §3.2 变体表；`test_LinguistSession`（direct / 无 S2P / 未声明 / 不可用四种形态）与 `test_HostFlow`（字典形态为真）各有断言。

**来源**：用户拍板 D1（语义）、D2（判据来源）、D3（事前查询形态）、D4（wolf 实现并顺带接线 lite 的 `maxDepth` 缺口）。


## 2. 进程级词典根仲裁

### A31 — 进程级词典根仲裁器

**决策**：`algo-pinyin` 插件内持有一个 provider 域的进程级仲裁器，登记本进程唯一的词典根：同根放行，异根即**加载失败**，诊断中同时列出两个根；登记与引擎构造共用一把锁。

**拆包之后仍需仲裁器的理由**。A30 把「必然两个根」降为「正常情况下一个根」，剩余三个缺口：

1. 第三方另行发布一个 pinyin 后端包；
2. 声库逐项覆写后端模块，指向其他位置；
3. `setDictionaryPath` 与构造之间的**形式数据竞争**：即使两处写入同一个值，无同步的并发读写在 C++ 内存模型下也是未定义行为。

一把锁同时覆盖「设置全局状态」与「读取全局状态的构造」，从而关闭第 1、3 项；第 2 项由异根检测拦截。

**登记点在 Acquire**，不在执行体创建时：两个根冲突是关于**包**的事实，与绑定无关，应在承载它们的那次加载中失败。这也符合三级失败模型，即**把静默失效替换为确定性的加载期失败**。

同处补充两条旧栈缺失的守卫：构造后校验 `initialized()`（旧栈只在 `start` 期报运行时错误）；保留旧栈的词典目录预检，其注释记录了一次真实事故：路径不存在时 `Pinyin::Pinyin()` 会无限挂起，使模块永久停留在 Loading 状态。

---


### A72 — 进程级词典根的保留随配置对象存活

**决策**：`PinyinEngineRegistry::reserveRoot()` 返回一个 RAII 的 `RootReservation`，由该模块的 `Configuration` 对象持有；保留计数归零时注销该根。

**所修正的问题**：保留原先是一次不可撤销的全局写入，发生在 `createConfiguration`（Acquire）中。后果有两项，均已实测复现：

- 一次**失败**的加载会永久保留该根。此后进程中任何指向其他根的 pinyin 包都无法安装，即一个未能安装的包导致了一个可用的包无法使用；
- **卸载**也从不释放根。加载过一次 cmn 的进程此后无法更换根。

**该形状的依据**：spec 2.4 §加载事务要求「Acquire 或 Ready 创建的每项资源和状态变化都必须保持事务私有且立即写入完成日志，以便 rollback 完整撤销」，并要求修改共享目标的 provider 提供等价于 prepare / commit / abort 的机制。配置对象**本身**即为该事务私有对象：加载失败时它随事务销毁，加载成功时它随模块实例存活，卸载时它随包销毁。把保留关联到配置对象后，abort 与 release 两条路径都自动完成，无须另写三段式机制，也不会遗漏其中一段。

**保留可重入**：同一个根的第二个模块获得自己的一份保留，计数归零时才注销。异根仍然立即失败，并在诊断中列出两个根，A31 的裁决不变。

**测试**：`test_PinyinInterpreter` 增加两个用例：失败的加载之后另一个根可用、卸载之后另一个根可用。两个用例都在同一个 `SynthUnit` 内加载，因为销毁 unit 会卸载解释器插件并连带重置该单例，使用两个 unit 恰好会掩盖待测的泄漏。

---


## 3. 端口与条件构建史

### A35 — `synthrt-main` 的 `onnx` feature：ORT 载荷由端口就位

> **现行**：dsinfer 随 synthrt main 始终构建，`onnx` feature 只负责提供 ONNX Runtime 与 ONNX 驱动。下文的 `SYNTHRT_BUILD_DSINFER` 开关描述的是当时的端口形态。

**决策**：`synthrt-main` 端口新增可选 feature `onnx`，打开 `SYNTHRT_BUILD_DSINFER` 与 ONNX 驱动，并依赖共享 overlay 已有的 `onnxruntime-builds`。不启用时行为不变（dsinfer 关闭）。

> **后续（A80）**：synthrt 已改为自行 `find_package(onnxruntime-builds)`，下文「由端口铺设头文件」一段已从端口中删除。

**约束下的解法**。两条 synthrt 线的 ORT 接线不同：`refactor` 已改造为 `find_package(onnxruntime-builds)`，而当时的 `main` 仍从 `${SYNTHRT_SOURCE_DIR}/third-party/onnxruntime/default/include` 取头文件，目录不存在即 `return()`（`dsinfer/util/onnxutil/CMakeLists.txt:1-8`）。修改上游违反 C1，因此**由端口在 configure 前把头文件铺设到 main 期望的位置**。

**只需头文件**：驱动用 `stdc::SharedLibrary` 在运行期 `dlopen` 并手动解析 `OrtGetApiBase`（`Runtime/OnnxRuntime.cpp:133-171`，配合 `ORT_API_MANUAL_INIT`），链接期不引入 ORT 库。运行期把 `share/onnxruntime-builds/runtime/default/` 传给驱动即可。

**flavor 取默认值**：`onnxruntime-builds` 的默认 flavor 在 Windows 上是 DirectML NuGet，在其余平台上是 GitHub 的 CPU 包，符合需要；`cuda12` 是可选 feature，不启用。另显式传入 `DSINFER_ENABLE_CUDA=OFF`（上游缺省为 ON）。实测产出的 `libonnxdriver.so` 的 NEEDED 中不含任何 CUDA 库。

**做成 opt-in 而非常开**：不需要 multig2p 的构建无须承担 ORT 载荷与 dsinfer 编译。

dsinfer 在 main 线上随 synthrt 一起安装自己的 CMake 包（`lib/cmake/dsinfer`）。端口对两个包各做一次 config fixup，并保留父目录，因此消费方可直接 `find_package(dsinfer CONFIG)` 获得 `dsinfer::dsinfer`。驱动本身不是链接目标，按插件搜索路径在运行期加载，与其他驱动一致。


### A40 — 带外部后端的变体条件构建

**决策**：`lua`（需要 LuaJIT）按依赖是否存在条件构建。`multig2p-onnx` 链接的 dsinfer 已是硬依赖，因此始终构建。测试桩是测试程序中的静态插件，其声明由构建条件决定，**只声明本次构建未承载的三元组**。

**理由**：两个变体各自依赖一份体量可观的外部依赖，不做模型推理的构建不应为此承担代价（与 A35 把 ONNX 做成 opt-in 的理由相同）。

**桩的声明必须随之收缩**，否则真插件与桩会同时可被发现，结果取决于「首个全匹配者当选」的目录顺序，这正是 §1.2 收录纪律要避免的可表示歧义。生成 `plugin.json` 使「本次构建缺少的三元组由桩补充」成为构建期事实，无须人工维护两份清单的同步。

两种构建当时均经验证：完整构建 14 个测试，最小构建（无 dsinfer、无 LuaJIT）12 个测试，且 15 个包在两种构建下都加载通过。（A65 记录了此后最小构建的失效与修复。）


### A65 — 最小构建须能被显式选择

**决策**：增加 `WOLF_DISABLE_DSINFER` / `WOLF_DISABLE_LUAJIT` 两个开关。

**动因是一次静默失效**。A40 记录「两种构建都经验证」，而此后最小构建长期处于损坏状态，且没有任何报错：

1. 夹具 `lang-chain` 在实现取消时混入了一个 `lua` 变体模块。**无 LuaJIT 时整包加载失败**，因此 `test_ChainInterpreter` 的所有用例都失败，而不只是运行失控脚本的那一个用例。该夹具已拆出独立的 `lang-runaway` / `singer-runaway`，使用它们的用例按构建条件跳过；
2. 该问题未被发现，是因为**当时无法选出最小构建**：唯一的办法是把 `find_` 缓存项强制设为 NOTFOUND，而 `find_path` 在下一次 configure 时会重新找到依赖。最小构建目录因此在不知不觉中变回完整构建，重新构建后测试仍全部通过。

**与 A67 同源的教训**：从外部观察，一条无人使用的路径与一条无法使用的路径并无区别。

---


## 4. 取消口径的中间形态

### A41 — 推理执行体的取消口径

**决策**：五个推理解释器的执行体一律实现协作式取消。口径有三条：

1. **取消不是失败**：`state()` 取 `Canceled`，已完成的词照常返回。调用方需要了解链执行到的位置，而 `Error` 只表示执行未成功；
2. **无执行时 `stop()` 为空操作**：若越过本次执行的取消请求保留到下一批，「停止一个已结束的批次」会静默取消下一个批次，这是最难排查的一类故障；
3. **「词边界」对可能自身陷入死循环的实现不成立**，此类实现须另备中断手段（A42）。

> **后续（A73 补记）**：第 2 条已修订。子执行体现在把入口处未消费的停止请求视为对本批的取消，陈旧停止请求由父级 linguist 执行体识别并重试该阶段。

**此前缺失的原因**：运行时文档写明「实现须在**词边界**响应」，而五个执行体的 `stop()` 一律 `return {}`，即请求被接受却从不生效。表查询的批次以微秒计，因此未被察觉；`lua` 则可能永久挂起。这是一条文档要求而实现遗漏的口径，已在复核时补齐。

---


### A76 — 取消语义分两级：父级消费，子级在入口清除

**决策**：`LinguistExecutiveImpl`（父级）用 `exchange` **消费**取消位，因此开始前发出的取消生效（A73）；六个推理执行体（子级）在每轮入口**清除**自身的取消位。

> **后续（A73 补记）**：子级在入口清除取消位的做法已被取代。子执行体现与父级采用同一口径，陈旧停止由父级识别并重试该阶段；本条仅作为历史记录保留。

**不统一口径的理由**：差别在于由哪一方控制。会话租用父执行体，只在租约期内对其调用 `stop()`，因此消费语义正确。而子执行体的 `stop()` 由父级**广播**，可能比父级本轮执行存续更久：父级因预置取消而提前返回时，子执行体根本未运行，却保留了一个陈旧的取消位。若子级也采用消费语义，该位会取消下一轮。

**本条来自测试结果，而非推演**：把消费语义同时应用于子执行体后，`test_LuaInterpreters` 中一条早已存在的用例立即失败，该用例固定的正是「停止一个未运行的执行体不应取消任何执行」。该用例是正确的。

---


## 5. 版本口径与分批发布史

### A54 — 后端包声明兼容区间，依赖方指向下沿

**决策**：后端包（`g2p-multi`、`g2p-pinyin`）的 `compatVersion` 取修订号 **0**；语言包的 `compatVersion` 等于 `version`；依赖方把目标版本写为后端的 `compatVersion`。**其中关于语言包的一条已被 A68 推翻（语言包同样取修订号 0），本条只有后端包与「依赖方指向下沿」两句仍然有效。**

**理由**：打包修订之间变化的是**打包**，而非依赖方绑定的对象。模块 `ref` 及其契约未变，因此按修订 0 构建的消费方仍应由修订 3 服务。~~语言包则无人依赖，且 `cmn` / `yue` 的模块声明形态确实变了（发布纪律第 4 条），故各自是一个点。~~ **「语言包无人依赖」在记录本条的同一批工作中即已被 A66 推翻，见 A68。**

**本条由加载器行为促成，而非推演得出**：依赖版本原先写为后端当前版本的字面量，第一次递增修订号时，九个语言包同时报告「no installed Package satisfies dependency wolf/g2p-multi」。区间机制正是为此类情形而设，此前只是未被使用。

**边界**：改变了声明形态的修订仍属破坏性更新，须手工提高下沿；自动化只覆盖「修订是纯打包变化」这一常见情形。

---


### A55 — B3 分批：四种语言先闭包

**决策**：`eng` / `por` / `kor` / `ita` 补齐 `linguist` 贡献与 `direct` S2P，成为完整的语言闭包。

**B3 可拆分**，拆分后分为三档：

| 档 | 语言 | 状态 |
| :-- | :-- | :-- |
| 可直接闭包 | `eng` `por` `kor` `ita` | G2P 已产出空格分隔的音素 ⇒ S2P 用 `direct`；`scheme` 已定（A49）；Onset 契约允许省略且无规则资源 |
| 等待定名 | `deu` `fra` `spa` `rus` `fil` | 同上，但 `scheme` 仍是占位（P7） |
| 需要内容决策 | `cmn` `yue` `jpn` | G2P 产出的是**音节**，S2P 需要真实的音节→音素词典，全仓没有 |

> **后续（A66）**：第三档的前提已被推翻。该词典是**歌手包的内容**而非语言包的内容，全仓没有该词典正是因为它不属于本仓。这三种语言只提供 `inference` 是最终形态，而非待补的缺口。

**`exports.phonemes` 取自该语言自身的词典**，词典是该语言所用音素集的权威来源。模型产出的词以及「查不到即原样返回」的词都可能超出该清单；域契约 §4.1 把该清单定为**对齐基准**，且 Level 1 不做加载期强制校验，A50 的取舍正依赖于此。若将来要使其成为硬约束，须先放弃原词返回。

**S2P 声明其服务的二元组**，而不按变体文档「`direct` 应省略 `exports.languages`」的通例省略：该通例针对通用模块，而语言包内的 `direct` 专为该语言服务，声明二元组才能使二元组匹配在加载期执行，而非留给宿主告警。


### A82 — 全部 15 个包一次性重置到 `1.0.0.0`

**决策**：本次发布把 wolf 的 15 个包（13 个转换出的 `lang-*`、`wolf/g2p-multi`、`wolf/g2p-pinyin`，外加手写的 `wolf/lang-zxx`）统一重置为 `version = 1.0.0.0`、`compatVersion = 1.0.0.0`。转换器用常量 `RELEASE_BASELINE` 表达，`wolf/g2p-pinyin` 不再从引擎端口取版本。旧的 release 与 tag 全部撤回后重发。

**性质**：一次性基线，不是新规则。下一次发布恢复正常递增（`1.0.0.1`、`1.0.0.2`…），`compatVersion` 保持 `1.0.0.0` 不抬，A68 的修订号纪律从那一版起重新生效。因此 `compat_floor()` 保留但本次不使用。

**代价**：区间退化为单点（版本与下沿相等），第 4 段暂时不再区分修订。引擎版本不再进版本号，可追溯性改由 `converted.json` 的 `cppPinyinRef` 承担，A82 里「包版本跟随引擎」的那半条因此作废（产出变化的判据不受影响）。

**后果**：任何声明旧版本号（例如 `wolf/lang-cmn 1.0.1.0`）的声库在本次重置后无法解析。三套测试声库实测全部报 `no installed Package satisfies dependency wolf/lang-cmn`，必须同步更新依赖目标到 `1.0.0.0`。这是重置的必然结果而非缺陷，前期无对外发布的声库，故可接受。

**来源**：用户拍板。先选「全部 15 个包」，再在冲突裁决中确认「真·全部 15 个包，g2p-pinyin 也写死 1.0.0.0」，并确认基线性质为「一次性，以后正常递增」。


## 6. L6 设计自检

### A62 — L6 设计的自检结论

**决策**：在实现之前按三条判据自检设计（能否稳定实现、扩展接口是否足够、有无过度冗余），并据此修正。完整清单见 [LinguistSession.md](../LinguistSession.md) §12。

**两处不修正即会导致崩溃**：

1. **池必须持有 `PackageHandle`。** pipeline 由 `SingerSpec&` 构建，而框架明确规定执行体必须在其贡献所属 Package 释放之前销毁（`ContribExecutive.h:31-33`）。原稿只声明「不代管包的打开与关闭」，遗漏了池**实际上**延长包生命周期这一点。**「不代管」不等于「不持有」**，因此还须向宿主提供显式的释放点 `release(singer)`；
2. **`refresh()` 不能清空在飞条目。** 原稿写「池随 refresh 清空」，而重扫与转换必然并发：用户安装包时编辑器不会停止工作。把互斥责任推给宿主，等于把一个必然发生的竞态交给宿主处理。改为按代管理：换代后空闲条目立即丢弃，已租出的条目在归还时丢弃。

**一处非常规所有权必须写明**：`createChild` 返回的子执行体仍归父执行体所有，`delete` 才表示「脱离」（`ContribExecutive.h:70-76`）。池的驱逐路径因此是 `delete`；不 delete 会使子执行体在 pipeline 下无限累积，因为 `createLinguist` 不做记忆化，每次调用都新建（`WolfPipelineExecutive.cpp:22-39`）。

**删除的三处冗余**：`LanguageStatus::binding`（目录的 `LanguageEntry` 已携带）、`refresh()` 的 `Expected<void>`（包能加载即已通过 Ready-2 校验，重扫无失败路径，而**永不失败的 `Expected` 属于噪声**）、池的观测 / 收缩 API（`release()` 作为释放点本已必需，一个机制兼顾两种用途）。

**三处明确为决定而非遗漏**：不提供异步入口（宿主已有线程池与任务模型，再包装一层 future 只会多出一套需要对齐的取消与线程语义）、不报告进度（lite 的两个任务都使用 indeterminate 进度条，没有分母）、不缓存逐词结果（那属于记忆化，与资源去重不同）。

**两条经代码核实而非推演**：`createLinguist` 不做记忆化，因此池的设计成立；预置了 `pronunciation` 的词标为 `copy` 但不带 `locked`，因而仍经过 S2P 与 Onset，所以 lite 的 `convertS2p` 可映射为「一个词、预置发音、`depth = Onsets`」。

---


## 7. 已关闭的未决项

Q2、Q3、Q4、Q7 处置时已关闭，Q6 与 Q8 的旧表述随后被取代，一并留在此处。

| # | 项 | 结论 |
| :-- | :-- | :-- |
| Q2 | `stop()` 在词边界响应的时延上界 | 实测约 50 µs（最坏情形）。不写入规范，因为上界由钩子的指令预算决定，而非计时器 |
| Q3 | 契约的 JSON Schema 发布物 | 已产出于 `docs/schemas/`，由 `scripts/check-declarations.py` 对真实包执行 |
| Q4 | 打包期 lint 是否单独立项 | 不单独立项，由 `scripts/check-declarations.py` 承担，`make-lang-release.py` 在打包前调用 |
| Q6 | 歌手语言映射字段的上游合并时点 | 旧记录写「在 synthrt 的 `onnxruntime-builds-uptake` 分支落地」，该分支现已并入主线，端口固定主线提交 |
| Q7 | 旧 `srt::ITask::startAsync` 的通知时序 | 已关闭。新执行内核没有旧 `finish()` 路径，状态由 `TaskExecution` 的互斥量与条件变量保护 |
| Q8 | S2P 层形状的内容级例外 | 旧口径按变体名白名单判定，已由 A84 取代，现由解释器的 `exports.preservesSymbols` 声明 |

## 8. D 系列历史台账处置


原 D1-D30 出自变体草案的台账节。**其实质内容已全部并入新文档**（下表末列给出位置），五份草案已删除，论证过程可经 git 历史回溯。当前判定：

| 原编号 | 处置 | 位置 |
| :-- | :-- | :-- |
| D1、D2、D15-D18 | 被 A2 取代（三契约拓扑作废，回到 3 份） | — |
| D3 | 已并入 | 变体 §4.4「`model` 绑定」行、§5.6「语言引用词法」行 |
| D4 | 已并入 | 变体 §4.4「配置入口」行 |
| D5 | 已并入 | 变体 §4.4「`model` 绑定」行 |
| D6 | 已并入 | 变体 §5.6 全表 |
| D7 | 已并入 | 变体 §6.7 全表 |
| D8 | 已并入 | 链推理契约 §3.4.5 共现约束（`mode=skip` 契约优先） |
| D9、D29 | 被 A11 取代（role 后缀方案 → `languages` 映射） | — |
| D10 | 已并入 | 变体 §7 移植来源表 |
| D11 | **推翻**。原判定「基数上界未执行」不成立：role 在模块内的唯一性由框架强制（spec 2.4 §`imports`；`PackageLoader.cpp:1365-1369`、`ContribCategory_p.h::addImport`），三个固定 role 的上界在结构上成立，不是缺口，无须收敛，也不产生「就地加严须在发布注记列明」的义务 | — |
| D12 | 作废：`ds-dict` G2P 化路线随 A2 取消 | — |
| D13 | 已并入 | 变体 §3.3 的「已知实现缺陷」注、Status B2 |
| D14 | 被 L4 诊断通道取代 | `LinguistRuntime.md` §6 |
| D19-D23 | 已并入 | 链推理契约 §2.1 / §4.1 / §5.1 的可省略条款 |
| D20 | 作废：`lstm-onnx` 备案，A2 之后归 `pipe-chain` 变体内部事务，不再是待收录契约 | — |
| D26-D28、D-P1~P8 | D-P1 被 A19 取代（独立资源仓 → wolf 仓 Release）；其余已并入 | `LinguistDistribution.md` |
| D-R1~D-R6 | D-R2 被 A14 部分取代（单一任务门保留，多任务形状作废）；其余已并入 | `LinguistRuntime.md` §8 |


## 9. 复核轮次记录


旧变体草案的九轮攻防复核记录（对照面快照、防线记录、下轮攻击者须知）**不迁移**，可经 git 历史回溯。其中确认有效的事实断言已并入 A 系列的依据栏。

一处需要更正的复核结论：多轮复核声明的「synthrt origin/main 观察点即 HEAD、未漂移」已失效。其后 main 前进了一个提交（*Update registry usage*，2026-09-04），该提交改动了 `ContribCategory.h` 第 158 行下方的注册表导出宏；已复核全部被引锚点在该提交上仍然命中。



