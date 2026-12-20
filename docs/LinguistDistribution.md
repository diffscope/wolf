# wolf 公共语言包发布与 vcpkg 端口

本文规定公共语言包的**形态、身份、版本模型与发布渠道**，以及 wolf 的 **vcpkg 端口拓扑**。

上位规范是 synthrt 仓库的 [spec 2.4](https://github.com/diffscope/synthrt/blob/main/docs/ds-spec-2.4.md)，本文按其中的章节名引用，不写行号。本文属 wolf 实现文档，不构成对外契约。

## 1. 目的与读者

读者有两类。**发布方**据此出包、改端口、发 release。**宿主接入方**据此确定依赖写哪个版本、更新时保留哪些目录。

本文只覆盖发布面。语言身份与组合契约见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「语言域身份」，推理契约见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「共同模型」，变体与资源配置见 [LinguistVariants.md](LinguistVariants.md) 的「收录变体清单」，运行期装配与插件路径见 [LinguistRuntime.md](LinguistRuntime.md) 的「插件安装布局」，层栈与跨层约束见 [LinguistArchitecture.md](LinguistArchitecture.md) 的「层栈」。设计理由以 [LinguistDecisions.md](LinguistDecisions.md) 的 A 编号引用。

## 2. 交付物与包切分

### 2.1 发布物形态：解包即目录

**wolf 的发布资产是解包后即为 Package root 的 zip，不是 `.dspk` 单文件**（A18）。

spec 2.4 §文件结构 把可分发单位定为以 `dspk` 为扩展名的单文件 ZIP，§安装 把安装定义为把该文件解压到某个目录，并规定 Loader 只从已完成安装的 Package 目录执行 `Probe` 与 `load`，不得直接加载 raw DSPK。wolf 与当前宿主都没有安装器，因此 wolf 直接发布目录树，由宿主或 vcpkg 端口解包到包搜索路径。由此有三条约定。

- **每个包一个 zip 资产**，解包后得到一个 Package root 目录。
- **包搜索路径下每个子目录是一个 Package**。加载器只接受目录：路径不是目录时报告 `FileNotFound`，搜索路径也只枚举子目录。目录名不参与识别，`id` 与 `version` 从 `desc.json` 读出，但在同一搜索路径内目录名必须唯一。归档解包得到的目录名是包 ID 中 `/` 换成 `-` 的形式，不含版本号。
- 分发 `.dspk` 时每个宿主都要自行实现 spec 2.4 §安全解包 的全部要求，即 UTF-8 文件名、碰撞拒绝、资源限制与原子安装，这是 wolf 不分发它的原因。改发 `.dspk` 属待定项，登记处见 [Status.md](Status.md) 的「未决项」。

目录名不含版本号，因此需要并存安装多个版本的宿主须自行区分目录名。

### 2.2 三类资产

每个包一个归档，按来源分三类。包的数量、各归档的文件名与摘要只在「当前发布」一节维护，本文其他位置与别的文档都不复述。

| 类别 | 包 | 来源与形态 |
| :-- | :-- | :-- |
| 语言包 | `wolf/lang-<iso>` | 转换自 synthrt 侧的旧套件。`eng`、`ita`、`kor`、`por` 的包同时含 `linguist` 组合声明，其余语言的包只含 G2P 推理模块 |
| 共享后端包 | `wolf/g2p-multi`、`wolf/g2p-pinyin` | 不含语言身份，只提供其他包在 `dependencies` 中引用的推理模块。前者是模型后端，后者是 `cmn` 与 `yue` 共用的规则引擎后端 |
| 直通包 | `wolf/lang-zxx` | 手写而非转换产物，把数字、标点与孤立符号按 `copy` 处理（A25） |

语言包的 `language` 取值为 `cmn`、`deu`、`eng`、`fil`、`fra`、`ita`、`jpn`、`kor`、`por`、`rus`、`spa`、`yue`、`zxx`。其中 `deu`、`fra`、`spa`、`rus`、`fil` 五种的 `scheme` 仍是占位值 `ds`，命名规则见 A45，登记处见 [Status.md](Status.md) 的「未决项」。

### 2.3 命名与版本

- **归档名**：包 ID 中的 `/` 换成 `-`，再接 `-<规范化四段版本>.zip`，例如 `wolf-lang-cmn-1.0.0.1.zip`。
- **解包目录名**：包 ID 中 `/` 换成 `-` 的形式，不含版本号，例如 `wolf-lang-cmn`。
- **包版本**：四段（spec 2.4 §版本）。前三段标识源资源，第四段是打包修订号，取值规则见「第四位版本号：打包修订号」。
- **bundleVersion**：一次 release 的快照版本，只标记快照，不参与任何包的版本求解。
- **端口 feature 名**：包 ID 尾部去掉 `lang-` 或 `g2p-` 前缀，即 `cmn` 或 `multi` 这样的裸名，端口按裸名匹配所选 feature。

### 2.4 转换管线与产物去向

**转换的中间产物与成品一律不进入 wolf 的 git 历史**（A28）。语言资源包含数十 MB 的词典与模型，入库会永久增加仓库体积，release 资产是更合适的载体。

- **wolf git**：转换与发布脚本，`wolf/lang-zxx` 的源（`scripts/make-test-fixtures.py` 的 `wolf-lang-zxx` 表项），以及夹具生成器。
- **gitignored 的 `build/`**：转换输出、归档与 `manifest.json`。
- **wolf release**：zip 资产与 `manifest.json`。
- **本仓 overlay 端口**：`scripts/vcpkg-ports/wolf-lang-packages/` 的 `assets.cmake` 与 `vcpkg.json`，二者是生成物，随 release 同步。

`scripts/convert-g2p-packages.py` 读取两个来源：

```sh
python3 scripts/convert-g2p-packages.py \
    --synthrt ../synthrt \
    --out build/lang-packages \
    --cpp-pinyin-dict deps/vcpkg/installed/<triplet>/share/cpp-pinyin2/dict
```

源资源经 `git show` 与 `git ls-tree` 按脚本中固定的 `SOURCE_REF` 读取，这样 refactor 线日后被删除或回收后转换仍可复现。`wolf/g2p-pinyin` 的词典不来自旧套件，而取自本仓所链接的 `cpp-pinyin2` 端口，因为词典与读取它的引擎是同一件工件（A30）。两个来源的 ref 都写入 `converted.json`（`sourceRef` 与 `cppPinyinRef`），追溯性由该字段承担，而不由版本号承担。

### 2.5 逐语言达标核对表（发布清单）

> 本表是发布核对清单，不是引擎约束。引擎允许更浅的组合，浅组合是合法的语言形态。本表因此不新增任何加载期校验。口径、检测方式与后果见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「校验分层与 lint 判据」。

| 语言 | 卡拍层由谁提供 | 是否登记为无卡拍层 |
| :-- | :-- | :-- |
| `cmn`、`yue` | 声库。本机夹具实测，发布中的歌手包未实测 | 否，夹具组合按声明达标 |
| `eng`、`ita`、`kor`、`por` | 语言包实测**不提供**（其 linguist 只有 G2P 与 S2P），声库未实测 | 未实测 |
| `jpn`、`deu`、`fil`、`fra`、`rus`、`spa` | 语言包实测**不提供**（该包只发 G2P，不发 linguist），声库未实测 | 未实测 |
| `zxx` | 语言包实测**不提供**（`zxx-passthrough` 只有 G2P 与 S2P），声库未实测 | 未实测 |

判定方式是读 `probe().maxDepth`：达到 `Depth::Onsets` 即该语言的卡拍层由声库提供。语言包侧不提供时，只能由声库补上，或两方都无法提供规则资源时登记为无卡拍层并写明宿主的实际行为，不允许默默缺层。

表中只有 `cmn` 与 `yue` 两行由回归用例守住：[test_LinguistSession.cpp](../src/tests/auto/Session/test_LinguistSession.cpp) 的 `test_LinguistSession_ReportsTheOnsetLayerAsTheDeepestLayer` 在声库夹具组合上对歌手声明的每个语言断言 `maxDepth == Depth::Onsets`，并按该深度转换一次。夹具是夹具，不是发布中的歌手包，其余各行在发布前须按上面的判定方式对真实歌手包复核。

## 3. 版本兼容模型（规范性）

### 3.1 区间在提供方，目标点在依赖方

不为依赖方新增任何区间文法，spec 2.4 §版本 已经规定了全部所需机制。

- **依赖方**（声库、语言包）：`dependencies[].version` 写**目标版本**，即实际依赖的最低语义版本。spec 2.4 §描述文件 明确该值不表示必须加载该精确版本。
- **提供方**（公共包）：以 `[compatVersion, version]` 承诺区间，缺省 `compatVersion = version`，即单点区间。spec 2.4 §版本 规定 `compatVersion` 不得大于 `version`。

求解按框架既定规则完成（spec 2.4 §加载）：候选条件是依赖目标落在 `[compatVersion, version]` 内，先按搜索路径优先、同一路径取最高版本，选中后任何阶段失败都不回退到其他候选，多个版本可以同时加载。

「声库要求 1.0.0.0 ≤ x ≤ 2.0.0.0」等价于「声库固定目标 `1.0.0.0`，公共包声明 `compatVersion=1.0.0.0` 与 `version=2.0.0.0`」。只有破坏性更新（抬升 `compatVersion`）才使旧目标失配，此时按「宿主的更新义务」并存安装旧版本。

依赖方不设兼容上限文法的理由：兼容性从哪个版本起被破坏只有资源包作者掌握，spec 2.4 §版本 把兼容承诺的主体责任规定给 Package 作者。声库作者预设上限是对未来的猜测，设错即造成假阳性拒绝。

### 3.2 第四位版本号：打包修订号

包的第四段是**本管线对该资源的打包次序**（A53）。`scripts/convert-g2p-packages.py` 的 `PACKAGING_REVISION`（当前值为 1）记录该管线的输出次序，`PACKAGE_VERSION` 由 `RELEASE_BASELINE` 与它推导（`four_part(RELEASE_BASELINE, PACKAGING_REVISION)`），兼容下沿由同一组版本辅助函数按修订号 0 得出。

**管线对同一输入产出不同结果时必须抬升该位。** 判据不只覆盖声明的形状，也覆盖链对同一歌词的产出（A83）。否则两个内容不同的包使用同一版本，而 spec 2.4 §版本 要求同一身份的内容相同，消费方拿到哪一个取决于下载到的是哪一个。

基线重置把全部包一次性取为 `1.0.0.0`，`compatVersion` 同值（`RELEASE_BASELINE`，A82）。重置之后第四段从 1 重新计数，当前 `PACKAGING_REVISION` 为 1，`PACKAGE_VERSION` 推导为 `1.0.0.1`，各包的 `compatVersion` 为 `1.0.0.0`。当前发布为 `1.0.0.1`，区间为 `[1.0.0.0, 1.0.0.1]`，不再是单点。手工编写的 `wolf/lang-zxx` 同为 `1.0.0.1`。

后续只抬 `PACKAGING_REVISION`，`desc.json` 中的 `version` 与归档名就会一起改变，不需要另改版本常量。`wolf/lang-zxx` 的版本在夹具表中手工维护。

**vcpkg 的 `port-version` 与打包修订号是两个轴。** `port-version` 记录端口配方在同一个上游版本下的修正，打包修订号记录归档内容的产出次序。换一次 release 抬升 `wolf-lang-packages` 的 `version-string`（等于 bundleVersion），只改端口配方才抬升它的 `port-version`。三个端口当前的 `port-version` 分别是 `synthrt-main` 为 11、`wolf-lang-packages` 为 1、`cpp-pinyin2` 为 1。

### 3.3 `compatVersion` 取值与强制

两类包的 `compatVersion` 取法一致，都是**修订号下沿**（A68）。后端包（`g2p-multi`、`g2p-pinyin`）与语言包都取修订 0：修订之间变化的是打包，依赖方绑定的模块 ref 与契约不变，而 spec 2.4 §版本 只在六项公开表面被破坏时才要求抬升 `compatVersion`。

**依赖目标可以指向目标包区间内的任意版本**（A85）。`dependencies[].version` 写消费方实际要求的最低语义版本，只要它落在目标某个候选包的闭区间 `[compatVersion, version]` 内，加载器就能满足该依赖：目标包提供 `compatVersion` 到 `version` 的兼容承诺，依赖目标取区间下界（`compatVersion`）是最宽松的写法，取更高修订则要求目标至少具备该修订的内容。钉修订的用途是让消费方明确要求某个打包修订引入的产出修复（A83），同时仍允许提供方在区间内继续发布后续修订。只有提供方抬升 `compatVersion` 超过旧目标（破坏性更新）时，旧目标才失配，此时按「宿主的更新义务」并存安装旧版本。

该规则由 lint 强制执行：`scripts/check-declarations.py` 在目标包同属本次检查的包集合时，检查每个 `dependencies[].version` 是否落入至少一个同 id 候选包的 `[compatVersion, version]` 内，不落入即报告**错误**并列出各候选区间，发布脚本据此拒绝打包。多版本输入下按候选集合判断，不按 id 覆盖。跨包 `imports[].ref` 也按引用方声明的目标版本在该集合中解析，先筛出区间覆盖目标的候选，再取最高版本，与加载器一致。引用方未在 `dependencies` 中声明该包 id 时，lint 报告未声明依赖错误。目标不在同一集合内时该检查跳过，因为无法在不猜测的前提下核对。A69 已否决运行期能力晚绑定，这项检查是约束的唯一机制。

回归必须使用「旧依赖方与新包」的组合：`wolf/test-compat-consumer` 钉 `1.0.0.2`，由 `version` 为 `1.0.0.3`、`compatVersion` 为 `1.0.0.0` 的 `wolf/test-compat-provider` 供给，lint 通过。`wolf/test-compat-consumer-too-new` 钉 `1.0.0.4`，超出 provider 的 `version`，lint 与加载器都拒绝。夹具与包一起重新生成时，这类失效不会出现。

### 3.4 wolf 的发布规则

1. **非破坏性内容更新**（词典增补、模型替换、资源纠错）：只抬升 `version`，`compatVersion` 不变。
2. **破坏性更新**（触发 spec 2.4 §版本 所列公开表面的变更）：`compatVersion` 抬升至破坏起点。
3. **资源格式版本抬升视同破坏性更新**：变体的 `formatVersion` 抬升时 `compatVersion` 必须同步抬升，数据格式不兼容旧插件即意味着包级不兼容。
4. **`scheme` 变更即破坏性更新**：`scheme` 是 G2P、S2P 与语言组合之间的匹配键（[LinguistDomainContract.md](LinguistDomainContract.md) 的「身份二元组」），改动使既有链路失配，必须抬升 `compatVersion`。
5. **发布注记义务**：破坏性变更须逐条列出受影响的公开表面，各语言的 `scheme` 取值在首次发布注记中列明。

### 3.5 宿主的更新义务

1. **并存安装**：更新即向包根**添加**新版本目录，不删除、不覆盖。被破坏性更新淘汰但仍被在役声库依赖的旧版本必须保留。同一身份（`id` 与规范化版本）出现两个目录属于安装缺陷，存在歧义即失败。归档目录名不含版本号，并存安装时由宿主选择目录名。
2. **更新预检**：升级前按 DataOnly 扫描已安装声库的依赖目标，提示受影响的声库清单。
3. **失败呈现**：包存在但加载失败时不得回退到其他候选，提示文案须区分「升级编辑器」与「安装兼容版本」。

### 3.6 包搜索路径顺序

**公共语言包路径必须排在声库内置包路径之前。** spec 2.4 §加载 规定某个 Package 身份第一次出现时，其所在来源成为本次解析中的唯一来源，后续搜索路径中的同身份 Package 被遮蔽。公共包排在前面，声库自带的同身份旧副本就不会抢先生效。

## 4. 发布渠道与发布表

- **宿主**：wolf 仓库的 GitHub Releases，不另设资源仓库（A19）。
- **tag 命名空间隔离**：资源发布使用 `lang-v<bundleVersion>`，与代码发布的 `v<x.y.z>` 分开。
- **一次 release 即一次全量快照**：含全部包的归档与一份 `manifest.json`。各包的 `version` 在各自 `desc.json` 中独立演进，bundleVersion 只标记快照。
- **`manifest.json`** 由 `scripts/make-lang-release.py` 写出，供编辑器插件管理器等下载方使用。字段为 `bundleVersion`、`packages`，以及仅在使用 `--exclude` 时出现的 `excluded`。`packages` 的每个条目含 `id`、`file`、`sha512`、`version`、`compatVersion`、`directory`、`size`（字节）与 `breaking`（脚本一律写 `false`）。

```json
{ "bundleVersion": "1.0.0.1",
  "packages": [
    { "id": "wolf/lang-cmn", "file": "wolf-lang-cmn-1.0.0.1.zip", "sha512": "…",
      "version": "1.0.0.1", "compatVersion": "1.0.0.0", "directory": "wolf-lang-cmn",
      "size": …, "breaking": false } ] }
```

- **SHA512 是完整性校验而非真实性证明**：spec 2.4 §安全解包 的「安全边界」注说明规范不提供来源认证，ZIP 实现提供的完整性检查不构成来源真实性证明。真实性由 release 渠道的仓库写权限保证。
- **release 必须无凭证可达**：`vcpkg_download_distfile` 以不带凭证的 curl 下载，私有仓库的 release 资产对未认证请求返回 404，表现为资产不存在。端口因此不处理任何凭证，凭证既不应进入被提交的文件，也不应进入每个消费方的构建环境。无网络或需要测试未发布数据时改用消费侧替代来源，见「清单 feature 与 CMake 接线」。
- **许可证与排除**：`wolf/lang-eng` 正常发布，其词典不带许可证头，来源与许可须在 release notes 中注明。需要排除某个包时由 `make-lang-release.py --exclude` 指定，排除的包 ID 记入 `manifest.json` 的 `excluded`。

### 4.1 当前发布

当前 release 为 `lang-v1.0.0.1`（`scripts/vcpkg-ports/wolf-lang-packages/assets.cmake` 中的 `WOLF_LANG_PACKAGES_BUNDLE_VERSION`），含下列归档。

| 包 | 版本 | 归档 |
| :-- | :-- | :-- |
| `wolf/g2p-multi` | 1.0.0.1 | `wolf-g2p-multi-1.0.0.1.zip` |
| `wolf/g2p-pinyin` | 1.0.0.1 | `wolf-g2p-pinyin-1.0.0.1.zip` |
| `wolf/lang-cmn`、`wolf/lang-yue` | 1.0.0.1 | `wolf-lang-cmn-1.0.0.1.zip`、`wolf-lang-yue-1.0.0.1.zip` |
| `wolf/lang-deu`、`wolf/lang-eng`、`wolf/lang-fil`、`wolf/lang-fra`、`wolf/lang-ita`、`wolf/lang-kor`、`wolf/lang-por`、`wolf/lang-rus`、`wolf/lang-spa` | 1.0.0.1 | `wolf-lang-<iso>-1.0.0.1.zip` |
| `wolf/lang-jpn` | 1.0.0.1 | `wolf-lang-jpn-1.0.0.1.zip` |
| `wolf/lang-zxx` | 1.0.0.1 | `wolf-lang-zxx-1.0.0.1.zip` |

套件顺序（`WOLF_LANG_PACKAGES_SUITES`）为 `multi;pinyin;cmn;deu;eng;fil;fra;ita;jpn;kor;por;rus;spa;yue;zxx`。

**本表是包数量与各包版本的唯一权威**，其他文档只写指针。

### 4.2 发布与端口同步

端口位于本仓（A29），同步因此是单仓库内的一步。

1. 运行 `scripts/make-lang-release.py`（`--converted`、`--extra build/test-fixtures/wolf-lang-zxx`、`--out`、`--bundle-version`、`--verify`、`--port scripts/vcpkg-ports/wolf-lang-packages`）：按「三类资产」的切分打包，计算 SHA512，写出 `manifest.json`，并**就地更新**该端口的 `assets.cmake` 与 `vcpkg.json` 的 `version-string`、`features`。
2. 提交，打 tag `lang-v<bundleVersion>`，在 GitHub release 上传归档与 `manifest.json`。
3. 执行一次干净的 `vcpkg install`，验证下载校验与安装布局。

指定 `--port` 时，脚本在改写 `assets.cmake` 前执行两项检查。

- bundleVersion 未变而归档内容或归档集合有变化时拒绝改写。release tag 由 bundleVersion 推导，沿用旧版本号会使端口指向不存在的 release。
- bundleVersion 已变，但某个归档在上一发布已用过的文件名下内容改变时拒绝改写。归档名由包 id 与规范化四段版本组成，同身份即同一文件名。vcpkg 按文件名缓存下载，已下载旧归档的消费方会遇到哈希不匹配，因此必须抬升该包的版本。

`assets.cmake`、`version-string` 与 `features` 是**生成物**，不手工编辑，与共享 overlay 中 `ffmpeg-builds` 的 `update-assets.ps1` 约定相同。它们入库但只有几十行文件名与 SHA512 文本，与 A28 所禁止入库的大体积资源性质不同，同仓存放使端口与对应的 release 由同一个提交固定。`scripts/check-release-assets.py` 离线比对这些副本是否一致，缺失的副本报告为跳过而不报告为通过。

### 4.3 打包验证：`--verify`

消费方实际获得的是归档，因此转换正确不等于发布正确：路径被改写、文件被 glob 遗漏、文件名无法存入 zip，这些错误在打包之前的检查中都发现不了。

`make-lang-release.py --verify <dir>` 把每个归档原样解包，与源目录**按内容**逐文件比较（不比较 stat，重写可以保持大小与时间不变），任一不符即拒绝打包。解包后的目录树保留在原处，测试因此运行在归档内容上。

归档成员的时间戳、`create_system` 与 `external_attr` 固定为同一取值，同一目录树在不同时区和不同操作系统上打出的归档字节相同，SHA512 也相同。

打包前脚本还做下列检查。拒绝 `--out` 包含任何源目录的参数组合，因为 `--out` 与 `--converted` 指向同一目录时会连源目录一并删除。按 `(id, 规范化版本)` 与 suite 拒绝重复包，重复包 id、同身份不同拼写与重复 suite 都在写归档前失败。计算依赖闭包，打包集合中任何声明的依赖不在集合内（包括被 `--exclude` 排除的包）就失败，端口 `features` 因此不会静默忽略依赖。脚本同时运行 `scripts/check-declarations.py`，检查失败即拒绝打包，`--skip-checks` 可跳过该检查。

## 5. vcpkg 端口拓扑

### 5.1 三个端口

本仓 overlay（`scripts/vcpkg-ports/`）提供三个端口，分属三种角色。

| 端口 | 类型 | 角色 |
| :-- | :-- | :-- |
| `synthrt-main` | 源码构建 | synthrt main 线，即 wolf 所依赖的贡献框架（`ContribCategory`、`PackageLoader`、`SingerCategory`）。`onnx` feature 提供 ONNX Runtime 与驱动 |
| `wolf-lang-packages` | 纯数据 | 从 wolf release 下载语言包，安装到安装前缀下的 `share/wolf/packages`，作为包搜索目录 |
| `cpp-pinyin2` | 源码构建 | cpp-pinyin 2.x 引擎，`pinyin` 解释器链接它。该端口的词典树同时是打包期 `wolf/g2p-pinyin` 的内容来源 |

清单 `scripts/vcpkg-manifest/vcpkg.json` 直接依赖 `cpp-pinyin2` 与 `synthrt-main`，其余依赖为 `blake3`、`luajit`、`qmsetup`、`re2`、`stdcorelib`、`stdcorelib-plugin`。`wolf-lang-packages` 只由 feature 引入。

### 5.2 overlay 顺序与作用域

wolf 与 synthrt 共用 `stdware/vcpkg-overlay`。该 overlay 不是子模块，`scripts/vcpkg-workspace.cmake` 按 `scripts/vcpkg-sources.json` 把 vcpkg 与各 overlay 检出到 `deps/`，依赖安装到 `deps/vcpkg/installed`。本仓 overlay 在其中排第一位，因此优先解析。

```json
"overlays": [
    { "name": "wolf-ports", "path": "vcpkg-ports", "ports": "." },
    { "repository": "../../stdware/vcpkg-overlay.git", "ref": "main" }
]
```

**作用域（A29）**：本仓 overlay 只承载 wolf 自身使用的端口。`synthrt-main` 只服务 wolf，`wolf-lang-packages` 的 `assets.cmake` 每次发布重新生成，端口与 release 同仓才能在一个提交内同步。供 lite 使用的 `wolf` 端口不在本文范围，按该作用域原则由 lite 仓库自行提供。

共享 overlay 中**已有**一个 `synthrt` 端口，它钉在 refactor 线，lite 使用该端口。wolf 需要 main 线的新框架，两条线的包集不同，不能共用端口，因此本仓提供 `synthrt-main`，与共享 overlay 的 `synthrt` 并存。**不复用 `synthrt` 这一名称**：本仓 overlay 排在前面，同名端口会静默遮蔽共享 overlay 中的端口，这种遮蔽在清单中不可见。

共享 overlay 的修订跟随分支 `main`，因此 wolf 与 synthrt 总是取到同一修订，不需要人工对齐子模块指针。修订不一致会在配置期失败：`stdcorelib-plugin` 有两个修订的版本字符串同为 `0.1.0.0#1` 却拉取不同的上游 ref，CMake 辅助函数的名字也不同。

### 5.3 `synthrt-main` 端口

- `vcpkg_from_git(URL https://github.com/diffscope/synthrt.git)` 按提交固定，`HEAD_REF main`，按提交获取因此无需归档哈希。
- `vcpkg.json` 的 `version-string` 为 `0.2.0.0`，`port-version` 为 `11`。端口不带补丁。
- 依赖 `qmsetup`、`stduuid`、`stdcorelib`、`stdcorelib-plugin`、`blake3`、`sparsepp`、`bit7z`。
- **dsinfer 始终构建**：端口显式传 `SYNTHRT_BUILD_DSINFER=ON`，因此基础安装就提供 dsinfer 本体，`onnx` feature 另提供 ONNX Runtime 与驱动。
- **`DSINFER_ENABLE_CUDA=OFF`**（上游缺省为 ON），`DSINFER_ENABLE_DIRECTML` 只在 Windows 上为 ON，其他平台跑 CPU provider。
- **可选 feature `onnx`**：依赖 `onnxruntime-builds`。该端口不放置任何 ONNX Runtime 文件，synthrt 自己 `find_package(onnxruntime-builds)`，而该依赖已被 feature 装进同一棵树，头文件在搜索路径上。不构建模型后端时无需启用本 feature，也就无需下载该载荷。
- 端口对 `synthrt` 与 `synthrt-dsinfer` 各执行一次 config fixup 并保留父目录，消费方 `find_package(synthrt-dsinfer CONFIG)` 即得到 `synthrt::dsinfer`。驱动不是链接目标，dsinfer 包把它导出为导入目标 `synthrt::onnxdriver`，宿主把 `<前缀>/lib/synthrt-dsinfer/plugins/inferencedrivers` 交给驱动工厂。

### 5.4 `wolf-lang-packages` 端口与默认值

该端口沿用共享 overlay 中 `ffmpeg-builds` 的既有结构（`assets.cmake`、`portfile.cmake`、`<port>-config.cmake.in`、`usage` 与生成脚本），不引入新模式。

- `vcpkg.json` 的 `version-string` 等于 bundleVersion，当前为 `1.0.0.1`，`port-version` 为 `1`。该端口不编译源码，`supports` 为 `!uwp`，portfile 启用 `VCPKG_POLICY_EMPTY_PACKAGE`。
- **feature 与套件一一对应**：`cmn`、`deu`、`eng`、`fil`、`fra`、`ita`、`jpn`、`kor`、`por`、`rus`、`spa`、`yue`、`zxx` 十三个语言，另加两个后端 `multi` 与 `pinyin`。依赖后端的语言 feature 声明对本端口的自依赖，写法与 `ffmpeg-builds` 的 feature 互依相同：`cmn` 与 `yue` 依赖 `pinyin`，`deu`、`eng`、`fil`、`fra`、`ita`、`kor`、`por`、`rus`、`spa` 依赖 `multi`，`jpn` 与 `zxx` 无依赖。`features` 块由发布脚本按所打的包生成，依赖取自该包 `desc.json` 的 `dependencies`，已有 feature 的描述保留，因此 `features` 与 `assets.cmake` 的 `WOLF_LANG_PACKAGES_SUITES` 始终一致。
- **`default-features` 为 `cmn`、`jpn`、`yue`、`zxx`**，经依赖附带 `pinyin`，**不含 `multi`**。缺省安装因此是 `cmn`、`jpn`、`yue`、`zxx` 四个语言包加 `pinyin` 后端，模型后端 `g2p-multi` 及其依赖它的九个语言都不下载。该列表由人工维护，发布脚本只从中删除已不存在的 feature。
- `assets.cmake`（每个套件的归档文件名、SHA512 与解包目录）是生成物，由发布脚本在写出 `manifest.json` 的同一次运行中依据同一组包记录生成。
- portfile 由 bundleVersion 推导 release tag `lang-v<bundleVersion>`，对每个选中的 feature 以 `vcpkg_download_distfile` 从该 tag 下载归档并校验 SHA512，解包后复制到 `${CURRENT_PACKAGES_DIR}/share/wolf/packages/<pkgdir>/`。子路径只在 portfile 的 `WOLF_LANG_PACKAGES_SUBDIR` 中写一次，config 模板经 `configure_file` 使用同一值。
- portfile 直接写出 copyright 文件，内容为已安装套件列表，以及已安装包中所有 `License.txt`、`LICENSE`、`COPYING` 文件的全文。走 `vcpkg_install_copyright` 不行，它要求固定文件列表，而适用许可取决于所选 feature，多个包也因上游未提供而没有许可文件。
- **config 包**在 `find_package(wolf-lang-packages CONFIG)` 之后提供 `WOLF_LANG_PACKAGES_DIR`（包搜索根目录，可直接传给 `SynthUnit::setPackagePaths`）、`WOLF_LANG_PACKAGES_INSTALLED`（本次实际安装的套件列表）、`WOLF_LANG_PACKAGES_BUNDLE_VERSION`（端口对应的 bundleVersion）与 `WOLF_LANG_PACKAGES_FOUND`（恒为 `TRUE`）。纯数据目录不含头文件与库，不在 `find_path` 的搜索范围内，且 vcpkg 工具链的 installed-dir 变量名在不同版本间有 `VCPKG_INSTALLED_DIR` 与 `_VCPKG_INSTALLED_DIR` 之分，config 包因此以自身文件位置推导目录。

### 5.5 `cpp-pinyin2` 端口

这是**新增端口而非版本升级**。2.x 改掉了全部公开实体（C ABI 为 `cppp2_*`，包与目标名为 `cpp-pinyin2`），升级会让每个 `find_package(cpp-pinyin)` 的消费方失效。两个端口并存安装，1.x 那个留在共享 overlay 中不动。

- `vcpkg_from_github(REPO wolfgitpr/cpp-pinyin)` 按提交固定，`HEAD_REF v2`，因为上游尚无 `v2.0.0` tag。分支名不能作 ref，否则端口构建的内容会静默改变。
- `vcpkg.json` 的 `version` 为 `2.0.0`，`port-version` 为 `1`。
- 词典树随端口安装到 `share/cpp-pinyin2/dict`，在**打包期**由转换脚本读取一次（A30）。运行期不读该目录：词典是 `wolf/g2p-pinyin` 包的内容，由 `configuration.dictRoot` 相对模块声明目录定位。
- 许可证分两半，代码 Apache-2.0、词典 CC BY-SA，portfile 因此安装 `LICENSE` 与 `THIRD_PARTY_NOTICES.md` 两份。

## 6. 构建与 CI 覆盖

### 6.1 清单 feature 与 CMake 接线

清单定义五个 feature：

- `onnx`：引入 `synthrt-main[onnx]`，构建需要 dsinfer 与 ONNX Runtime 驱动的模型后端变体。
- `lang-packages`：引入 `wolf-lang-packages` 且不指定 feature，因此安装端口的缺省 feature，即 `cmn`、`jpn`、`yue`、`zxx` 与依赖附带的 `pinyin`。
- `multi`：引入 `wolf-lang-packages[multi]`，安装共享多语言 G2P 模型后端。依赖不关闭缺省 feature，因此同时带入端口的缺省包。
- `eng`：引入 `wolf-lang-packages[eng]`，安装英语语言包。端口的 `eng` 依赖 `multi`，因此同时带入多语言模型后端与端口的缺省包。
- `tests`：引入 `boost-test`。

不启用 `lang-packages`、`multi` 与 `eng` 的常规构建**不下载任何包数据**。根 `CMakeLists.txt` 定义缓存变量 `WOLF_LANG_PACKAGES_SOURCE`（缺省为空）：该变量为空时执行 `find_package(wolf-lang-packages CONFIG QUIET)`，找到时以其 `WOLF_LANG_PACKAGES_DIR` 为值。两者皆无时**配置不失败**，只输出提示，依赖数据的测试将跳过。把它指向一份本机解包副本时，不查找 config 包，也不经过端口，离线环境无需网络。

另有两个同形的缓存变量：`WOLF_TEST_FIXTURES_SOURCE` 指向 `scripts/make-test-fixtures.py` 的生成目录，`WOLF_VOICEBANK_FIXTURE_SOURCE` 指向 `scripts/make-voicebank-fixture.py` 生成的歌手包形状夹具。两类生成物都不入库，构建也不生成它们。

### 6.2 测试装配与跳过

`src/tests/auto/CMakeLists.txt` 给六个用例设了 `SKIP_RETURN_CODE 77`：`test_LinguistSession_ConvertedPackages`、`test_LinguistSession_HostFlow`、`test_LinguistContrib_Identity`、`test_LinguistContrib_Load`、`test_LinguistContrib_Runtime`、`test_LinguistSession`。上面三个数据变量经测试属性 `ENVIRONMENT` 传入。

数据缺失时这些用例以 77 退出，ctest 记为跳过，**整次运行的退出码仍是 0**。只看退出码会把没跑的用例当成通过，须看 ctest 末尾列出的跳过项。

### 6.3 CI

`.github/workflows/ci.yml` 在两个平台构建。Linux（ubuntu-24.04，`x64-linux`）启用 `onnx`、`tests`、`lang-packages`、`multi` 与 `eng`，Windows（windows-2022，`x64-windows`）启用 `onnx` 与 `tests`。

Linux 侧启用 `lang-packages`、`multi` 与 `eng`，因此它实际检验端口钉住的发布版，覆盖 `test_LinguistSession_ConvertedPackages`，并安装钉住声库快照所需的全部语言包。需要歌手包夹具的用例仍然跳过，因为该 workflow 不生成歌手包夹具。

步骤依次为：按 `scripts/vcpkg-sources.json` 检出 vcpkg 与 overlay 并安装依赖（`stdware/dev-scripts` 的 `vcpkg-workspace` action）、生成夹具包、配置并传入 `WOLF_TEST_FIXTURES_SOURCE`、构建、运行 lint 单元测试（`python3 -m unittest discover -s scripts`）、对随仓发布的 `wolf-lang-zxx` 与钉住的声库快照运行 `check-declarations.py`、运行 `check-release-assets.py`、运行 CTest、安装 wolf 并针对安装包构建与运行 `.github/consumer`。

其中一步只在 Linux 执行：对安装树里的发布跑 `check-declarations.py`。依赖目标区间规则只在快照与它所点名的包同时给出时才检查，依赖目标缺席时该检查跳过而不报错。

### 6.4 wolf 的安装内容

`cmake --install` 安装一个库与七个插件目标，每个插件各带 `plugin.json`，按类别分目录：

```
lib/libsynthrt-wolf.so                                            # 注册 linguist 类别
lib/synthrt-wolf/plugins/linguistproviders/wolflinguist/
lib/synthrt-wolf/plugins/inferenceinterpreters/{chain,onset,s2p}/
lib/synthrt-wolf/plugins/inferenceinterpreters/pinyin/
lib/synthrt-wolf/plugins/inferenceinterpreters/lua/
lib/synthrt-wolf/plugins/inferenceinterpreters/multig2p/
```

仅用于测试的桩（`src/tests/auto/plugins/stubinference` 与 `stubsinger`）是测试程序中的静态插件，不进入安装树。

| 插件 | wolf 之外的依赖 | 缺失后果 |
| :-- | :-- | :-- |
| `chain`、`onset`、`s2p` | 无 | —— |
| `pinyin` | `libcpp-pinyin2` | 插件无法加载，`algo-pinyin` 无提供者，`wolf/g2p-pinyin` 在 Probe 阶段失败，`cmn` 与 `yue` 均不可用 |
| `lua` | `libluajit` | `lua` 变体无提供者。当前无生产资源使用该变体，实际无影响 |
| `multig2p` | `libsynthrt-dsinfer`（随 `synthrt-main` 安装）与运行期的 ONNX 驱动 | `multig2p-onnx` 无提供者，依赖模型后端的语言包均不可用 |
| `libsynthrt-wolf` | `re2`、`blake3` | wolf 本身无法加载 |

`lua` 按 LuaJIT 是否存在条件构建（A40），最小构建与完整构建的差别就是该插件目录与 `test_LuaInterpreters`、`test_LuaSandbox` 两个用例。资源缺失报告找不到 Package，提供者缺失报告 `FeatureNotSupported`，两者现象相同，只能靠诊断文案区分。

## 7. 指针

- 层栈、跨层硬约束与校验矩阵：见 [LinguistArchitecture.md](LinguistArchitecture.md) 的「层栈」。
- 语言身份、组合契约与 lint 判据：见 [LinguistDomainContract.md](LinguistDomainContract.md) 的「语言域身份」。
- 三份推理契约：见 [LinguistInferenceContract.md](LinguistInferenceContract.md) 的「共同模型」。
- 变体名、`configuration` 公约与资源布局：见 [LinguistVariants.md](LinguistVariants.md) 的「收录变体清单」。
- 运行期装配、失败语义与插件路径：见 [LinguistRuntime.md](LinguistRuntime.md) 的「插件安装布局」。
- 决策台账：见 [LinguistDecisions.md](LinguistDecisions.md) 的「A 系列：现行架构决策」。
- 现状、验证基线与未决项：见 [Status.md](Status.md) 的「未决项」。
- 构建入口与 feature 用法：见 [README.zh_CN.md](README.zh_CN.md) 的「清单 feature」。
- 上位规范：spec 2.4，原文在 synthrt 仓库的 `docs/ds-spec-2.4.md`，本仓库不保存副本。
