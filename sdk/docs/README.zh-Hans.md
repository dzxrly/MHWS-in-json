# SDK 使用说明

[日本語](README.ja.md) | [English](../README.md) | [繁體中文](README.zh-Hant.md) | 简体中文

仓库的 `sdk/` 目录是读取游戏文件的离线 SDK。`python -m sdk` 打开它的[菜单界面](#菜单界面tui)；各项功能也可以在项目根目录用 `python -m` 单独运行。安装脚本 `sdk/setup_env.ps1` 和依赖清单 `sdk/requirements.txt` 由所有功能共用：

| 功能 | 用途 | 需要的外部文件 |
|---|---|---|
| `sdk.enemy_logic_exporter` | 从 dump 出的游戏 EXE、IL2CPP 元数据和资源导出中提取怪物行动逻辑，生成网页使用的行动图 JSON | dump 出的 EXE、IL2CPP 元数据、`MHWA_OBT-in-json` 资源；部分命令还需要 Ghidra |
| `sdk.skill_effect_exporter` | 找出原生代码中使用每个技能的函数，按技能等级求值，生成技能效果链路 JSON（`SkillDetails.xlsx` 的数据来源） | dump 出的 EXE、IL2CPP 元数据、`MHWA_OBT-in-json` 资源 |
| `sdk.action_map_exporter` | 生成 `WeaponActionValues.xlsx` 使用的武器动作与精确碰撞 requestSet 映射 | dump 出的 EXE、IL2CPP 元数据、转换后的 MOTBANK/MOTLIST/PFB/RCOL/USER JSON |

三项功能读取的都是从内存 dump 出的游戏 EXE（例如 `MonsterHunterWilds_dump.exe`），生成 REFramework 的 `il2cpp_dump.json` 之前本来就会得到它；不使用原版 `MonsterHunterWilds.exe`。这两个文件都由使用者提供，仓库和 Release 都不保存副本，SDK 也不猜测路径：用 `-e/--exe`、`-i/--il2cpp` 指定，或设环境变量 `MHWS_EXE`、`MHWS_IL2CPP`。SDK 按原生规则核对输入文件，读取时无需额外提供构建号或文件摘要。游戏更新后，代码或数据对不上的地方会直接报错（符号无法定位、原生字节不一致等），按“[游戏更新后](#游戏更新后)”处理。

只想重新生成网页或表格、不改动提取结果时，不需要 SDK：构建器只读取仓库中已提交的 JSON（见“[只构建网页](#只构建网页)”）。

## 通用参数

| 参数 | 说明 |
|---|---|
| `-e`, `--exe` | dump 出的游戏 EXE；未设环境变量 `MHWS_EXE` 时必须指定 |
| `-i`, `--il2cpp` | REFramework 导出的 `il2cpp_dump.json`；未设环境变量 `MHWS_IL2CPP` 时必须指定 |
| `-n`, `--natives` | 解包 JSON 的 `natives` 目录，默认 `MHWA_OBT-in-json/natives` |
| `-o`, `--output` | 输出位置 |
| `-m`, `--models` | 研究模型目录（`sdk.enemy_logic_exporter`） |
| `-w`, `--work-dir` | 研究缓存目录，写在子命令前（`sdk.enemy_logic_exporter`） |

## 搭建环境（Windows）

1. 安装 Python 3.13（勾选 `py` 启动器）与 Git，克隆仓库。
2. 在项目根目录运行安装脚本。它在 `.tmp/sdk-venv` 建虚拟环境，安装 `sdk/requirements.txt` 中固定版本的依赖（Capstone 5.0.9、iced-x86、ijson、mmh3、PyGhidra 3.2.0、questionary、rich），最后运行环境检查。已有环境重跑此脚本即可升级：

   ```powershell
   powershell -ExecutionPolicy Bypass -File sdk/setup_env.ps1 -Exe <dump 出的 EXE> -Il2cpp <il2cpp_dump.json>
   ```

3. 按检查结果补齐缺失项，然后再检查一次：

   ```powershell
   .tmp/sdk-venv/Scripts/python.exe -B -m sdk.enemy_logic_exporter check-env -e <dump 出的 EXE> -i <il2cpp_dump.json>
   ```

| 检查项 | 怎样补齐 |
|---|---|
| dump 出的 EXE | 从运行中的游戏 dump 出的 EXE（如 `MonsterHunterWilds_dump.exe`）；用 `-e` 指定或设环境变量 `MHWS_EXE` |
| IL2CPP dump | REFramework 对同一游戏导出的 `il2cpp_dump.json`；用 `-i` 指定或设环境变量 `MHWS_IL2CPP` |
| 资源导出 | 随仓库检出的 `MHWA_OBT-in-json/natives`，或用 `-n` 指定 |
| 资源换行 | 资源文件必须保持导出时的 LF 字节。检查失败时，从同版原始导出仅恢复 `MHWA_OBT-in-json` 中受影响的文件 |
| 研究缓存 `--index`、`--helpers`、`--inventory`、`--requests` | 从已有机器复制整个 `.tmp/enemy-logic-exporter`，或按“[游戏更新后](#游戏更新后)”重新生成（需要 Ghidra） |
| 工作目录 | 默认 `.tmp/enemy-logic-exporter`；可用 `-w` 或环境变量 `MHWS_SDK_WORK_DIR` 修改，但必须位于项目 `.tmp` 内。缓存放在其他磁盘时，用目录联接把 `.tmp` 指过去 |
| `GHIDRA_INSTALL_DIR`、`JAVA_HOME` | 只有 `decompile`、`analyze` 需要：安装 Ghidra 12.0.4 及其支持的 JDK 后设置这两个环境变量 |

以下示例中的 `python` 指上面虚拟环境中的解释器；所有命令都在项目根目录运行，并已设置 `MHWS_EXE`、`MHWS_IL2CPP`（否则加上 `-e`、`-i`）。查看任一命令的完整参数：`python -m sdk.<工具> <命令> --help`。

## 菜单界面（TUI）

`python -m sdk` 打开 SDK 菜单，用方向键和回车选择操作。菜单显示并运行提取、环境检查、发布 JSON 模型和武器动作映射所用的 SDK 命令。需要重建 `SkillDetails.xlsx`、生成网站 JSON 或运行仓库集成测试时，选择相应菜单项查看命令，再从项目根目录单独执行。菜单启动时读取 `MHWS_EXE`、`MHWS_IL2CPP`；未设置时先询问 dump 出的 EXE 与 IL2CPP dump 的路径，“设置 EXE 与 il2cpp 路径”可在本次会话中修改。发布前会先确认，避免误覆盖已提交的模型。耗时的步骤（技能提取、`extract-all`、`player-view`、`publish`）会显示进度条，给出已完成数量、用时与预计剩余时间，菜单和命令行中都会显示（`sdk/progress.py`）。安装脚本会把项目根目录登记到虚拟环境中（`mhws_sdk.pth`），因此菜单可以在任意目录启动；此前建好的环境需要重新运行一次安装脚本。

```powershell
.tmp/sdk-venv/Scripts/python.exe -m sdk
```

## 武器动作映射 SDK（`sdk.action_map_exporter`）

```powershell
python -B -m sdk.action_map_exporter extract
python -B -m sdk.action_map_exporter extract -e <dump 出的 EXE> -i <il2cpp_dump.json> -n MHWA_OBT-in-json/natives -o .tmp/action-map/ActionMap.json
```

默认且唯一的输出为 `MHWA_OBT-in-json/ActionMap.json`，无须额外分析文件。先从原始资源重新导出转换后的 JSON，再沿用本入口搭配同版 dump 运行。用于重建映射的新版 OBT MOTLIST JSON 需重新由原始动画导出，一份动画资源对应一份同名 JSON，包含类别及覆盖掩码、空覆盖片段、轨道过滤位与投射物触发键；旧数据缺失的条件不能视作零。SDK 直接读取转换后的静态 JSON，不再需要 PAK、Release list、原始 PFB/MOTBANK、REE-Lib 或 .NET。它检查自身必需的资源及引用闭包，无关 PFB 转换失败不会阻断生成；必需文件（包括引用的子 PFB）缺失、闭包内身份有歧义或原生规则发生变化时明确失败，保留原输出。闭包之外的无关 PFB 存在重复版本时，不阻断生成。

每次生成只流式读取一次 IL2CPP JSON，原生规则校验和动作方法选择共用这份索引；只保留方法索引和规则所需的类型记录。

ActionMap 按 scope、RCOL 路径、requestSet ID、key hash 和源序号这五个精确字段匹配碰撞 requestSet。工作簿构建器与网站直接读取这份静态映射，按不同判定路径呈现适用条件与帧区间，区分投射物触发帧与命中帧，以 `_Attack` 作为源动作值，并明确标出未知条件。v2 映射保留动作条件、父子弹体路径、共享判定、证据级别、未解析项及原生证据，弱词法匹配不发布为动作。弹体 PFB 路径取自 `_ShellPrefab["via.Prefab"]["Path"]`，延迟子弹关联允许 `_DelayTime = 0`（即使未找到发射动作，也在同作用域内校验子引用）。龙杭（`PILE`）仅从直接发射继续追踪：父弹命中敌人后附着，再于附着结束时爆炸，附着时限可提前结束。未解析项继续保留。目标路径已存在旧输出时，运行现有命令会自动报告关系差异、有效新增、移除及未解析项变化。写出前按方法身份、规范化指令、引用表和元数据执行原生校验，校验失败时保留旧输出文件。资源结构、元数据布局或已审核原生规则变化时，维护者需复核并更新对应规则。游戏更新后，先复制新版 JSON，再用同构建 dump 按上述命令重建 ActionMap，重新提取技能与怪物 JSON，最后构建表格和网站。Schema 位于 `sdk/action_map_exporter/data`，生成端测试位于 `tests/sdk/action_map`，`src` 独立校验 JSON。维护规则见 [AGENTS.md](../action_map_exporter/AGENTS.md)。

## 怪物行动逻辑 SDK（`sdk.enemy_logic_exporter`）

SDK 只读取游戏文件，不运行游戏、不注入。它从 EXE 的 x64 指令中还原每张行为表的控制流，再结合资源参数和 IL2CPP 元数据，把判断条件、动作和继续位置写成 JSON。完整研究模型保存在 `.tmp/enemy-logic-exporter`，用 `publish` 精简后写入 `src/processed_data/enemy_battle_logic/models`，网页由这些模型生成。

函数地址取自 `sdk/enemy_logic_exporter/data/profile.json`，由 `resolve-symbols` 按当前 dump 出的 EXE 与 IL2CPP dump 重新生成。

### 只构建网页

不需要 SDK 依赖和游戏文件：

```powershell
python -m src.site_data                                         # 正式数据，全部 5 个怪物
python -m src.site_data --enemy-models <目录> --preview --output .tmp/site-preview   # 部分怪物，如刚提取的模型
python -m src.site_data --enemy-template <模型.json> --output .tmp/site-preview      # 单个怪物
$env:MHWS_SITE_DATA = (Resolve-Path .tmp/site-preview)        # 网站改为显示预览数据
npm --prefix web run dev                                       # 在 http://localhost:5173 浏览
```

不带 `--output` 时，网站导出器重写已提交的 `src/site_data/data/`。各语言的怪物文本写入 `<语言前缀>/enemy_battle_logic/`，体积较大的图数据在 `enemy_battle_logic/<enemyId>/` 中共用。运行 `publish` 并重新生成网站数据后，一并提交正式产物。预览数据写入单独目录。网站命令见[网站](../../docs/README.zh-Hans.md#网站)。

### 修改代码后重新提取

`-e`、`-i` 和研究缓存参数省略时使用默认位置。全量提取约 15 分钟。

```powershell
$w = '.tmp/enemy-logic-exporter/fix'
python -B -m sdk.enemy_logic_exporter extract --enemy EM0027_00_0 -o "$w/one"   # 试跑一只怪物
python -B -m sdk.enemy_logic_exporter extract-all -o "$w/s1"                     # 全部 5 只
python -B -m sdk.enemy_logic_exporter player-view -m "$w/s1" -o "$w/s1p"         # 生成玩家视图
python -B -m sdk.enemy_logic_exporter census -m "$w/s1p"                         # 含未知部分的条件，按命令与原因分组
python -B -m sdk.enemy_logic_exporter uncertainty -m "$w/s1p"                    # 玩家战斗树中输入都已知后仍无法判定的条件
python -B -m sdk.enemy_logic_exporter publish -m "$w/s1p"                        # 写入网页模型目录
python -B -m src.site_data                                                       # 网站 JSON，提交 src/site_data/data
python -B -m unittest discover -s tests/sdk -t .
```

每次改动前后都比较 `census` 的 `unknownConditions` 和 `uncertainty` 的 `total.uncertain`。`player-view` 只接受 `.tmp` 中的完整模型，不接受已发布的精简模型。

组合条件按原生顺序短路。玩家视图会应用已核实的变量更新和资源上下限，并重新判断依赖这些变量的后续条件；动作或未完整核实的副作用之后，普通状态输入仍需重新确认。

原生代码按行为表私有参数中保存的前次区间重定向随机值时，模型沿所选路径更新该区间，并在动作后保留。模型只展开有证据的历史情况，其他历史继续显示未知；构造初值不代表每次进入表时的值。此类选择不能按每次独立抽样解释。

只有独立的原生追踪证明该恢复位置直接到达真实返回，且不读取或泄漏私有参数时，才省去历史分派。证明保留在完整研究模型的 `historyGateElisions` 中；仅凭已枚举历史得到相同结果，不能删除未知兜底。

对于已核实的多组独立区间，在原生代码实际读取各组的位置分别展开，不在表入口枚举全部组合。已核实的布尔命令若带有状态写入，会在实际发生写入的返回分支上先更新状态，再继续判断。

私有参数的类型化查找与随机区间发现分别核实：前者依据本导出类型的 setup、分配、构造及字典插入链，同时支持经过严格核对的显式构造器和构造器内联形式，只提供对象身份，不设置入表默认值。已审核的全域区间公式保留 Int32 有符号历史、uint32 取余和严格开区间比较。多阈值共用同一次抽样；独立区间分别保存历史，跨动作也不互相覆盖。历史写入后的原生检查仍从真实位置执行。只有全部读取被覆盖、Param 指针未逃逸、写入为已证明常量且各重映射路径后继一致时才接入；其余读取继续保留边界。页面只执行 JSON 声明的运算。

`cRequestActionDesireRecover` 记录原始请求来源与受网络归属限制的请求约定，同时保留最终动作 ID、缓存和转换副作用未知的边界。三项已核实尾部写入只在该边界正常返回后应用。资源中的恢复类型标签不决定当前原生实现的模式。

空间条件保留具体查询方式。玩家输入描述相关射线命中、筛选后的体素结果，或计时器派生的剩余百分比；离线页面不查询游戏实时地图，也不推进游戏计时器。尚未查明名称的命中分类保留内部数值。

已核实的侧向目标和障碍攀爬目标命令保留原生前提、目标写入顺序与向量公式。引用缺失引发的异常路径单独保留边界，与普通返回假区分。目标写入后，当前选招快照失效；页面记录公式，不计算游戏坐标或导航结果。各怪物不同的角度换算保留在各自配方中。

共通投掷目标实现也用于已核对的辟兽参数布局，保留两次独立 Nullable 位置查询、按数组顺序选择首个合格对象、Character setter 的不写入前提，以及其后仍未完整恢复的检测器与持有请求。辟兽墙面目标命令保留 void 返回、独占点申请、备用墙面状态，以及早于最终目标 setter 的方向写入；未闭合的候选集合、管理器副作用和几何计算仍明确保留。这些边界仅在正常返回后继续。两种专用抓取检查保留不同条件；毒怪鸟在命令主体正常返回的真假两侧更新捕获标志，外层 guard 失败时不写。

同版 `cCheckUnfairRoutineActive` 仅在自身返回真时写入 `Unfair.IsActiveUnfairRoutine`，不读取已有状态，禁用标志优先于资格判断。正常资格链检查仅指当前基础动作绳索悬挂或摆荡的 `TARZAN_ATTACH`、两次导航查询及特殊区域（`ST103` 17 区与 `ST106` 4 区）。地形分支中，首查失配为真；首查命中时检查非 `ANIMAL` 类别的首节点 `AI_MAP_ANIMAL_ONLY`（10）、所有类别的首结果 `RW_ATTR.PQS_HILL_AND_EM_NAVI_NG`（7），或二查命中 `AI_MAP_ANIMAL_TRAIL`（27），二查失败时继续。条件保留逐项场景输入，缺少输入时保留真假两支，缺失 `Transform` 引用保留明确的异常边界。

较大的完整研究模型会紧凑写出以保留全部逻辑；紧凑后仍超过 25 MiB 时会报错，要求去重或分片。

尚未证实上游调度的局部表入口单独保留，不推断调度关系。

### 运行诊断日志

怪物 SDK 的每次命令在参数解析成功后，将本次日志写入 `<work-dir>/logs/<命令>-<UTC时间>-<进程号>-<运行标识>.jsonl`，终端打印绝对路径。默认工作目录为 `.tmp/enemy-logic-exporter`；`--work-dir` 放在子命令前，也可用 `MHWS_SDK_WORK_DIR` 设置。提取日志记录当前表／原生方法、人工策略的声明与匹配状态、请求和实际启用能力及未知汇总；异常保留 traceback 和原有失败含义。已有未知可继续存在于成功导出的模型中。日志无法创建或写入时仅打印警告，不改变原命令的执行结果；此时日志可能缺失或不完整。

各怪物模块保留已审核的 `LOCAL_HISTORY_TABLES` / `FORMULA_HISTORY_TABLES` UUID 策略。更新遇到问题时，按本次日志定位具体失败项，并沿资源导入闭包、元数据方法身份与原生指令反查；常规更新在本地完成，LLM 不作为前置。步骤见 [table UUID 与更新反查指南](../enemy_logic_exporter/AGENTS.md#table-uuid-人工策略运行日志与更新反查)。日志与研究原型留在 `.tmp`，不进入正式模型数据。

### 游戏更新后

需要新的 dump 出的 EXE、对应的 IL2CPP dump、重新导出的资源，以及 Ghidra。常规更新在本地完成，LLM 不作为前置。

日常更新先运行 `check-env`，用 `resolve-symbols` 将新 profile 写到临时路径，再运行不带 `--apply` 的 `migrate-evidence` 预览，把仅发生地址移动且整函数规范化代码、长度与被调方身份均未变的标准证据与真正需要复核的项分开。证据迁移器只有在上述条件唯一匹配后，才更新标准方法行及其已有的 `nativeBytes`、`bytes`，并保留原证据行长度。`nativeBytesRefreshed`、`bytesRefreshed` 分别统计两字段的拟刷新数量，报告模式也计数；`applied` 表示是否指定了 `--apply`。辅助指令片段、常量地址、类型槽和 Python 字面方法范围列在 `unsupportedDependencies` 中，`coverage` 给出覆盖范围与数量；这些依赖不会被自动重定位。`review` 为空只涉及标准方法行，不代表全部配方证明已迁移。请先复核未自动迁移的值和变化——正式提取会核对字段、枚举、类型和常量，不能盲目使用 `--apply` 或覆盖本地基线。新增配方后，应趁对应旧 EXE 仍可读取时刷新当前 profile 的证据摘要；新版本迁移无法补造缺失的旧摘要。

```powershell
python -B -m sdk.enemy_logic_exporter check-env
python -B -m sdk.enemy_logic_exporter resolve-symbols -o .tmp/enemy-logic-exporter/new-profile.json   # 报告移动、变化的符号（输出到临时路径）
python -B -m sdk.enemy_logic_exporter migrate-evidence --profile .tmp/enemy-logic-exporter/new-profile.json           # 先预览，区分未变标准证据与待复核项
python -B -m sdk.enemy_logic_exporter migrate-evidence --profile .tmp/enemy-logic-exporter/new-profile.json --apply   # 复核报告后再迁移代码未变的证据
Copy-Item .tmp/enemy-logic-exporter/new-profile.json sdk/enemy_logic_exporter/data/profile.json                       # 复核完成后再覆盖基线
python -B -m sdk.enemy_logic_exporter analyze -o .tmp/enemy-logic-exporter/full-run/result --cache-dir .tmp/enemy-logic-exporter/full-run/native
python -B -m sdk.enemy_logic_exporter requests --index .tmp/enemy-logic-exporter/full-run/native/index.json --inventory .tmp/enemy-logic-exporter/full-run/result/inventory.json -o .tmp/enemy-logic-exporter/full-run/result/action-requests.json
python -B -m sdk.enemy_logic_exporter recover --index .tmp/enemy-logic-exporter/full-run/native/index.json --helpers .tmp/enemy-logic-exporter/per-monster/helpers/index.json --inventory .tmp/enemy-logic-exporter/full-run/result/inventory.json --requests .tmp/enemy-logic-exporter/full-run/result/action-requests.json
python -B -m sdk.enemy_logic_exporter scheduler-slots
python -B -m sdk.enemy_logic_exporter roster --write
python -B -m sdk.enemy_logic_exporter new-monster --enemy <新怪物ID>          # 名单新增的每只怪物
```

同一方法具有多种证据范围时，profile 在 `rowVariants` 中分别保存各个旧范围。迁移按旧地址和行长度选择；未登记的范围需要对应旧 EXE 和人工复核，不依据新字节串补造旧授权。

PE 文件的节名可以随 dump 改变。常量读取按线程局部存储、加载配置和延迟导入目录共同所属的段定位，其他可写运行时数据仍保持未知。没有展开信息的短函数用有界控制流恢复结束位置；遇到未闭合的间接跳转或解码失败时保留保守范围。摘要方案 3 始终保留显式证据范围；升级方案必须用旧 EXE、旧元数据和旧证据原件重新计算旧证明。

之后按“修改代码后重新提取”跑一遍。`migrate-evidence` 列出的待复核项、`unsupportedDependencies` 以及 `resolve-symbols` 报告的 `changed`、`review` 项必须逐条核对原生代码。重建后、执行 `publish` 前，可运行新增的可选命令对比上一版已发布模型（或上版完整玩家模型目录），定位具体怪物及未知类别、玩家树及动作变化（原 `census` 用法保持兼容）：

```powershell
python -B -m sdk.enemy_logic_exporter census --models <本次完整 player-view 模型目录> --baseline src/processed_data/enemy_battle_logic/models
```

同一后台身份下无法逐条匹配时仅比较计数，不要只看总数。游戏语义发生变化时，仍需根据核实后的证据更新相应规则，未知逻辑不会自动破解。详细的核对顺序见 [SDK 维护说明](../enemy_logic_exporter/AGENTS.md)。

### 命令一览

| 命令 | 作用 | 需要 |
|---|---|---|
| `check-env` | 检查依赖、游戏文件、研究缓存和 Ghidra 设置 | — |
| `extract` / `extract-all` | 提取一只或全部怪物的完整研究模型 | EXE、dump、资源、研究缓存 |
| `player-view` | 为完整模型生成玩家视图（网页使用的条件与输入） | 完整模型 |
| `census` | 统计含未知部分的条件，按命令和原因分组；可选 `--baseline` 对比上一版已发布或完整 `player-view` 模型 | 完整模型（可选基线模型） |
| `uncertainty` | 统计玩家战斗树中无法判定的条件 | 带玩家视图的完整模型 |
| `publish` | 删除研究字段、共享重复值，写入 `src/processed_data/enemy_battle_logic/models` | 带玩家视图的完整模型 |
| `resolve-symbols` | 按当前 EXE 重新生成符号地址 profile（默认写入 `data/profile.json`） | EXE、dump |
| `migrate-evidence` | 默认仅预览（加 `--apply` 才写入）：迁移代码未变的标准方法证据并刷新字节，报告待复核项及未覆盖依赖 | EXE、dump、新 profile |
| `scheduler-slots` | 恢复 AI 状态与中断请求的行为表槽 | EXE、dump |
| `roster` / `new-monster` | 更新大型怪物名单；为新怪物生成入口模块 | 资源 |
| `analyze` | 全量资源与原生证据分析，生成研究缓存 | EXE、dump、资源、Ghidra |
| `requests` / `recover` | 发现动作请求；逐怪物恢复参数与命令实现 | 研究缓存、EXE |
| `manifest` / `decompile` / `verify` / `index` | 新构建研究：定位方法、反编译、核对字节、建立原生索引 | EXE、dump（`decompile` 需要 Ghidra） |

### 常见问题

- **“资源发现后行为表发生变化”**：资源文件的字节与研究缓存不一致，通常是换行被 Git 改成了 CRLF。按上表“资源换行”一项处理。
- **“原生字节不匹配”/“Native evidence mismatch”或“辅助函数特征不唯一或失效”**：EXE 的代码与 profile、研究缓存所依据的不同——游戏已更新，或传入的是原版 EXE 而不是 dump 出的 EXE。先检查 `-e`；游戏已更新时按“游戏更新后”处理。
- **“the following arguments are required: -e/--exe”或“-i/--il2cpp”**：指定 dump 出的 EXE 和 IL2CPP dump，或设环境变量 `MHWS_EXE`、`MHWS_IL2CPP`。
- **“缺少研究缓存”**：`.tmp/enemy-logic-exporter` 中没有标准位置的缓存。运行 `check-env` 查看路径，复制或重新生成。
- **只能输出到 `.tmp`**：研究输出必须位于项目 `.tmp` 内，这是为了不把大型证据缓存提交到 Git。

## 技能效果 SDK（`sdk.skill_effect_exporter`）

本次选定技能函数的入口若跳到 dump 映像外的不可读代码，提取会在写出前失败。需要取得完整 dump；不能通过改映像基址或跳过入口来确定缺失行为。

导出内存 dump 前，停用会注册 Hook 的 autorun 脚本和 DLL 插件，再重启游戏，确保这些组件未在本次进程中加载。收起 REFramework 界面或停止采集回调不会撤销已有 Hook。三个 SDK 功能统一使用这份纯净 dump，提取时不需要第二份 EXE。

游戏没有“技能 → 效果数值”的数据表：SkillData 的四个数值槽没有名称，`PlayerSkillParam` 等参数文件里的字段也不带技能 ID，二者只在原生代码中连接。这个工具先扫描 EXE，找出以技能 ID 调用技能读取方法的全部函数；再在“只装备该技能、取某一等级”的情境下，按真实指令执行这些函数（布尔与枚举参数逐一枚举），记录返回值、运行时条件以及数值来自哪个 SkillData 槽位、参数文件字段或 EXE 常量。结果写入 `src/processed_data/skill_details/data/skill_links/`（`index.json` 加按技能类别拆分的分片），构建 PROCESSED_DATA 时据此生成 `SkillDetails.xlsx`。

```powershell
python -B -m sdk.skill_effect_exporter extract -e <dump 出的 EXE> -i <il2cpp_dump.json>   # 全部技能，约 30 分钟，写入正式位置
python -B -m sdk.skill_effect_exporter extract -s HunterSkill_019 -o .tmp/skill-effects/try.json   # 调试单个技能
python -B -m sdk.skill_effect_exporter extract --all-links -o .tmp/skill-effects/all   # 也求值技能模块跳过的函数（游戏更新后核对）
python -B -m sdk.skill_effect_exporter annotate                                    # 只把技能模块的数值含义、说明与 OVER_LIMIT 写进 index.json，不重新求值
python -B -m sdk.skill_effect_exporter new-skill -s HunterSkill_250                # 为技能表新增的技能生成空模块
python -m src.processed_data.skill_details                                         # 只重建 SkillDetails.xlsx
```

- `SkillDetails.xlsx` 的“技能效果”表每行是一个技能等级（`Lv.X`）的一个效果，列出游戏内的技能说明与等级说明，以及适用的武器、弹种或动作（“【武器】弹种”）。表中列出游戏参数值和原生等级分支直接返回的数值，优先采用技能自身的 `getSkill*` 取值函数，不采用组合多个来源的函数；只在未装备技能或叠加餐点效果时出现的数值不列出。每个技能在 `sdk/skill_effect_exporter/skills/hunterskill_<编号>.py` 有独立模块，写明它每个显示效果的数值含义（`MEANINGS`：名称、作用于、计算、条件、单位、依据，以及数值所随情形的名称）、已核实的说明（`NOTES`）以及逐技能超限声明（`OVER_LIMIT`）；`extract` 把它们写进 `index.json`，修改模块后用 `annotate` 单独更新。最后一列保留函数名。数值随情形（如连击的命中次数）变化时按情形分行；只有代码中找不到区分条件时才保留“a / b”。 “未列出”收录 OBT 原表缺失的技能编号。有原生链路的技能按探测等级 Lv.1–5 取值，正式等级上限未知。缺少已核实名称时，保留技能编号、原生方法名或字段名。`SkillDetails.xlsx` 与技能页另标出按原生代码确认的超限等级（仅有阈值时并未确定最高等级），当前 OBT 原表未提供解锁配置；未取得的超限数值显示“数值被隐藏”，不适用情形保留原空位，这与原表未收录技能的探测等级为独立概念。
- 表格不列出的函数地址、参数、运行时条件、数据来源、EXE 常量和未模拟的调用保留在链路 JSON 中。

- 依赖与上面的虚拟环境相同（Capstone）。
- 读取猎人装备武器类型（`HunterCharacter._HunterComp.Prepare.<WeaponBuilder>k__BackingField._EquippedWeaponType`）或弩弹种类（`app.WeaponGunDef.SHELL_TYPE`、`SHELL_PARAM_TYPE`，包括由调用返回或写入 `out` 参数的情况）的函数，按每种取值分别求值，链路 JSON 把取值记为参数“武器”“弹种”“弹药参数类型”。清单是 `sdk/skill_effect_exporter/config.py` 中的 `DIMENSIONS`。
- 有些 `cHunterSkill` 取值函数只返回等级或倍率，实际效果由调用它的函数决定，例如 `getSkillDodgeNoHitLv` 的调用方 `getDodgeNoHitTime` 给出各回避动作的无敌时间。读取的技能不超过 `MAX_ACCESSOR_SKILLS` 个的取值函数，其调用方也会求值，链路中的用法记为 `accessor`。
- 超过路径或指令上限的函数，会只保留仍能走到技能读取点的路径重新求值，其他调用按不透明调用处理；这些路径标记为 `focused`。“只追踪可能经过技能读取点的路径仍超限”表示技能可能在此处（该武器或弹种下）起作用，但数值仍不完整。传入技能参数（参数块或从中读出的值）的调用仍按真实代码执行。聚焦求值仍超限时改为窄聚焦：到达读取点之前，两个分支都能到达读取点时只走更近的一个，即只沿一种先前运行时条件的组合追踪（路径标记 `narrow`，仍超限时详情为“只沿最近分支追踪到技能读取点仍超限”）。`cHunterSkill.update` 这类逐帧处理的大函数按这种方式求值。
- 结果相同、条件只差一个条件及其否定的路径会合并，不影响结果的条件不再列出。每个情形最多保留 `MAX_RECORDED_PATHS` 条路径，条件少的优先，最后一行注明未列出的条数。
- 用途追踪：除 `getSkill*`/`isSkill*` 取值函数本身外，每条链路在最高等级再求值一次，把技能读取调用（`getSkillValue`、`getSkillLevelCore`、`checkSkillActive` 或被调用的取值函数）换成有名字的未知量，例如 `技能等级〈HunterSkill_019〉()`。链路的 `usage` 字段说明技能数值在什么条件下与什么比较、相乘、写入哪里；数值本身仍在 `results` 中。
- 没有任何已求值路径从中取值的参数字段（静态扫描经 `PlayerGlobalParam` 单例读取的指令得到），会在读取它且使用技能的函数中、以读取指令为聚焦点再求值一次，链路的用法记为 `param`。例如弹道强化 Lv3 在会心距离命中时攻击力 +5，是在弩炮和弓的命中处理函数里读取的。若这类调用方读取了取值函数没有读到的数据，技能效果表也会列出它，并按这些数据命名效果。只被本身不使用技能的函数读取的字段（如 `cHunterSkillParamInfo.beginKnight`、`cHunterSkill.beginRyunyu`），经两层以内调用它的、使用技能的函数求值，以这些调用为聚焦点，数值归到调用方检查的技能。
- 分叉条件比较了来自游戏数据的值时（如心眼的肉质阈值 `_Shingan_MeatThreshold`），路径在 `compared` 中列出它。
- `index.json` 中有 `coverage`：按技能参数文件（`PlayerSkillParam`、`PlayerMealSkillParam` 等 `PlayerGlobalParam` 中类型名以 `SkillParam` 结尾的字段）列出每个字段的读取函数，以及哪些技能的路径返回了它（`value`）、把它写入运行时状态（`write`）或在条件中比较了它（`compare`）；按技能列出非零的 SkillData 槽位和以这三种方式用到的槽位。三种用法都没有的，就是表格可能仍然漏掉的效果。
- 技能效果表也会列出处理函数写入运行时状态的数值（如技能发动时写入的持续时间，效果名以“写入”开头并保留字段名），以及只在取值函数之外读到的数值。两者都只在该数据项还没有列出、且没有其他技能的链路用到它时才列出，避免汇总多个技能的函数把其他技能的数据算进来。
- 技能说明中的游戏版本取自[仓库根 config.py](../../config.py) 的 `GAME_VERSION`。游戏更新后，用新版 dump 核对说明、专用方法和跳过项的依据，再更新此值。游戏或解包资源变化后重新运行 `extract`。
- 汇总多个技能的函数（如攻击力合计）依赖其他技能的计时器等运行时状态，链路 JSON 中可能记为 `too_many_paths`；同一技能的精确数值通常由 `getSkill*` 读取函数给出。
- 与敌人逻辑 SDK 相同，共通代码在 `sdk/skill_effect_exporter/shared/`，每个技能在 `skills/` 有独立模块：它的提取步骤（`extract`，以及所有技能的链路求完后运行的 `extract_parameters`；多数只是调用共通步骤的薄入口，只属于这个技能的特殊处理写在这里，如扫描无法对应到技能的函数及核对依据 `DECLARED_METHODS`，以及得不到本技能可显示数值、只记录链路不求值的函数 `SKIPPED_FUNCTIONS`）、显示效果的数值含义和说明。对所有技能成立的说明写在 `notes.py`，版本相关的布局常量集中在 `config.py`，二者都在 `sdk/skill_effect_exporter/` 根部。游戏更新后的检查步骤见 [技能效果 SDK 维护说明](../skill_effect_exporter/AGENTS.md)。
