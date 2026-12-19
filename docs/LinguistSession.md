# wolf 语言域会话（L6）

`LinguistSession` 是宿主直接持有的会话对象。宿主只给出歌手、语言与待转换的词，目录、就绪状态、执行体并发与保留记号词由会话在语言域内部处理。本文描述当前实现，不是对外契约，读者是维护语言域或接入宿主的开发者。

上位规范为 [spec 2.4](https://github.com/diffscope/synthrt/blob/main/docs/ds-spec-2.4.md)。分层与跨层约束见 [LinguistArchitecture.md](LinguistArchitecture.md) 的「层栈」，执行体树见 [LinguistRuntime.md](LinguistRuntime.md) 的「执行体监督树」，批次与词级输出见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「批次形状」。

## 1. 目的与读者

目录扫描、就绪判定、失败缓存、执行体池与保留记号词对任何宿主都一样，且正确行为只有一种。执行体树本身不提供这些能力，它只规定一棵子树如何创建、停止并随包释放，宿主各自补齐就会得到彼此不一致的行为，例如同一段歌词在两次调用之间重试数百次，或同一个语言包在两个宿主里给出不同的切分。

因此本层承担的是宿主无法自行决定的公共行为：失败缓存的有效期、并发执行体的数量、保留记号词的形状。线程池、进度呈现与工程记法的处理仍归宿主决定。

## 2. 会话职责

| # | 职责 | 入口 |
| :-: | :-- | :-- |
| 1 | 目录快照：从 unit 当前已加载的包重建歌手与语言清单，原子发布 | `refresh()` / `catalog()` |
| 2 | 探针：三态、声明形状与覆盖度，无副作用 | `probe()` |
| 3 | 预热：创建并保留执行体，使随后的转换不再加载资源 | `warm()` |
| 4 | 转换：一次调用处理一批词 | `convert()` |
| 5 | 成功与失败的双向缓存，二者同生共灭 | 由 `refresh()` 清空 |
| 6 | 执行体池与包的存活：按歌手持有 `PackageHandle` 与 pipeline | `release()` |
| 7 | 保留记号词：派发前拦截并按 `depth` 补齐形状 | 本文第 5 节 |
| 8 | 取消：把停止请求传到已租出的执行体 | `CancelToken` |

公共面如下，完整说明以头文件为准：

```cpp
void refresh();                        // 重建目录，清空缓存，换代
void release(const SingerRef &singer); // 释放一个歌手的池与包句柄
std::shared_ptr<const LinguistCatalog> catalog() const;
LanguageStatus probe(const SingerRef &singer, std::string_view language) const;
srt::Expected<void> warm(const SingerRef &singer, std::string_view language);
srt::Expected<std::unique_ptr<Api::Linguist::L1::ConvertResult>>
    convert(const SingerRef &singer, std::string_view language,
            const Api::Linguist::L1::ConvertInput &input,
            const CancelToken &token = CancelToken());
void setSingerPhonemes(const SingerRef &singer, std::vector<std::string> phonemes);
void setSingerPhonemeTables(const SingerRef &singer,
                            std::vector<std::vector<std::string>> tables);
std::vector<std::string> reservedMarkers() const;
void setReservedMarkers(std::vector<std::string> markers);
```

**会话不承担**的职责：异步入口（`convert()` 是同步调用）、进度上报、包的开与关（搜索路径与安装是宿主的判断）、逐词结果记忆化、工程记法（连音符、拆音续音符、切分标记）。

**目录是 `shared_ptr<const LinguistCatalog>`**，构建后不再修改，可跨 `refresh()` 持有，旧持有者继续读到旧值。**歌手以 `SingerRef` 标识**，即 `srt::ContribLocator` 加包版本：locator 是框架自身的身份（包 id + 类别 + 贡献 id），不含版本，而同一声库的多个版本可以并存。空版本只匹配唯一已加载的版本，多个版本并列时视为歧义，不做隐式选择。目录条目的 `ref` 总是具体版本，宿主把条目原样传回不会产生歧义。

字段面如下，`LinguistCatalog` 另提供 `singers()`、`find(ref)` 与可区分「歧义」与「不存在」的 `find(ref, ambiguous)`：

| 类型 | 字段 |
| :-- | :-- |
| `SingerEntry` | `ref`、`languages`、`defaultLanguage`（作者提示，不参与匹配）、`reservedMarkers` |
| `LanguageEntry` | `handle`、`binding`、`linguist`、`maxDepth`、`hasSeparatePronunciationLayer`、`phonemes`、`openSet` |
| `LanguageStatus` | `readiness`、`reason`、`maxDepth`、`hasSeparatePronunciationLayer`、`coverageKind`、`coverage`、`missingPhonemes` |

## 3. 状态机与缓存

| 态 | 含义 |
| :-- | :-- |
| `Ready` | 该 (歌手, 语言) 已预热，下一次转换不再加载资源 |
| `Cold` | 目录中有该语言，路由已确定，尚未预热 |
| `Unavailable` | 不可用，`reason` 给出原因 |

```
refresh() ──► Cold ──warm()/convert() 成功──► Ready
                │
                └──整条路由级失败──► Unavailable ──refresh()──► Cold
```

**`Cold` 不保证资源能够加载，只表示不再有待定事项。** 绑定、可达深度与层形状在加载期已由声明确定，覆盖度只是一次集合运算，因此 `Cold` 与 `Ready` 的差别仅在于资源是否已在内存。驱动是否安装、模型能否打开、词典能否读取是安装环境与包内容的属性，只能在尝试时暴露，所以 `Cold` 到 `Unavailable` 这条边存在。会话在构造时只扫描目录并发布快照，不预热：预热的开销是创建一个执行体，而初始化期需要的是确定性，不是资源已加载。

三条规则：

1. **`probe()` 不改变状态**。界面每帧查询也不得触发加载。
2. **成功与失败都缓存，但只缓存整条路由级的失败**：执行体创建失败（建 pipeline 或建执行体返回错误）、整批运行失败（`start()` 返回错误）、返回词数与请求不符。逐词失败是转换结果，不缓存。取消不是失败，也不缓存。成功与失败都按 (歌手键, 语言句柄) 分条存放。
3. **失败缓存的唯一失效点是 `refresh()`**。没有超时与后台重试，何时重新检查由宿主决定。宿主的重试方式是让包完成加载事务后重新调用 `refresh()`，该函数本身就是目录重建点。`release()` 只清除成功标记，保留已缓存的失败：释放资源不会修复一条错误的路由。`release()` 或 `refresh()` 使槽位退役后，该槽位仍在飞的转换随后到达的失败不再写入缓存，只有当前槽位上观察到的失败才入缓存。

**负缓存保存错误对象本身**（`srt::Error`），而非其文本。命中时 `warm()` 与 `convert()` 返回与首次失败相同的错误码与因果链，同一歌手的其他语言不受影响。`probe()` 把缓存的失败渲染成 `reason` 时给出错误码的 kind 与整条 cause 链，message 本身已是该 code 的罐头文本时省略 kind。加载器已经说明白的诊断（例如路由目标不是 linguist 贡献），再包装一层只会增加排查成本。

**`probe()` 报告不可用的五种情形**：歌手歧义、目录中没有该歌手、该歌手未声明该语言、命中负缓存、语言把清单声明为全集而歌手一个音素都不覆盖。最后一条是会话唯一的覆盖度判据：对**全集**清单，**零覆盖是错误路由，不是降级路由**，其他比例一律上报给宿主，会话不设阈值。

**覆盖度按声明的语言计算**。宿主有两组入口：`setSingerPhonemes()` 给出一张对所有语言通用的平面表，`setSingerPhonemeTables()` 给出每个模型阶段的原始键表（`language/phoneme` 或裸 `phoneme`）。对语言 L 与音素 p，只有每个非空阶段表都含 `L/p` 或裸 p 时才认为可唱，即模型输入先查 `L/p` 再查裸 p 的顺序；裸键因此是没有本语言标记时的通用兜底，带标记的键只覆盖本语言。空阶段表在还有其他非空表时忽略；一次调用若所有阶段表都为空，则记录「已知零库存」，所有声明音素都缺失，全集清单报 `Unavailable`，openSet 报 `Lower` 零覆盖。不调用入口才表示未知覆盖。两个入口对同一歌手互相替换，表随歌手留在目录中，歌手卸载并 `refresh()` 后释放。

**覆盖度三项**：`coverageKind` 区分 `Unknown`（宿主未给音素表，或语言未声明清单，或提供的阶段表全为空，不等同于覆盖度为零）、`Exact`、`Lower`（语言声明 openSet，清单与比例都是下界）。`Lower` 的零覆盖只表示声明的下界里没有可唱音素，不等于路由必然不可用，会话仍报 `Cold` 或 `Ready` 并交给宿主决定，`LinguistSession.h` 的 `CoverageKind::Lower` 是这一语义的权威说明。`missingPhonemes` 是歌手无法演唱的声明音素，至多 16 条，用于展示而不是清点。`maxDepth` 与 `hasSeparatePronunciationLayer` 描述组合声明的形状，与目录条目的同名字段同值，读取前应先看 `readiness`。

**执行体创建失败只把该 (歌手, 语言) 记为不可用。** 包仍处于已加载状态，目录不变，同一歌手的其他语言照常可用，宿主不需要因此重装或重扫。这类失败因此不走加载级通道（见 [LinguistRuntime.md](LinguistRuntime.md) 的「会话期失败」）。

**声明了语言却没有 linguist pipeline 的歌手不进目录**，与没有 linguist 贡献的歌手相同，但扫描会按语言记录原因（该语言路由到的 role，以及其目标为何不是 linguist 贡献）。`probe()` 的 `reason` 以及 `warm()` 与 `convert()` 的错误给出该原因，而不是「没有该歌手」。成因在加载事务：若该事务不含任何 linguist 贡献，wolf provider 从未被创建，歌手的语言映射无人校验，包照常加载，语言域只能报告原因。

## 4. 执行体池与租约

`srt::InferenceExecutive` 与 `LinguistExecutive` 都是单任务面，一个执行体同时只跑一次转换，因此 k 路并发必须对应 k 个执行体（见 [LinguistRuntime.md](LinguistRuntime.md) 的「单任务模型：一条链对应一棵子树与一个在飞任务」）。池把多开变成内部事务：

```
LinguistSession
 └─ 歌手键（包 id + 贡献 id + 版本）→ Slot
     ├─ srt::PackageHandle              延长包的存活
     ├─ SingerPipelineExecutive         由 createPipeline 交出所有权
     ├─ idle[语言] → 空闲执行体           createOwnedLinguist 返回，析构即从 pipeline 摘下
     └─ outstanding                    当前租出的数量
```

- **取用**：`convert()` 与 `warm()` 共用一条取用路径。锁内查目录、查负缓存、取一个空闲执行体。没有空闲时在锁内先占位（`outstanding` 加一），再在锁外创建执行体。
- **创建**：`createOwnedLinguist()` 返回 `std::unique_ptr`，所有权体现在类型里，指针析构即脱离并销毁。创建会加载词典并打开模型，因此必须在锁外进行，否则每帧调用的 `probe()` 会被模型加载阻塞。
- **归还**：`giveBack()` 在锁内判断槽位是否仍属于当前代。仍属当前代且执行体可复用时放回 `idle`，否则在锁外析构。以下情形一律不复用：整批失败、返回词数与请求不符（一个出过错的模块很可能再错）、取消触及过的执行体（停止后的内部状态不再可信）。
- **预热**：`warm()` 借出执行体后立即以可复用方式归还，执行体因此留在池里，随后的转换不再加载资源。
- **释放**：`release(singer)` 丢弃该歌手的槽位与包句柄，其语言回到 `Cold`，负缓存保留。回收顺序是槽位先清空空闲执行体，再释放 pipeline，因为子执行体必须先脱离并在 pipeline 之前销毁。包句柄随槽位释放，所以宿主卸载声库前应调用 `release()` 或 `refresh()`：不代管包不等于不持有包。
- **按代管理**：`refresh()` 换代，`release()` 摘除指定歌手，两者都把仍有租约的槽位转入退役列表，归还时销毁，空闲槽位立即销毁，销毁都在锁外。新的请求只从当前表取用，因此不会取得旧代的资源。
- **不设上限**：并发度是宿主线程池的属性，池随峰值伸缩，空闲执行体保留到下一次 `refresh()` 或 `release()`。驱动层按文件共享 ONNX 会话，但 pinyin 引擎的词典状态与 Lua 的 `lua_State` 属于执行体自身，不在共享之列，因此宿主应按并发需求控制池规模并及时 `release()` 或 `refresh()`。

执行体之间的解析产物共享由 `ResourceCache` 承担，会话不另建缓存层，键、归属与回收见 [LinguistResourceCache.md](LinguistResourceCache.md) 的「缓存对象」。

## 5. 保留词与空词

**保留记号词由会话层负责**，缺省集合为 `SP` 与 `AP`。这些词在派发前被拦截，执行体永远看不到它们，因此它们的输出形状与各变体的输入判定无关。处理按序：

1. 宿主为该词预置了 `pronunciation` 或锁定了音素层（`locked`）时，会话不再比对记号集合，也不以记号的形状覆盖其内容。预置即明确意图。
2. 否则歌词命中生效的记号集合时，会话自行产出该词，`mode` 为 `copy`，发音与候选都是原词。
3. 其余词原样进入批次。

保留记号词的处理只在此一处：宿主只决定哪些词不送入会话（工程记法），模块只按批次处理内容词。

**形状按 `depth` 补齐**，因为拦截后的词不再经过执行体，缺项会表现为音素层缺失或 `onsets` 与 `phonemes` 不等长：

| `depth` | 该词的输出 |
| :-- | :-- |
| `Pronunciation` | `pronunciation` 与 `candidates` 为原词 |
| `Phonemes` | 再加 `phonemes = [原词]` |
| `Onsets` | 再加 `phonemes = [原词]` 与 `onsets = [true]` |

拦截必须在派发前完成：`SP` 一旦进入执行体，就会被 S2P 当作发音查表。

**集合来源**：歌手在 `exports.reservedPhonemes` 声明的集合优先，扫描时经 `SingerLanguages::read()` 读入 `SingerEntry::reservedMarkers`，宿主不必转交。未声明自身的歌手使用会话级集合，缺省 `{SP, AP}`，采用其他记法的宿主可用 `setReservedMarkers()` 替换。域契约规定保留音素不进入 `exports.phonemes`（见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「保留符号」），两处口径一致。

**不归会话的两类输入**。空串或仅含空白的词、含空白的非空词由 G2P 契约规定，由模块侧的 `classifyLyric()` 统一判定，会话原样转发（见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「输入合法性判定次序」）。连音符、拆音续音符与切分标记属于宿主的工程模型，不是语言域概念，宿主对这类词预置 `pronunciation` 或不送入会话。

## 6. 并发与线程约束

- **全部公有成员可从任意线程调用**。目录、缓存、槽位表由会话内一把互斥量保护。
- **便宜入口只做查表**：`probe()` 与 `catalog()` 在锁内读目录与缓存，不加载资源。界面每帧查询是预期用法。
- **昂贵操作都在锁外**：执行体创建、执行体与槽位的析构、`refresh()` 的目录扫描。锁内只做查目录、查缓存、取空闲与占位，因此模型加载不会阻塞其他歌手的 `probe()`。
- **`refresh()` 可与 `convert()` 并发**：在飞执行体由退役列表接管，归还时才销毁，宿主无需自行互斥。安装包与编辑同时进行是常态。
- **`convert()` 同步执行**，阻塞调用线程。需要异步的宿主自行在线程中调用，会话不再包装 future。
- **同一 (歌手, 语言) 的多路并发**由池自动扩容，各路得到各自的执行体。一个 unit 上可以并存多个会话，各自持有目录与池。
- **析构前所有 `convert()` 必须已返回**，会话不等待它没有启动的工作。
- **取消**：`CancelToken` 的副本共享同一状态，可从任一线程置位，它只停止会话已租出的执行体。批次开始前已取消时该批不启动，返回会话自行产出的词，调用方靠令牌区分取消与完成（被取消的转换不是错误，见 [LinguistRuntime.md](LinguistRuntime.md) 的「停止语义」）。`cancel()` 在锁外对各执行体调用 `stop()`，期间涉及的执行体不会被归还销毁。

## 7. 指针

| 位置 | 内容 |
| :-- | :-- |
| `include/wolf/Session/LinguistSession.h` | 公共面：`SingerRef`、`Readiness`、`LanguageStatus`、目录、`CancelToken`、会话 |
| `src/lib/Session/LinguistSession.cpp` | 扫描、两个缓存、槽位与租约、保留记号词拦截 |
| `include/wolf/Linguist/SingerLanguages.h` | 扫描时读取歌手语言映射与 `reservedPhonemes` |
| `include/wolf/Support/ResourceCache.h` 与 `src/lib/Support/ResourceCache.cpp` | 执行体之间共享的解析产物 |
| `src/tests/auto/Session/` | 会话、宿主流程与转换后包的用例 |
| [LinguistRuntime.md](LinguistRuntime.md) | 执行体树、方法面与停止语义 |
| [LinguistDomainContract.md](LinguistDomainContract.md) | 语言身份、组合契约与保留符号 |
| [LinguistInferenceContract.md](LinguistInferenceContract.md) | 三份推理契约的 IO 与输入判定 |
