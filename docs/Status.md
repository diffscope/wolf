# Wolf 项目状态

wolf 在 synthrt spec 2.4 之上建立开放的**语言域**：注册 `linguist` 贡献类别，发布一份语言组合契约与三份链推理契约，提供语言 Provider 插件与歌手语言 Pipeline，不把具体语言能力写入 synthrt 或 dsinfer。四份契约、L6 会话层与发布面均已实现，语言包可经端口安装，宿主按 [README.md](../README.md) 的写法消费安装包。本文只回答处于什么状态、还差什么，版本号见根 `CMakeLists.txt`，设计理由见 [LinguistDecisions.md](LinguistDecisions.md)，层内规则见各分层文档。

## 外部基线

- **依赖来源**：全部依赖经 vcpkg 按 `scripts/vcpkg-manifest/vcpkg.json` 安装，可选特性为 `onnx`、`lang-packages`、`multi`、`eng` 与 `tests`。本仓 overlay 提供 `synthrt-main`、`wolf-lang-packages` 与 `cpp-pinyin2` 三个端口，排在共享 overlay 之前，拓扑见 [LinguistDistribution.md](LinguistDistribution.md) 的「三个端口」。
- **synthrt**：由 `synthrt-main` 端口按提交固定 synthrt 主线，`HEAD_REF main`，取值与取舍见 [LinguistDistribution.md](LinguistDistribution.md) 的「`synthrt-main` 端口」。
- **dsinfer**：随该端口一起构建，基础安装即提供本体，`onnx` 特性另提供 ONNX Runtime 与驱动，ORT 版本只由端口决定（A80）。
- **spec 2.4**：文本以 synthrt 主线的 [`docs/ds-spec-2.4.md`](https://github.com/diffscope/synthrt/blob/main/docs/ds-spec-2.4.md) 为准，本仓不保存副本。转换管线读取的 synthrt 提交由 `scripts/convert-g2p-packages.py` 的 `SOURCE_REF` 固定。
- **随附构建产物**：随 wolf 发布的插件、各插件缺失时的后果与最小构建的差别见 [LinguistDistribution.md](LinguistDistribution.md) 的「wolf 的安装内容」。测试桩无条件声明 `stub-miscount` 变体以供违约用例使用（A79），发行的最小构建不含桩。

## 已落地能力

- **L1 语言域身份**：`linguist` 类别、`(language, scheme)` 身份与可选的 `defaultLyric`，见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「语言域身份」。
- **L2 组合契约**：`WolfLinguist` 契约、三个固定 role、`exports` 与歌手语言映射，见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「组合契约」。
- **L3 链推理契约**：G2P、S2P、Onset 三份契约的 IO 词汇、exports 与空的 options 规则，见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「共同模型」。
- **L4 运行时装配**：pipeline extension 挂载、执行体监督树、`depth` 截断与逐词锁定、端到端取消与降级语义，见 [LinguistRuntime.md](LinguistRuntime.md) 的「运行时装配」「任务与并发模型」与「失败与降级语义」。
- **L5 宿主接入**：属建议级，wolf 不实现，宿主策略见 [LinguistRuntime.md](LinguistRuntime.md) 的「宿主接入」。
- **L6 会话层** `wolf::LinguistSession`：目录快照、就绪三态与负缓存、按代管理的执行体池、保留标记与取消句柄，见 [LinguistSession.md](LinguistSession.md) 的「会话职责」。
- **变体面**：收录变体与 `configuration` 键汇，其中 `multig2p-onnx` 已有真实模型用例（`test_MultiG2pInterpreter`），见 [LinguistVariants.md](LinguistVariants.md) 的「收录变体清单」。
- **资源缓存**：只读解析产物在执行体之间共享，见 [LinguistResourceCache.md](LinguistResourceCache.md) 的「缓存对象」。
- **错误域**：公开的 `wolf/Support/ErrorCode.h` 与独立 `wolf` error category，`NoWorker` 用于异步 worker 创建失败，`ResourceInvalid` 用于资源解析器违约，其余错误沿用 synthrt 错误域。
- **发布面**：包切分、版本兼容模型与端口拓扑，当前发布见 [LinguistDistribution.md](LinguistDistribution.md) 的「当前发布」。

## 未决项

- 仍开放的 Q 系列条目在 [LinguistDecisions.md](LinguistDecisions.md) 的「未决项」，已关闭项的来龙去脉在[历史归档](archive/LinguistDecisions-history.md)。
- **P7**：`deu` / `fra` / `spa` / `rus` / `fil` 的 `scheme` 仍是占位值 `ds`，命名规则见 A45，需要生态知识，已搁置。
- **P5**：`.dspk` 单文件形态的改发属待定，待 synthrt 侧具备解压能力后再议。
- **P6**：旧声库 manifest 的 `g2pPackageVersion` / `g2pPackages` 映射仍在迁移期。

## 限制

- 缺省语言包不含模型后端 `multi`，需要它的用例在缺省端口安装下跳过，特性取舍见 [LinguistDistribution.md](LinguistDistribution.md) 的「`wolf-lang-packages` 端口与默认值」。
- 包加载的并行度恒为 1，由 spec 规定，wolf 不提供并行加载。
- 1.0 之前不作 ABI 保证，见 [README.md](../README.md) 的「Versioning and ABI」。

## 验证

- 用例经 CTest 运行，注册条件与跳过码的唯一依据是 `src/tests/auto/CMakeLists.txt` 与 `src/tests/auto/plugins/CMakeLists.txt`。数据缺失时用例以 77 退出，ctest 记为跳过而整次运行仍返回 0，判读方法见 [LinguistDistribution.md](LinguistDistribution.md) 的「测试装配与跳过」。
- 声明与发布校验：`scripts/check-declarations.py`、`scripts/check-release-assets.py` 与 `scripts/make-lang-release.py --verify`，数据变量与夹具生成见 [LinguistDistribution.md](LinguistDistribution.md) 的「清单 feature 与 CMake 接线」。
- CI 在两个平台构建，Linux 侧额外启用 `--x-feature=lang-packages`、`--x-feature=multi` 与 `--x-feature=eng`，因而检验端口钉住的发布版与钉住声库快照的全部依赖，需要声库夹具的用例仍然跳过，见 [LinguistDistribution.md](LinguistDistribution.md) 的「CI」。

## 指针

- 文档清单与分工的唯一权威是 [LinguistArchitecture.md](LinguistArchitecture.md) 的「文档地图」，本文不另列。
- 构建与宿主用法见 [README.md](../README.md) 与 [README.zh_CN.md](README.zh_CN.md)，插件内部规范见 [PluginInternals.md](PluginInternals.md)，决策与论证只在 [LinguistDecisions.md](LinguistDecisions.md) 维护。
