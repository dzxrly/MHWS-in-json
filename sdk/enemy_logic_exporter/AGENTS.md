# 怪物行动逻辑提取与维护

本目录是离线研究 SDK，代码统一使用 Python。它读取从内存 dump 出的游戏 EXE（如 `MonsterHunterWilds_dump.exe`，不使用原版 EXE）和 REFramework 的 IL2CPP JSON，提取原生方法证据，再用人工核实过的配方固化语义与控制流。公共分析代码位于 `shared/`，按原生证据、游戏资源、语义恢复、模型构建和离线流程分组；JSON 文件统一放在 `data/`。每个大型怪物（含独立变种，排除训练靶）在 `monster/<完整ID小写>.py` 有独立入口。与单只怪物强相关的常量和处理代码只放在它自己的模块里，例如专用命令的字段、偏移、枚举含义、阶段与状态规则和原生配方；`shared/` 只放共通逻辑，以及向怪物模块分派的接口（`shared/logic/monster_rules.py`），不写任何怪物编号或专用常量；名单本身是数据（`data/roster.v1.json`），由 `roster` 从 EnemyData 与 BTableList 生成。大多数怪物的判断都能由共通规则和自动恢复的 `leafRules` 覆盖，它们的模块只是调用共通配方的薄入口，这是正常的；只有出现必须人工核实的专用命令、阶段或状态时，才在该怪物模块中加入常量和处理函数，并通过 `monster_rules.py` 的钩子接入。SDK 与 `src`、`web` 之间只通过 JSON 文件交接，双方禁止导入或调用对方的代码。模型与校验位于 `src/processed_data/enemy_battle_logic`。网站 JSON 由 `src/site_data/enemy_battle_logic.py` 使用发布模型、游戏消息和部位表生成。网站位于 `web/src/sites/enemy_battle_logic`，只读取生成的网站 JSON。IL2CPP 和 EXE 由 SDK 离线读取。

## 维护边界

- 不运行游戏、EXE、注入或 Hook。Ghidra 只将 EXE 当作数据读取。
- 调试代码、反编译结果、Ghidra 项目、截图及测试输出统一放在项目根目录 `.tmp`。默认工作目录是 `.tmp/enemy-logic-exporter`。
- 不复制 EXE 或完整 IL2CPP dump 到 Git；不提交 `.tmp` 中的证据缓存。
- 完整研究模型超过普通缩进格式的 25 MiB 上限时先紧凑写出，不删节点或字段；紧凑后仍超过上限则报错，要求去重或分片。
- EM166 的历史图与原始分析只能作为对照，不能作为其他怪物图的节点、连接或判断依据。
- 原生地址、参数索引、字段偏移、静态权重地址、方法名后缀均随游戏更新变化。更新后要重新生成 profile 并核对，不能只改地址绕过检查。
- 新增原生解析逻辑优先通用、可重定位：不在执行路径硬编码绝对内存地址、方法数字后缀，也不把本版偏移或编号当作跨版常量。优先按元数据、字段、直接调用或 RIP 相对引用定位，并用同版 EXE 与元数据校验；缺失、多解或语义变化时直接报错或保留显式未知，不回退旧地址。本版地址与原生字节集中保存在 `data/profile.json`、`data/evidence/*.json`（及必要的 `shared/config.py`），无法自动定位的依赖在迁移报告（`unsupportedDependencies` / `coverage`）和复核说明中单列。
- 证据行以“类型 + 方法名 + 起止地址”标识（`config.EVIDENCE_KEYS`），按当前 EXE 的原生字节核对；代码和 `data/` 中的 JSON 不逐行保存 SHA-256。SDK 不记录游戏版本，也不保存 EXE 与 il2cpp 的文件摘要：游戏更新后，符号无法定位或原生字节不一致时命令直接报错，按“游戏更新与扩展”处理。EXE 是 dump 出的内存镜像，节名和属性反映保护壳及运行时状态，更新后可以重命名。常量段按线程局部存储、加载配置、延迟导入三个目录共同所属的非执行段定位，不能按 `.sdata` 等节名判断，也不能把其他可写段放行；原生求值仍受运行时数据阈值限制。按字节特征查找 helper 只扫描可执行节。资源文件与模型分片不再保存字节摘要；`.tmp` 研究缓存保留内容寻址摘要（原生字节、压缩体），只在缓存内部使用。
- SDK 研究模型中的怪物名、部位名和 gimmick 等专有名称由 `Resources.message`、`enemy_name`、`part_name` 读取游戏消息（`*.msg.23.json`）的简体中文官方文本。缺少对应条目时保留原始类名或枚举名。网站导出使用稳定的怪物编号和部位标识取得当前语言的官方名称，动作说明按语言维护。
- 保留用户已有暂存改动；本目录的迁移或维护不自动授权提交、推送或发布。
- **同步更新用户文档**：面向使用者的说明在 `sdk/README.md`（英文）、`sdk/docs/README.zh-Hans.md`、`sdk/docs/README.ja.md` 和 `sdk/docs/README.zh-Hant.md`。四份主 README 的“项目工具”一节保留简介并链接到相应语言的 SDK 文档。新增、删除或改名命令与参数，改变默认路径、环境变量、依赖版本、安装脚本、输出位置或报错信息时，在同一次改动中更新四份 SDK 文档和本文件，必要时也更新主 README 的简介。只改 AGENTS.md 不算完成。

## 构建思路（先读这一节）

本节说明这套行动逻辑为什么这样构建，供后续维护者及其模型在扩展前对齐思路。具体文件见“文件与职责”，命令见后文。

### 1. 问题：资源只给出“零件”，控制流在原生代码里

怪物 AI 由 BTable（行为表）驱动。导出的资源 JSON 只给出每张表的命令列表、命令参数（距离阈值、角度、计时器 GUID、动作 ID 等）与子表引用，**不**给出命令的执行顺序、分支走向和返回位置。RE 引擎把每张表编译成 IL2CPP 方法 `table_<GUID>`（以及 `updateTableInpl`），真正的状态机——先判断哪个命令、为真/为假跳到哪里、请求动作后从哪里继续、调用子表后返回哪里——只存在于这些方法的 x64 指令中。因此逻辑来自两类证据的拼合：

- **资源侧**（`shared/resources`）：EnemyData → 名单（基础编号 < 1000，排除训练靶 EM0165）→ 各怪物 BTableList（变种可能复用其他 ID 的 Combat 表，以实际引用为准）→ 表、命令参数、动作 GUID 与参数变体、BTableVariable。
- **原生侧**（`shared/native` + `shared/logic`）：只读 EXE，用 IL2CPP 元数据定位方法，再用 Capstone 对 `table_<GUID>` 做有界符号执行。

参数数组顺序不是执行顺序；任何“按资源顺序排成树”的捷径都会得到错误的树。

### 2. 原生追踪：把编译状态机还原成语义节点

`shared/logic/machine.py` 以“表 + 编译状态 + 返回位置栈”为机器状态逐条执行指令，只输出玩家语义节点，不输出原生基本块：

- 调用命令方法 → 一个节点；命令的布尔返回值决定 `true`/`false` 后继。命令种类由工厂类型和 `_CommandArgArray` 槽位绑定到资源参数（`semantic_recovery.command_binding`），不能用丢失 SSA 身份的 P-code 偏移绑定参数。
- 动作请求是“让出”：节点记录动作身份与保存的恢复位置，下一帧从该位置继续，不是同步调用。
- 子表调用前的返回位置保存是内联的 `Stack<POSITION>.Push`（`combat_position.py` 用扩容 helper 字节和全部容量路径证明），返回位置由调用栈决定，不能把子表所有出口连到所有调用方。
- Push 前对位置变更委托（operator+0x40 `OnChangedCurrnetPosition`）的空检查不是游戏分支：`Machine.position_callback_branch` 分别以空列表、空委托和一个静态回调重放，三者到达同一语义节点才继续，回调副作用标为未核实。
- 返回布尔的 `cIs*` 命令与 `cCheck*`/`cCompare*` 一样建立判断节点（返回类型由匹配元数据核实）。
- `cCommandAnd` / `cCommandOr` 按本表 OrderBank 的命令哈希绑定子条件，保留原生短路顺序；当前空列表两者均返回假。`cActionSwitch` 的 Int32 返回值用于动作编号分派，不能当布尔返回。
- 变量赋值、加减和计时器操作由 `command_effects.py` 的当前字节、布局与枚举证据核对；浮点更新使用资源上下限，缺实时旧值保持未知。玩家视图只执行 SDK 声明的更新，并清除依赖旧值的条件假设；阶段提交仍有回调边界时使旧快照失效。
- `table_state.py` 恢复本导出表私有 Param 中、当前方法实际读取且发现成对常量写入的前次随机区间。单一区间按明确历史条件重放；怪物模块明确启用并核实的多组独立区间，在各组实际读取位置分别展开，不在表入口枚举全部组合，也不沿机器状态累积其他组的具体值。保留其他历史未知出口；构造初值只是一种情况，不能当每次入表的固定值。已知区间写入形成 `stateUpdates`，动作结束后保留该内部记录，不将依赖历史的选择解释为独立抽样。
- 返回布尔且带状态写入的命令，通过怪物模块的 `recover_boolean_command_effect` 核对后，将写入放在实际发生的返回分支。`apply_boolean_command_effects` 只改变声明的 `stateUpdates` 并清除相关旧假设，不使无关的即时输入失效。
- 历史分派只在 `prove_history_free_pc` 证明从该 PC 到真实返回不读取或泄漏私有 Param 时省去；表级 `historyGateElisions` 记录完整指令路径，只保留在研究模型。已枚举候选结果相同不能替代此证明，失败时保留原候选与未知兜底。
- 透明 helper 在命令绑定前排除，不能把其残留的命令指针识别为游戏命令。64 位整数加类型化指针只按完整指针位移处理，不扩展为 32 位截断或 SUB 交换。
- 目标写入由公共或怪物模块的 `recover_target_command_effect` 提供精确 guard、正常引用前提、向量来源与写入顺序；`target_command_effects.py` 校验当前原生字节、签名和布局。普通 false 与引用缺失异常分别建模；调用者是否使用返回值由真实指令决定。`update_target_positions` 在玩家视图中保留 `targetUpdates` 并使普通快照失效，不运行目标模块或导航，也不将 setter 调用成功解释为移动成功。
- 同一调用指令若参数、目标或保存位置不同，保留独立节点（`<地址>-variant-N`）；不同机器状态只有在隔离重放得到相同语义子图时才合并（重放等价合并），否则保留边界。
- 遇到无法证明的输入（未知寄存器来源、未核实的 helper、动态参数）就抛出 `Boundary` 停在该处，记录原因。宁可留下可见的未知，也不猜测后继。

### 3. 条件语义：三值逻辑，只接受已核实的规则

每个命令节点的“条件”含义来自人工或自动核实的规则：`data/rules.v1.json`（通用规则）、`common_conditions.py`（任务等级、目标类型、状态信号、部位破坏、遮挡等公共分类）、`commands.py`（窄范围字段比较），以及自动恢复的 `leafRules`（怪物专用命令若只是“自身 Extend 字段 与 参数/常量比较”，从反编译代码中恢复字段、偏移和比较符；允许精确类型检查后的别名指针、类继承检查 helper `class_hierarchy_check` 与直接返回布尔。另有两种固定模式：`Extend._UniqueStateFixedID` 有值且等于某个专用状态，记为 `kind=unique_state`；`cEmModuleUniqueLeveledValue.getLevel(类别)` 的值与参数或常量比较，可直接读取或经只做这一读取的 Extend getter，记为 `kind=unique_leveled_value`）。表达式求值是三值的：真、假、未知；缺少运行时输入一律保持未知，绝不默认为 0 或 false。随机选择器（`weights.py`、`static_pools.py`）只证明权重、取模与候选槽，随机源分布未核实，网页标为“随机”并按均匀分布估算比例。

### 4. 入口与调度：树从哪里开始

一张表何时运行由 AI 状态与中断决定。`scheduler_slots.py` 扫描 `cEmAIState*`/`cEmAIInterrupt*`/控制器中对 `requestChangeBTable` 等方法的直接调用，只接受同方法内、请求前、未跨调用的立即数槽参数；专用中断的槽表从 `EnemyDef..cctor` 的初始化字节读取。每个行为表槽因此成为一个有来源的入口，按“与玩家战斗/与其他怪物/非战斗与生态”分组；没有已证实上游的局部树归入“接入位置待核查”，不伪造接入线。

### 5. 玩家视图：把“未知”拆成“玩家可设定的输入”与“真正的未知”

`player_view.py` 把研究模型编译成 `playerView`：

- **情境（scenario）**：把“单人或主机玩家是目标、怪物处于战斗 AI、没有待处理或已存在的诱导/骑乘/登场/退场中断、动作请求未被屏蔽、本模型的怪物身份”等前提写成显式输入（`SCENARIO_GUARDS`/`SCENARIO_FACTS`/`SCENARIO_VALUES`、`self_enemy_id`），而不是让每个条件都显示未知。自身状态检查中的 LEAD/ENTRY/EXIT/RIDE 读取 `AIStateManager._NextAIInterruptID` 或 `_ExistInterruptResult[id]`，不是 AI 状态；共享 Combat 中的 ENEMY 判断按模型自身 ID 定值。情境输入（`persistent`）在动作让出后继续保留，网页引擎不会在续招处把它们重置为未知。
- **玩家输入**：距离、角度、怒、疲劳、当前姿态、计时器到期（`variableCatalog` 初始值）、行为表布尔与浮点变量、专用 Extend 字段、专用等级值、地形与遮挡（`SCENE_INPUTS`）、导航目的地能否设置等，网页上可直接设定。距离判断区分水平距离、三维距离（axis 1）与高度差（axis 2，带符号）；怪物专用状态字段经 `commands.recover_context_leaf` 识别为“怪物状态 <路径>”；另有 gimmick 反应类型、骑乘部位（官方部位名）、敌对状态、地面材质、竞技场任务，以及怪物模块经 `recover_condition` 声明的场景输入（每个资源参数一个键，如冻峰龙的腿关节方位）。已确定为真的内部检查只作为节点上的“已通过检查”说明，不再阻断路径。当前姿态把 `CheckStatus.execute_StandState` 的三层合成一个输入：专用状态（`EmXXXXDef.UNIQUE_STATE_Fixed`）优先于额外状态（`EnemyDef.EXTRA_STATE`），额外状态优先于普通站立状态；`EnemyCharacter.doLateUpdateEnd` 每帧把 Extend 的专用状态复制到 `cEnemyContext.UniqueStateFixedID`，因此专用命令和自身状态检查使用同一输入。模型以 `standStates` 记录三层枚举名（研究字段，发布时删除）。浮点变量的相等/不等按绝对差小于 0.001 判断（`rules.v1.json` 的 `equalityTolerance`）。
- 剩下在全部输入已知后仍无法判定的条件才是“不确定”。`uncertainty` 命令统计这类条件并按命令排序——它是决定下一步该核实哪条命令的依据，也是衡量改动效果的指标（改动前后都要跑）。

降低不确定性的固定顺序：`uncertainty` 找出影响最大的命令 → 阅读反编译/反汇编核实其原生语义 → 写成规则、公共条件或可自动恢复的模式 → 在 `player_view.py` 中编译为情境或玩家输入 → 重新提取并对比统计。不能为了减少未知而把未核实的判断写成固定值。

### 6. 原生身份与游戏更新边界

游戏更新会移动地址、改变方法后缀、加入新怪物和新逻辑。设计上：

- 代码只声明**身份**（`SYMBOL_SPECS`：类型 + 去后缀方法名 + 参数类型；无名 helper 用屏蔽重定位的字节特征加锚点调用关系），地址由 `resolve-symbols` 按当前 EXE 解析到 `data/profile.json`。
- 证据行用**整函数规范化摘要**判断“代码是否没变”：屏蔽重定位，外部被调方记为稳定身份，并核对函数长度。只有能证明未变的行才自动迁移，其余进入人工复核。
- 名单、入口模块、网页名单都是数据驱动的（`roster`、`new-monster`、`models/roster.json`）；新槽、新命令先以“未分类/未知”显示出来，提醒补充，而不是静默丢失。
- `migrate-evidence` 只有在整函数规范化代码、长度和被调方身份唯一匹配后，才更新标准方法行及原有 `nativeBytes`、`bytes`，保留旧行长度。任一已有字节字段的长度或格式不合法时整行拒绝迁移；`nativeBytesRefreshed` 和 `bytesRefreshed` 分别统计两字段的拟刷新计数（包括预览），`applied` 表示是否请求 `--apply`；未被自动迁移的原生片段、常量、类型槽及怪物 Python 字面方法范围在 `unsupportedDependencies` 和 `coverage` 中明确列出。Python 只读 AST，不导入模块；动态表达式与未登记字符串不在此清单内。没有 review 项只表示标准方法行没有待复核，不等于全部配方完成迁移。新增配方后须在对应旧 EXE 尚可读取时刷新 profile 证据摘要；不得用新字节直接替换旧证明来冒充语义未变。摘要方案 3 对无展开信息的短函数按有界控制流恢复实际结束位置，遇到未闭合的间接跳转或解码失败仍保持保守范围；标准证据行的显式范围始终完整保留。升级摘要方案时须用旧 EXE、旧元数据及旧证据原件重新计算旧证明，不能只修改方案编号。
- Param 对象身份可独立于历史区间恢复，但必须证明本 export 的 setup 使用同一 RuntimeID 分配、构造并插入准确 Param 类型；分配 helper 以 profile 特征和调用锚点解析，不写裸地址。全域历史公式只在显式策略和全部已发现私有读位点符合审核指令模式时启用；未知或不受支持的读取继续保留边界，不将发现队列耗尽当作生命周期写入闭集。
- setup 支持严格核对的36条显式构造和31条内联构造两种形式；内联形式还核对准确的双Int32布局及构造器指令。全域公式支持已证明的90/100/110取模、多阈值同一次抽样、实际随机点的多组独立历史。仅在全部发现读取均为公式且指针无逃逸时投影删除机器内存中的历史常量，JSON持久历史和逐条写入必须保留；不清寄存器/栈，不放宽事件上下文等价。各重映射路径到达相同完整状态后才合并，历史写后实际检查用原位 `walk` 继续。
- 同一类型/方法的不同旧证据范围在profile的 `rowVariants` 中独立保存，迁移按旧地址及行长度选择，不能让后一个方法行覆盖前一范围。未登记变体需用旧EXE核对刷新；旧单范围profile只授权原已登记范围。保留原证明的完整长度，不能借实际函数短于旧证据范围就缩短核对。
- `target_command_graph` 只把已经核实的目标命令阶段接回真实调用方；Boolean与void退出分别处理。未闭合原生调用只用 `normal_return` 的 `next`，异常无后继，不能借用动作结束的 `resume`。投掷目标的Character setter guard失败不写，但仍进入持有请求；墙面方向写早于后续位置读取和最终setter，不能合成原子写入。布尔命令可声明独立guard及onFalse；毒怪鸟捕获标志在主体真假返回均写，外guard失败不写。
- `cCheckUnfairRoutineActive` 语义已由同版原生证据确认为“目标猎人是否需要特殊应对”（不视为偷袭开关）：以有效首目标玩家、就绪、禁用标志（`DISABLE_CHECK_UNFAIR`）和地图/区域守卫（排除 ST405、ST402 区域 4）优先；其后满足任一条件即可成立——当前基础动作带 `TARZAN_ATTACH`（位 29，特定绳索悬挂/摆荡动作），首次导航找不到匹配点，首次命中 `AI_MAP_ANIMAL_ONLY`（位 10）且自身非 `ANIMAL`，第二次查询成功并带 `AI_MAP_ANIMAL_TRAIL`（位 27），或 ST103 指定战斗区 17 边界分隔（第二次查询失败继续查区域）。玩家视图按原表达式逐输入求值，不合成单个场景开关；位置/Transform 引用异常或场景信息不足时保持未知并保留两分支。仅真分支写 `Unfair.IsActiveUnfairRoutine=true`，假分支不写，不读取现有状态，后续行为按各怪原表。后续模块超时才预约返回区域中心，切换成功才执行，退出战斗可重置，不在该节点模拟计时或移动。新增常量和类引用从当前方法的RIP指令解析，不增加全局地址名单。
- `request_desire_recovery` 保持部分恢复声明：`bind_desire_recovery` 绑定来源资产、动作 GUID、持有者导出标识与动作类别，并在 `argumentCacheBoundary.selection`（追踪时输出 `preConversionSelection`）记录“无持有者取静态默认 → 有持有者先读参数缓存 → 缓存空才查字典并连同类别缓存（未命中下标为 -1）”的前置选择；`desire_conversion.py` 恢复 `Extend.convertAction` 中已核实的受击转换中间写入（`onConvertActionWrites`、`combatDamageOverrides`，并核对对应 `_ActionIDArray`），仅作中间结果，不写入 `stateUpdates` 或最终入队动作。后续 `SWIM`、`DYING`、`FieldPitfall` 转换及最终 `ACTION_ID`（`finalActionIdentityKnown=False`）仍由显式 unknown 边界承载；三项已知尾写放在该边界正常返回后的 mutation，网络归属只限制 actor 请求 helper，不能阻止正常尾写，也不能用资源 `_EditType` 推断执行模式。

### 7. 交付：SDK 与网页只通过 JSON 交接

完整研究模型（含原生证据、恢复证明）只放在 `.tmp`。`publish` 删除研究字段并共享重复值后写入 `src/processed_data/enemy_battle_logic/models`。`src/site_data` 根据发布模型、游戏名称和部位资源及翻译说明生成四语网站数据，提交在 `src/site_data/data/`。`web/src/sites/enemy_battle_logic` 从生成的数据绘制交互树。前端构建只读取已生成的网站数据，回归测试通过 `sdk/requirements.txt` 安装依赖并执行 `tests/sdk`。默认分支的手动发布工作流部署 Cloudflare Pages 后发布同一提交的数据库包，PROCESSED_DATA 附完整的 `enemy_battle_logic.json`。

### 必须坚持的原则

1. **不编造**：没有证据的连接、条件、入口和概率保持未知或边界；partial 就写 partial。
2. **证据可复现**：每个结论绑定方法身份，并能对当前 EXE 重新核对原生字节；代码对不上时直接报错，而不是降级使用旧数据。
3. **可度量**：每次改动前后对比未知流程节点、不确定条件、随机分支、模型大小等统计；纯重构必须得到逐字节一致的模型。
4. **常量集中**：版本相关的地址、偏移、内部名只放在 `shared/config.py`、profile 或 `monster/<id>.py` 文件头部。
5. **通用优先**：先寻找可自动识别的模式（如 Extend 字段比较、立即数槽参数），再为单个怪物写配方；单个怪物的历史图（如 EM0166）不能当作其他怪物的依据。

## 文件与职责

`shared/native` 负责只读 PE、元数据及原生证据；`shared/resources` 负责资源发现、参数和动作身份；`shared/logic` 负责已核实的条件、命令与机器追踪；`shared/models` 负责图构建、JSON 读写和覆盖校验；`shared/workflow` 负责 CLI 与离线批次调度。各组只保留具体实现，不提供旧路径兼容包装。`shared/config.py` 集中定义项目根目录、数据路径、profile 以及全部随游戏更新变化的常量（见“版本相关常量”），资源定位不依赖当前工作目录。

`data/evidence` 保存配方的 JSON 证据（含 `scheduler_slots.v1.json` 调度槽证据），`data/rules.v1.json` 保存已核实规则。`shared` 和 `monster` 只保存 Python 代码，研究运行生成的缓存继续放在项目根目录 `.tmp`。

| 文件 | 职责 |
|---|---|
| `shared/config.py` | 集中保存路径、版本无关的符号定义（`SYMBOL_SPECS`）、结构偏移、IL2CPP 类型/方法/字段名、字段说明标签、规则整理表、调度槽标签与分组、发布时删除的研究字段；函数地址与核对常量从 `data/profile.json` 读取，不写字面地址。`enemy_operator_type_slot` 与 `pool_array_type_slot` 已改为 `BTableTypeSlot` 由 `resolve-symbols` 自动定位，不再作为 `Reviewed` 人工常量；原 `GLOBAL_TABLE_ENTRY_ZERO` 已替换为对照 IL2CPP 的 `app.btable.cEnemyBTableOperatorWork` 类型指针校验。`shared` 中的模块只从这里取这些值 |
| `shared/native/symbols.py` | 把符号解析为当前构建的地址：IL2CPP 方法按类型、去掉数字后缀的方法名及参数类型定位；无名 helper 按屏蔽重定位后的开头字节特征定位，可再限定为具名锚点方法的直接被调方；`BTableTypeSlot` 按 IL2CPP 类型地址、数据段 8 字节对齐指针及行为表或初始化方法中的 RIP 相对读取指令自动定位 `enemy_operator_type_slot` 和 `pool_array_type_slot`；其余全局与常量作为 `Reviewed` 随 profile 传递。为每个函数计算与重定位无关的规范化摘要：函数内跳转记为相对偏移，RIP 相对数据记为 `REL`，外部被调方记为稳定身份（具名方法为“类型.去后缀方法名(参数类型)”，无名 helper 为其自身规范化摘要的前缀），因此被调方改指向也会被识别为代码变化。摘要方案版本记录在 profile 的 `digestScheme` |
| `shared/workflow/version_update.py` | `resolve-symbols` 按当前 EXE 重新生成 profile（默认 `data/profile.json`，更新时先用 `-o` 写到临时路径）并报告移动、代码变化与需复核项（所有符号地址与规范化代码都不变时视为同一构建，重算证据摘要且人工核对常量无需复核）；`migrate-evidence` 默认只预览（加 `--apply` 才写入），按类型与方法名在新构建中重新定位标准方法证据行，只有整函数长度与整函数规范化摘要（含被调方身份）都不变的行才自动改写地址、范围、字节摘要与方法后缀；未覆盖的 JSON 地址记录及怪物 Python 字面依赖仅报告在 `unsupportedDependencies` 与 `coverage` |
| `shared/models/roster.py` | 生成并比较大型怪物名单（含变种实际复用的 Combat 主人）；`new-monster` 为名单新增的怪物生成独立入口模块，不覆盖已有配方 |
| `shared/resources/variables.py` | 索引全部 BTableVariable 定义（计时器、浮点、布尔），模型以 `variableCatalog` 记录本怪物判断读取的变量及其资源导出名（`ExportValueName`，多数为空）、初始值、生命周期与来源；必须在 `builder.py` 绑定资源参数之后生成，否则读不到计时器 GUID |
| `shared/workflow/environment.py` | `check-env` 与输入位置：dump 出的 EXE 与 il2cpp 只取命令参数或环境变量 `MHWS_EXE`、`MHWS_IL2CPP`，不猜测路径；`MHWS_SDK_WORK_DIR` 工作目录、研究缓存的标准位置（`STANDARD_INPUTS`，`extract`/`extract-all` 省略 `--index` 等参数时使用）、固定版本的依赖、资源换行与 Ghidra/JDK 设置 |
| `sdk/setup_env.ps1` | SDK 共用的 Windows 一键搭建：在 `.tmp/sdk-venv` 建虚拟环境、安装 `sdk/requirements.txt`、写入 `mhws_sdk.pth` 把项目根目录加入 `sys.path`（任意目录都能 `python -m sdk`），并运行 `check-env`（文件带 UTF-8 BOM，Windows PowerShell 5.1 才能正确读取中文） |
| `sdk/progress.py` | 两个 SDK 共用的进度条（rich `track`）：`extract-all`、`player-view`、`publish` 与技能提取的主循环用它显示完成数量、用时与剩余时间；输出不是终端时只在结束时打印一次 |
| `shared/models/uncertainty.py` | `uncertainty` 统计玩家战斗树中在全部玩家输入已知时仍无法判定的条件，按命令排序；`census` 统计全部表中含未知部分的条件（总数等于 `coverage.unknownConditions` 之和），按命令与原因分组，可选 `--baseline` 对比上版完整 `player-view` 模型（`positionsAndCounts`，按表内相对位置、资源、命令与参数槽匹配，不使用绝对地址跨版本配对，原生地址仅作追溯）或已发布精简模型（`countsOnly`），逐位点标明 `samePosition`、`ambiguous`、`unmatched`、`countOnly` |
| `shared/native/metadata.py` | 用 mmap 索引大体积 REFramework JSON，按需读取类型、继承字段和枚举；`subclasses` 首次使用时扫描各类型的 `parent` 建立反向索引，列出全部直接与间接子类 |
| `shared/native/pe.py` | 只读 PE64，依据异常目录及方法地址确定函数边界，保留同地址的方法别名并校验原生字节 |
| `shared/native/manifest.py` | 按怪物与方法类别从当前元数据重新生成提取清单 |
| `shared/native/evidence.py` | 去重原生字节身份、地址别名和类型字段，保留每个类型的方法及参数上下文 |
| `shared/workflow/batch.py` | 将 34 个怪物及共同调度器的方法定位保存为 `.tmp` 研究索引 |
| `shared/native/decompile.py`、`shared/native/control_flow.py` | 通过官方 PyGhidra 接口提取伪 C、基本块、P-code、调用点和失败状态 |
| `shared/workflow/freeze.py` | `extract` 使用的单怪物提取：调用怪物模块的 `build_model`，核对模型中全部原生证据行的字节 |
| `shared/native/streaming.py` | 每份唯一原生代码保存一个压缩证据体；保留全部方法上下文，校验来源后支持续跑 |
| `shared/resources/inventory.py`、`shared/resources/requests.py` | 核对实际 BTableList、导入闭包、资源主人、原生请求位置、动作 GUID 与参数变体 |
| `shared/workflow/full_run.py`、`shared/workflow/extraction.py` | 通过独立怪物模块提取资源闭包、全部原生方法上下文和已维护语义图；只输出 JSON，不构建网页 |
| `shared/native/bindings.py`、`shared/workflow/semantic_recovery.py` | 从实际 x64 指令恢复调用参数、原生后继、比较、位置和状态写入；不使用丢失 SSA 身份的高层 P-code 偏移绑定参数 |
| `shared/logic/machine.py`、`shared/logic/common_conditions.py` | 按当前 EXE 的真实指令追踪判断、动作让出、子表调用及准确恢复位置；同一调用指令按目标与参数槽保留独立节点，不同机器状态只有在隔离重放得到相同语义子图时才复用节点；公共条件只接受已核实的分类（任务等级、历战分类、RoleID、目标为玩家/随从/怪物（怪物经 `CheckType.execute_Enemy` 比较目标的 `Basic.EmID`，玩家视图折叠为“当前目标怪物”并显示官方名；情境默认目标为玩家，“当前目标类型”作为输入可改为怪物、随从等，否则这些分支恒为假）、事件目标类型、目标玩家或目标怪物的状态（怪物分支按 `CheckStatus.execute_Status` 读取目标的 `get_IsAngry`/`get_IsTired`/`get_IsDepletion`/`Dying.IsDying`，DOWN 仍未知；异常状态分支已核实 `PARALYSE`/`SLEEP`（经 `cEmModuleConditions.isActive` 检查对应两项 `_State` 是否至少一项等于 1）与 `FROZEN`/`SPIDER_WEB`（恒为假），其余仍未知；对怪物恒为假的类别不生成怪物分支）、目标玩家的异常状态与倒地/被击飞、状态信号、部位破坏、导航与遮挡等），缺少运行时输入保持未知 |
| `shared/logic/combat_position.py` | 恢复行为表中内联的 `Stack<POSITION>.Push` 返回位置保存；核对扩容 helper 字节，要求全部容量与引用标记路径得到相同的调用和继续位置，不按方法白名单限制 |
| `shared/logic/command_catalog.py`、`shared/logic/commands.py` | 保留全部命令实现，集中恢复窄范围字段比较、单项写入及参数注释；局部写入不能代表命令全部副作用。怪物专用命令若只是“自身 Extend 字段 与 参数/常量比较”（两种书写顺序、十六或十进制偏移均可），提取时由原生配方恢复为 `leafRules`，条件改写为该字段的比较；专用状态与专用等级值两种固定模式见“条件语义” |
| `shared/logic/static_pools.py` | 从原始初始化指令提取常量；静态 key 与权重不能直接转换成出招概率。编译器在静态槽比较与分支之间插入的寄存器常量装载两条路径都会执行，非易失寄存器中的值随后续池保留 |
| `shared/logic/selectors.py` | 把静态池加权选择匹配到实际原生分派：候选索引可先装入寄存器，也可直接以 `cmp dword ptr [reg], imm` 比较打包候选；空池回退沿总权重比较之后的 `jle` 定位（中间的 mov/lea 不改变标志）。候选没有唯一子表调用时，边界记录 `candidateNode` |
| `shared/logic/weights.py` | 校验整数权重、独立候选槽和调用目标，按已核实的取模与累积权重规则检查给定抽样值；不假设随机数生成器 |
| `shared/logic/expressions.py`、`shared/logic/values.py` | 集中构造、校验和求值条件表达式，读取标量及枚举；缺少运行时输入保持未知 |
| `shared/resources/action_names.py` | 绑定并校验准确的资源、动作 GUID、参数变体与说明名，保留 Shell 原名及来源 |
| `shared/models/player_view.py` | 将已核实条件编译成玩家树的 JSON 判断与分支说明，按 `schedulerSlots` 生成分组入口，把战斗中的有效性前提作为显式情境输入；保留动作身份、候选槽、调用和继续位置；输入的 `label` 写玩家能读懂的短语，规则、内部字段名与 GUID 放进 `hint`（`input_hints`、`INPUT_HINTS`，网页显示为“?”说明）；只读取完整研究模型，不绘制 HTML。x64 识别器的新键：字段间比较编译为一个 `relation:<左键> <运算> <右键±偏移>` 布尔输入（标签如“怪物状态 A < 怪物状态 B”）；`&0x…` 掩码键、`[<字段>±k]` 下标键与 `…()` 常值虚 getter 键在 `field_label` 中写成可读标签，并由 `FIELD_KEY_NOTES` 在提示中说明 |
| `shared/models/publish.py` | 从完整研究模型生成 Git 中的网页模型：删除研究字段、以 `sharedValues` 共享重复值并核对可完整还原（见“发布模型”） |
| `shared/models/catalog.py`、`shared/models/io.py`、`shared/models/validation.py` | 维护独立怪物范围、模型入口、大小限制与图结构校验；`io.py` 在读取时展开已发布模型的共享值 |
| `shared/logic/rules.py` | 固化通用条件及少数已核实的特殊条件。`kind=eat_height`（`cCheckEatDistance`）：高度差 h = 目标.y − 自身.y 与阈值比较，比较方式按 `_CheckHeightType` 的跳转表（`heightCompare`：\|h\|>T、h>T、−h>T、\|h\|≤T，其他取值为假），阈值 T 不在节点参数里，而是本怪物参数包 `PredatorParam.CancelEatTrapMeatHeight`（`thresholdResource`，由 `Resources.package_value` 读取并记入节点 `thresholdSources`），与距离规则一样按 `distanceModifiers` 缩放 |
| `shared/logic/navigation_conditions.py` | 人工核实的导航与地形场景条件：输入只命名原生查询的输出与单个字段（`queryContracts` 记录查询参数），从不使用命令的最终结果。`cCheckDestinationRelation`（HIGH 常规路径外已核实阶段 0、区域 2 的 `app.Gm013_000` 射线命中回退 `terrain_character_hits`，缺失现场命中记录时仍未知）、`cCheckNearSelfEnergyCrystal`（`near_self_energy_crystal`，按 EmID 选择 `_SearchGimmick` 槽位并以 float32 距离平方严格小于半径平方计数）、`cCheckUnfairRoutineActive`（“目标猎人是否需要特殊应对”，有效首目标玩家、就绪、禁用和地图守卫优先，再核对 `TARZAN_ATTACH` 位 29、首次导航找不到匹配点、`AI_MAP_ANIMAL_ONLY` 位 10 且非 `ANIMAL`、第二次成功并带 `AI_MAP_ANIMAL_TRAIL` 位 27、ST103 战斗区 17 边界分隔，仅真分支写 `Unfair.IsActiveUnfairRoutine=true`）、`cCheckOccludedToDest`、`cCheckRise`（高度差不小于 `_CheckHeight`；体素管理器或 `getDataInfoEmAuto` 不可用时为真；头顶净空 0 < v < h 时为假）、`cCheckTerrainToDestination`（体素信息、`isBlockByWall`、自身高于目标时比较地面高度，否则比较天花板）。原生比较取反的地方写成 `invert(...)`，保留无序（NaN）时的原生结果。玩家视图中 `SCENE_INPUTS` 列出的命令写为单个场景布尔输入，`cCheckUnfairRoutineActive` 按原表达式逐输入求值，位置引用异常或输入不足时保持未知并保留两分支 |
| `shared/logic/combat_entry.py` | 共享 Combat 回调、中断优先级与覆盖、BTable 切换/结束调度、资源槽选择、采集日程及 `DEPLETION_RETRY_CHARGE` 等已核实入口与异步请求边界（证据 `data/evidence/combat_entry_evidence.v1.json`）；按同版指令中的 RIP 相对引用或直接调用核对目标数据 |
| `shared/logic/desire_recover.py`、`shared/logic/desire_conversion.py` | 恢复动作来源与持有者类别绑定（`bind_desire_recovery`）、参数缓存前置选择及 `Extend.convertAction` 受击中间转换写入（证据 `desire_recover.v1.json`、`desire_conversion.v1.json`）；最终 `ACTION_ID` 与后续转换保持显式未知边界 |
| `shared/logic/dive_conditions.py` | 共用的体素禁止潜地检查（`EM_DIVE_NG`）及核对入口（证据 `dive_condition_evidence.v1.json`）；具体关节或地面射线分支由 `monster/em0022_00_0.py` 与 `monster/em0151_00_0.py` 经 `verify_native_recipes`、`recover_condition` 声明 |
| `shared/logic/formula.py` | 通用“字段公式”识别器：对命令 `onExecute` 的伪 C 做符号求值，只接受声明、赋值、`if`/`else`、`return`、同块内向前 `goto`、类型化读取、比较、`&&`/`\|\|`/`!`、强制转换与 `CONCATxy`；`&&`/`\|\|` 按 C 短路顺序分叉，未执行的操作数里的赋值不会泄漏到其他路径；栈保护（局部缓冲区与 `stack_cookie_check`）忽略，紧跟 `swi(3)` 陷阱的调用视为该路径不返回。读取按元数据命名为 `context:<路径>` 或 `extend:<Extend 类型>.<路径>`（含值类型结构体内字段、基础类型数组的常量下标，`CONTEXT_ARRAY_INDEX_ENUMS` 中的数组下标显示枚举名），已有情境键的字段经 `CONTEXT_KEY_ALIASES` 复用同一个键；命令工作、Extend、目标模块的存在与精确类型检查映射为情境守卫。遇到其他函数调用、循环、变量下标、与非类型全局量比较等即放弃，命令保持未知。结果作为 `kind=formula` 的 `leafRules`；`command_leaf` 的顺序是：Extend 字段识别器 → 本识别器 → x64 识别器（`native_formula.py`，完整模式）→ 单次读取的 Context 字段识别器（要求函数体除命令工作守卫、该次读取和匹配的返回外没有任何其他读取或比较，否则放弃，避免丢掉额外分支条件）→ x64 识别器的部分模式 |
| `shared/logic/native_formula.py` | x64 层字段公式识别器：用 Capstone 从命令 `onExecute` 的真实入口寄存器（rcx 线程、rdx 命令、r8 命令工作、r9 参数）逐条符号执行，**跟进直接调用与尾跳转进入被调函数自身的指令**，因此 getter、谓词 helper 按它实际收到的寄存器展开，不按名字信任，也不包装成不透明布尔输入。接受寄存器/栈传送、类型化读取、`lea`、常量指针运算、整数与 `ucomiss/comiss` 比较、条件跳转、`setcc`/`cmovcc`（与跳转一样分叉）、栈 cookie 检查、类继承检查 helper（`isa`，按守卫命名）、整字段符号位测试、Boolean 字段的第 0 位测试、构造异常后紧跟 `int3` 的抛出序列（该路径返回 false，与伪 C 识别器一致）；移位后的宽读取按字节拆回各字段（如 `Nullable<int>` 的 `_HasValue`/`_Value`），值类型字段的读取下降到首个成员；一次读取跨两个字段的等值比较（如 `cmp rax, imm` 同时比较两个 Int32）拆成两个字段分别比较，其他读取宽度与字段不符的比较一律拒绝（`split_wide`）；其他对象字段的空指针检查记为运行时键 `<字段键>#exists`（网页显示“…对象存在”），不当作守卫；比较对象若是运行时全局量，只有当字段所属值类型的 `.cctor` 是只含 `mov [rip+x], imm` 的直线代码、且该类型恰有一个同类型静态字段（如 `TARGET_ACCESS_KEY.INVALID`）时才代入常量，并把 `.cctor` 记入 `staticConstants` 证据。条件码两侧都是常量时直接定值（剪掉不可能路径）；无符号比较改写为带非负条件的有符号比较；读空指针的路径记为显式未知。遇到堆内存写入、路径过多、返回地址不平衡即整条放弃（`Fatal`）。**部分模式**下，变量下标、循环、间接调用、不支持的指令等只让“从最近分支起的这条路径”变成显式未知（`unknownPaths` 记录原因，`semanticStatus=native_x64_field_formula_partial`），其他路径保留已核实的字段条件；只有已知部分仍读取怪物状态时才接受。内联的 helper（含尾跳转进入的函数）记入 `inlinedHelpers`（类型、方法、起止地址），随模型核对原生字节。**资源参数分叉**：读取枚举类（`cEditFieldEnum`，最多 `MAX_ENUM_FORK` 个取值）或 Boolean 类资源参数时，按元数据声明的每个取值各执行一遍，之后的 `switch`、跳转表（只读段中的表项）、按参数下标查常量表和参数转换 helper 都变成常量；其他取值记为显式未知。`formula.instantiate` 代入节点自己的参数后用 `fold` 判定常量比较、折叠 all/any/not（枚举值按 32 位比较），所以每个节点只保留自己的分支，可能整体定值为 `kind=constant`（玩家视图写成空的 all/any，网页显示“按此处的资源参数，条件恒成立/恒不成立”）。**整数语义**：`field ± 常量` 只接受等值和“减常量后无符号比较”的区间写法；带符号位常量的无符号比较按有符号值精确改写；两侧都是常量时按位宽和符号判定；`cdqe`/`cwde`/`movsx` 做符号扩展；`inc/dec/neg/not/shl/shr/sar/imul` 只计算常量；`bt` 只接受两个常量；`btr reg, 63` 作用于局部变量地址时保持指针（Windows 用户态地址第 63 位为 0）。**引用根**（`REFERENCE_LOOKUPS`，按类型、去后缀方法名、参数与返回类型从元数据定位）：`TargetAccessKeyUtil.getEnemyManageInfo(TARGET_ACCESS_KEY, Boolean)` 的结果记为“键所指的怪物”，键必须是 `TARGET_ACCESS_KEY` 类型字段（或其栈上副本），否则若键是 `.cctor` 可证明的静态常量（如 `INVALID`）就写回常量并执行原函数；`EnemyManager.findSquad(cEmModuleGroup)` 的结果记为“本怪物所在小队”。之后的读取仍逐条执行并按元数据命名，键形如 `ref0:<键字段>/<路径>`、`squad:context:Group.<路径>`（`ref0`/`ref1` 为查找标志），玩家视图显示为“本怪物所在小队 LeaderKey 指向的怪物：…”。查找函数无论经调用、跳转还是条件尾跳转进入，都在循环开头统一处理。部分模式下单个无法命名的比较只把该比较记为未知（`unknown_unnamed`），公式中仍含未知时状态记为 partial。**数组元素**：下标寄存器来自字段（或窄字段加常数）时，地址记为 `("elem", 数组, 下标, 比例, 位移)`，按元数据 `T[]` 的元素宽度命名为 `_items[<下标字段键>±k]`（对象引用数组与 8 字节基础类型数组也支持常量下标；``List`1`` 的 `s_emptyArray` 与 `_items` 同偏移，按 BCL 的 `s_` 静态命名约定排除）。原生类型（`via.*`）没有字段元数据时，若某个无参 getter 的整个函数体是 `mov reg, [rdx+偏移]; ret`，该偏移按属性名命名（如 `PointData.get_Attributes` → `Attributes`），getter 记入 `inlinedHelpers` 核对字节。**位掩码**：字段与常量掩码的测试记为原子 `("bits", 字段, 掩码)`，运行时键为 `<字段键>&0x<掩码>`（`config.BITS_SEPARATOR`）；`and` 后与常量的相等按空闲位枚举（最多 `MAX_MASK_FREE_BITS` 位，如 `x & ~1 == 8` 即 x 为 8 或 9），无符号 `<1`/`>=1` 为零测试。**字段间比较**：两侧都是按自身宽度读取的字段（或不会回绕的窄字段加常数、常值虚 getter）时，有符号比较直接记为 `compare`（右侧为 runtime，可带整数 `offset`），无符号比较按两侧符号精确拆分；对象引用之间只接受相等比较；只有 `NativeNamer.relations` 启用，伪 C 识别器不受影响。**常值虚函数**：`call [类头 + 槽]` 中槽 = `VTABLE_METHODS_OFFSET` + 8×`vtable_index`（以 `cRelayInfo` 的 `get_RelayType`/`getPos` 两个槽核对过），按对象声明类型找到该槽方法，声明类型、祖先与全部子类（`Il2cppMetadata.subclasses`）的每个实现都必须是 `mov eax, imm; ret` 或 `xor eax, eax; ret`，结果记为 `("vcall", …)`，命名为 `<对象路径>.<方法名>()`，各实现记入 `virtualMethods` 与 `inlinedHelpers`；其他间接调用仍拒绝。**进位**：常量操作数的 `adc`/`sbb` 按 CF 分叉。**异常**：异常构造后调用的写入线程挂起异常的 helper（字节为 `mov rax,[rcx+0x50]; mov [rax+0x18],rdx; ret`，`config.THREAD_EXCEPTION_HOLDER`/`PENDING_EXCEPTION`）与 `int3` 一样视为抛出，该 helper 记入证据。**路径合并**：普通内联超过 `MAX_STEPS` 时自动以合并模式重跑：直接调用的被调函数只执行一次，返回时易失寄存器与标志按 Windows x64 约定置为不透明，返回状态只差 `al` 布尔值时合成为一个条件，否则按完全相同的返回状态共享续行；同一地址的相同机器状态复用结果（合并模式不使用路径事实剪枝，只损失化简，不影响正确性），分支在续行重复时按 (t∧A)∨(¬t∧((u∧A)∨R)) = ((t∨u)∧A)∨(¬t∧R) 共享；默认模式的输出逐字节不变（`evaluate(merge=...)` 可强制模式）。按多个资源参数分叉的模板可能很大（如 `cCheckAreaMoveFixedRouteActionPoint` 约 1.4 MB 紧凑 JSON，研究模型按缩进写出后更大）：`builder.py` 在节点实例化之后，把紧凑 JSON 超过 `config.LEAF_FORMULA_LIMIT_BYTES` 的模板从模型中删去，只留 `formulaOmitted`（字节数、SHA-256、原因）；各节点仍保存按自身参数实例化的完整表达式，模板可按证据行重新生成。因此不能从已保存的研究模型重新实例化这类命令，需要重新提取 |
| `shared/logic/field_checks.py` | 由怪物模块声明的“字段比较组合”配方：布尔字段、整数/枚举字段与常量比较，经 all/any/not 组合；字段可为 `extend:`（本怪物 Extend）、`context:`（cEnemyContext 下路径）或情境中已有的键（如 AI 状态、`self_current_area_no`）。模块只需写 `FIELD_CHECKS` 表并在 `recover_condition` 中调用 `declared_condition`，本文件不含怪物常量 |
| `shared/logic/monster_rules.py` | 汇总怪物模块声明的专用内容并分派，自身不含怪物常量。`RULE_KINDS`（`{kind: dict(compile=..., evaluate=...)}`）由 `player_view.py` 编译成玩家条件，由 `predicates.py` 求值；`RULE_SPECS` 交给规则整理命令；`recover_command_effects(row, metadata, pe)` 交给命令实现目录；`recover_boolean_command_effect(row, metadata, pe)` 恢复判断及其返回分支写入；`verify_native_recipes(pe, metadata)` 在原生研究上下文打开时核对模块证据；`table_history_policy(row)` 由模块声明已审核的局部历史展开；`prepare_player_graph(graph, registry)` 在生成玩家视图前调用；`recover_condition(node, enemy_id, resources)` 恢复非公共前缀的专用条件（无参数命令以空参数调用），可附带 `sceneInput`，或以 `inputEnums` 为专用状态输入提供枚举名。规则记录本身仍是 JSON，统一放在 `data/rules.v1.json`，便于证据迁移 |
| `monster/em0021_00_0.py`、`em0022_00_0.py`、`em0046_00_0.py`、`em0071_00_0.py`、`em0078_00_0.py` | 各怪物专用判断的常量与处理代码：桃毛兽王蘑菇类型与拿取物品、雪狮子王断牙数、海龙电力等级、黑蚀龙内部状态（只声明整理表，求值用共通的字段相等）、巨戟龙阶段（区域移动结束前 FINAL 按 MIDFIELD 判断） |
| `monster/em0001_00_0.py`、`em0022_00_0.py`、`em0046_00_0.py`、`em0078_00_0.py`、`em0152_00_0.py`、`em0155_00_0.py`、`em0157_00_0.py`、`em0163_00_0.py` 的 `FIELD_CHECKS` | 逐条按反编译核实的字段组合配方，例如雌火龙蛋诱导前提、所在地图/区域（巢穴、投掷雪球）、海龙游泳战斗阶段、巨戟龙 IsUnusedHill、EnchantType、各计时器的启用与超时 |
| `monster/em0158_00_0.py` | 狱焰蛸缠绕状态：`_BodyWrapState`、各触手 `_TentacleWrapInfos[<CHECK_TYPE>].State`、缠油/着火计时器 `_IsTimeOut`、`checkFireAnyTentacle()` 与 `checkLostTentacleCount()`，经 `recover_condition` 作为专用状态输入（含无参数命令） |
| `monster/em0164_50_0.py` | 白炽龙两条内联 Extend 方法的无参数命令：`isRequestChangeBattlePhase()` 与 `isRampagePartsState(HEAD)` |
| `monster/em0162_00_0.py` | 冻峰龙专用判断：腿关节方位与水平距离（腿以 `LF/RF/LB/RB` 原枚举名显示）、部位破坏索引（`TAIL_LOST/HEAD/CORE_WAIST/CORE_MAIN`），经 `recover_condition` 作为情境输入 |
| `monster/em0002_00_0.py` | 火龙独立原生配方，核对 Combat/CommonAttack 的方法、选择器及动作请求覆盖；整场入口和部分条件仍在核查 |
| `monster/em0166_00_0.py` | 游星欧米茄独立入口、已核对的阶段应用分析（`recover_command_effects`）及当前战斗阶段判断（`battle_phase`，`prepare_player_graph` 拒绝用于其他怪物）；不能把其历史图用于其他怪物 |
| `shared/logic/scheduler_slots.py` | 扫描 `cEmAIState*`/`cEmAIInterrupt*`/控制器方法中对 `requestChangeBTable`、`requestJumpBTable`、`requestChangeBTableVerify` 的直接调用，只接受请求前、同方法内未跨调用的立即数槽参数；专用中断按 `EnemyDef..cctor` 的初始化字节映射 `UNIQUE_00/01`。结果写入 `data/evidence/scheduler_slots.v1.json`，模型以 `schedulerSlots` 记录每个槽由哪些状态请求 |
| `__main__.py`、`shared/workflow/cli.py` | 离线 CLI 入口 |

`manifest`、`decompile`、`verify` 可用于新构建研究。34 个独立模块均可通过 `build_model` 提取自身实际 BTableList、导入闭包和原生方法，公共机器追踪器不提供预先编造的怪物行为。当前输出的覆盖数量、未知流程与条件、选择器边界以完整模型的 `coverage`、`selectionBoundaries` 和 `extract-all` 回执为准；复用资源按其所在模型分别计数。玩家战斗树中在全部玩家输入已知时仍无法判定的条件及随机分支由 `uncertainty` 命令统计，不在维护说明中保存易过期的汇总数字。同一调用位置的不同机器状态只有在隔离重放得到相同语义子图时才复用节点，否则保留边界。动作说明名绑定到资源、请求 GUID 与参数变体；实例 GUID 和基础 GUID 分别保留。Shell 原名及注释按资源与 UID 保存，未核实触发关系时不绑定到具体动作。全局 Combat 事件保持 partial，不能把导出成功描述为完整战斗 AI 已恢复。

## table UUID 人工策略、运行日志与更新反查

### 现行策略怎样生效

- 人工许可保留在各自的 `monster/<id>.py`。`LOCAL_HISTORY_TABLES` 允许已审核表在实际读取位置恢复局部历史及多组区间；`FORMULA_HISTORY_TABLES` 允许已审核的全域区间公式。两种许可分别生效，不能因一种成立就推断另一种也成立。
- `table_history_policy(row)` 同时核对 `row.type` 与完整 `table_<UUID>` 名称部分，并要求其后是数字后缀。更新时保留 UUID 与数字后缀的边界，不能用删除末尾全部数字的办法处理可能以数字结尾的 UUID。
- `shared/models/native_recipe.py` 收集策略，交给 `table_state.recover_table_history` 和 `table_history_formula.prepare_history_formula`。UUID 只选择已审核恢复策略；参数对象身份、RuntimeID 字典查找、字段布局、当前指令、成对读写、signed/unsigned 比较、取余、实际后继等仍须按代码核对。策略不提供固定的运行时历史值，也不直接制造动作或连接。
- 构造初值只是一种可能历史，不能作为每次进表的默认值。历史写入要保留 `stateUpdates`，动作让出后的真实续接、目标写入的 guard 与异常边界也要保留。
- 本次保留现行人工策略。`.tmp/history-auto-trial` 是未采用的研究原型，不能作为生产资格入口导入。发现队列耗尽本身不是“全部相关调用、读取及生命周期已经证明”的依据；人工复核仍需检查截断、未展开调用、间接跳转和指针逃逸。不能仅以 `complete_discovery`、图大小或未知总数不变代替这项检查。

### 每次运行先读日志

怪物 SDK 的 CLI 在参数解析成功后，自动将本次日志写到 `<work-dir>/logs/<命令>-<UTC时间>-<进程号>-<运行标识>.jsonl`，终端打印绝对路径。`--work-dir` 是主命令参数，应放在子命令前；默认目录是 `.tmp/enemy-logic-exporter`，也可用 `MHWS_SDK_WORK_DIR` 指定。日志不写进正式模型目录，也不提交 Git。日志无法写入时仅打印警告，不改变原命令的执行结果；此时日志可能缺失或不完整。

所有命令记录输入、结束状态或原始异常；`extract` / `extract-all` 还记录当前资源表、原生方法、人工许可的声明与匹配状态、请求和实际启用的能力，以及未知边界的汇总和位置。读取时注意：

1. 先确认输入路径和最后的结束／错误事件，找到本次日志，而不是沿用旧构建的地址。 日志汇总行可能较长，先逐行解析 JSONL，再按事件、怪物、类型和方法筛选；不要把整份日志或完整汇总行直接粘贴进对话。
2. 人工策略的声明匹配与本次选中范围分开看：未选中怪物、未进入导入闭包、基础表被变种复用，都不能直接当作 UUID 丢失。真正的类型、方法或缓存失配应单独处理。
3. “请求启用”不等于“实际恢复成功”。缺少后续启用／模型事件时，继续查看异常与最后的原生方法上下文；不要把日志缺项解释为成功。
4. 已有未知可在成功导出中继续出现。优先调查本次新增的类别、位置与覆盖退化，保留尚未证明的边界，不为清空日志而补默认值或扩大透明调用集合。

### 游戏更新后如何反查

1. 保留上一构建的 dump、IL2CPP、profile 和已验证模型作为对照。按后文“游戏更新与扩展”先跑 `check-env`、`resolve-symbols` 和不带 `--apply` 的 `migrate-evidence`，处理字节、布局、符号和缓存失配；旧证明不能从新字节倒推补造。
2. 从日志取得怪物 ID、资源路径、导出类型、完整方法名、表 UUID、地址范围和原生停点。在资源中沿 BTableList、导入闭包及 `_ExportBTableType` 找到实际 owner；同一怪物可能复用基础怪物的表，不能只搜索自身编号。
3. 在当前 IL2CPP 的该导出类型中枚举 `table_<UUID>` 方法。同一资源可以对应多个原生子表，逐一核对表 UUID、导出数字后缀、参数／返回签名及本次 dump 中的地址。动作 GUID 和动作参数 GUID 沿各自的资源引用核对。优先用现有 `Il2cppMetadata.get(owner)` 定位单个类型，或定向 `rg`；不把约 2GB 元数据全文读进 PowerShell。
4. 用当前 EXE 与元数据生成的原生索引、manifest 或反编译缓存查看完整方法，并追踪实际调用、字段偏移和读写位置。资源中的 `_Tables._DataArray=[]` 不能还原内部控制图；参数数组顺序也不是执行顺序。
5. 若只是后缀／地址变化，仍须确认整函数规范化代码、被调方、布局及配方守卫一致，再按迁移流程刷新。若 UUID／导出类型变化，按资源关系、Param setup／RuntimeID、随机区间形状、动作绑定和续接寻找候选；候选不唯一就保留未核实状态。若指令或参数语义改变，先修核实过的恢复规则，不能只替换 UUID、地址或证明字节让校验通过。
6. 重新提取受影响模型，逐项比较动作身份与参数、节点和边、`true/false/next/resume`、调用返回位置、同次抽样、候选顺序和权重、历史／目标写入、guard、异常及情境输入失效范围；同时对比 `census`、`uncertainty` 和可达流程未知。未知数下降也可能是下游节点被截断，需检查具体关系。
7. 相关测试和模型对照通过后，再按现有流程 `player-view`、`publish` 并更新站点。日志记录和诊断本身不授予额外恢复资格，也不增加“有未知就禁止整个模型”的门槛。

人工排查（或可选外部协助）时，最小材料是：本次 JSONL 路径、当前 dump／IL2CPP／资源路径、缓存／profile 位置、出问题的怪物及表身份、上一份已验证模型，以及具体错误或退化关系。排查时先按上述链路读取本地证据，再修改对应怪物策略或共通恢复规则；不需要粘贴整个 EXE 或元数据文件。

## 随游戏更新变化的常量

`shared` 下的结构偏移和游戏内部类型/方法/字段名统一放在 `shared/config.py`；函数地址不再写成字面量，而是由 `SYMBOL_SPECS` 声明、按当前 EXE 解析到 `data/profile.json`。`monster/<id>.py` 中只属于该怪物配方的地址与内部名放在文件头部的全局常量，游戏更新后需人工核对。只改地址不能证明常量仍然有效。

## 游戏更新与扩展

1. **地址变化与符号解析**：确认 dump EXE、IL2CPP dump、资源与研究缓存属于同一构建后，运行 `resolve-symbols -e <新的 dump 出的 EXE> -i <新dump> -o .tmp/<目录>/new-profile.json` 以 `data/profile.json` 为基线输出临时 profile，报告 `moved`（地址移动）、`changed`（规范化代码变化，需复核语义）和 `review`（`Reviewed` 人工核对常量）。其中 `enemy_operator_type_slot` 与 `pool_array_type_slot` 已作为 `BTableTypeSlot` 自动定位，不再列入 `Reviewed`。任何符号无法唯一定位都会失败，不会沿用旧地址。
2. **证据迁移**：`migrate-evidence -e <新EXE> -i <新dump> --profile .tmp/<目录>/new-profile.json` 先不带 `--apply` 预览，检查 `review`、`unsupportedDependencies` 与 `coverage`（`review` 为空仅覆盖标准方法行）；确认后再加 `--apply`，使函数长度与整函数规范化摘要都不变的标准证据行自动更新到新地址与方法后缀，并为新 profile 记录摘要。profile 中每个证据摘要记录 `functionLength`（当前函数边界，至少覆盖证据行）与 `rowLength`（证据行自身范围）；证据行只覆盖函数前段时，后段代码变化或函数变长同样进入复核。上一份 profile 的 `digestScheme` 与当前代码不一致时命令直接拒绝，需先在上一构建的 EXE 上重新运行 `resolve-symbols`（同一构建会重新计算全部证据摘要）；有任何待复核行的文件保持不动，命令以非零码退出。
3. 复核通过后把临时 profile 复制为 `data/profile.json`，重新生成 `scheduler-slots` 证据和 `roster`，再重新提取 → `player-view` → `census --models <本轮完整模型> --baseline <上版完整或正式模型>` 与 `uncertainty` 对比，确认后才执行 `publish` 与 `python -B -m src.site_data` 生成四语站点 JSON。常规更新在本地完成，LLM 不作为前置。
4. **新怪物/变种**：`roster --write` 更新名单并报告 `added`、`removed`、`ownerChanged` 与 `missingModules`；对每个新增 ID 运行 `new-monster --enemy <ID>` 生成入口，再提取。网页端名单由 `publish` 一并写入 `models/roster.json`，不需要改代码。
5. **同一构建换用另一份 il2cpp dump 或另一份 EXE 镜像**（例如新版 REFramework 导出了更多字段）：用新 dump 运行 `resolve-symbols -o .tmp/...`，确认报告为同一构建（`sameBuild`，无 `moved`/`changed`）且符号与证据摘要和 `data/profile.json` 一致；`.tmp` 研究缓存记录的方法、地址别名、参数与字段布局要逐行核对在新 dump 中不变。最后全量 `extract-all` → `player-view` → `publish`，确认网页模型逐字节一致。
6. **已有怪物的新逻辑**：新子表、导入与动作请求随 BTableList 和原生索引自动纳入；形如“自身 Extend 字段比较”的新专用命令会被自动恢复为 `leafRules`；其他新命令先表现为未知条件或未知命令节点。用 `uncertainty --models <完整模型目录>` 找出影响最大的命令，再按“核实原生语义 → 写入规则/公共条件 → 在 `player_view.py` 编译为玩家输入”的顺序补充。新出现的行为表槽若不在 `SLOT_LABELS` 中，会以原始槽名归入“未分类行为表”组，提醒补充名称与分组。

## 开发环境（Windows）

面向使用者的同一套步骤写在 `sdk/README.md`、`sdk/docs/README.zh-Hans.md`、`sdk/docs/README.ja.md` 和 `sdk/docs/README.zh-Hant.md`。本节修改后同步这四份文档。

只考虑 Windows。网站构建（`npm --prefix web run build`）只需要 Node.js 与已提交的网站 JSON；下面的研究依赖只在重新提取时需要。当前 SDK 使用 Python 3.13、Capstone 5.0.9 和 PyGhidra 3.2.0。此前已验证的组合为 Python 3.13、Capstone 5.0.6、PyGhidra 3.0.2、Ghidra 12.0.4 及其支持的 JDK。JVM 只是 Ghidra 的运行依赖，本项目不写 Java。

### 换机步骤

1. 安装 Python 3.13（勾选 `py` 启动器）和 Git；克隆仓库后在根目录运行：

   ```powershell
   powershell -ExecutionPolicy Bypass -File sdk/setup_env.ps1
   ```

   脚本在 `.tmp/sdk-venv` 建虚拟环境、安装 `sdk/requirements.txt` 中固定版本的依赖，最后运行 `check-env`。之后的命令都用这个解释器在项目根目录运行：`.tmp/sdk-venv/Scripts/python.exe -B -m sdk.enemy_logic_exporter <命令>`。
   常用参数都有短写：`-e/--exe`、`-i/--il2cpp`、`-n/--natives`、`-o/--output`、`-m/--models`，以及放在子命令前的 `-w/--work-dir`。
2. 按 `check-env` 列出的 `missing` 逐项补齐，再运行一次 `check-env`：
   - **游戏 EXE**：从运行中的游戏 dump 出的 EXE（如 `MonsterHunterWilds_dump.exe`；生成 il2cpp dump 前本来就会得到），不使用原版 EXE。用 `-e/--exe` 指定或设环境变量 `MHWS_EXE`，SDK 不猜测路径。
   - **IL2CPP dump**：REFramework 对同一游戏导出的 `il2cpp_dump.json`，由使用者提供，仓库不保存副本。用 `-i/--il2cpp` 指定或设环境变量 `MHWS_IL2CPP`。
   - **资源导出**：`MHWS-in-json/natives`，随仓库检出。`.gitattributes` 对它设了 `-text`，Git 不再改换行。若 `check-env` 报“资源换行”，请从原始导出仅还原 `MHWS-in-json` 中受影响的文件。
   - **研究缓存**（`--index`、`--helpers`、`--inventory`、`--requests`）：位于工作目录的标准位置（见 `environment.STANDARD_INPUTS`），`extract`/`extract-all` 省略这些参数时自动使用。新机器可以从旧机器复制整个 `.tmp/enemy-logic-exporter`，或按“导出流程”用 `analyze`、`requests`、`recover` 重新生成（需要 Ghidra）。
   - **工作目录**：默认 `.tmp/enemy-logic-exporter`，可用 `MHWS_SDK_WORK_DIR` 或 `--work-dir` 改变，但必须位于项目 `.tmp` 之内。缓存放在其他磁盘时，将 `$cacheRoot` 设置为本机缓存目录，再用目录联接接入 `.tmp`：`New-Item -ItemType Junction -Path .tmp -Target $cacheRoot`（路径检查按解析后的真实路径比较，`config.in_tmp`）。
   - **Ghidra**（只有 `decompile`、`analyze` 需要）：设 `GHIDRA_INSTALL_DIR` 与 `JAVA_HOME`。
3. 用一只怪物试跑：`extract --enemy EM0002_00_0 --output .tmp/enemy-logic-exporter/try`，再按“迭代与度量”跑全量。

### 已知环境陷阱

- Windows PowerShell 5.1 把无 BOM 的 UTF-8 脚本当成系统代码页读取；仓库中的 `.ps1` 保存为带 BOM 的 UTF-8。Python 读写 JSON 一律显式 `encoding="utf-8"`（Windows 默认是 GBK）。
- 用 Git Bash 的 heredoc 写 Python 时，非原始字符串里的 `\b`、`\0` 会变成控制字符；含反斜杠的内容用编辑工具写，批量修改后用 `grep -rlP "[\x00-\x08\x0b\x0c\x0e-\x1f]" --include=*.py --include=*.md sdk` 检查。
- 多个会话可能共用同一检出并切换分支：提交前确认 `git branch --show-current`。`git worktree` 可以使用，但新工作树里没有被忽略的大文件：用硬链接接入 dump（`New-Item -ItemType HardLink`），用目录联接接入 `.tmp`，并确认 `MHWS-in-json` 的换行与缓存一致（或用 `--natives` 指向原检出）。

输入包括与 EXE 来自同一游戏的 il2cpp dump 和 `MHWS-in-json/natives` 下导出的资源 JSON。PFB 用于资源和组件引用；BTable 参数与工厂决定参数绑定；行动与 AI 状态资源提供外围约束；motlist 主要描述动作与运动资源。不要仅凭某类文件存在就推断它决定选招。

## 导出流程

1. **重新定位。**元数据中的方法地址只说明位置和签名，不等于分支语义。地址别名必须保留，泛型共享代码不能只凭第一个类型名归属。小函数没有异常目录时的边界属于暂定边界，需检查指令和调用关系。

```powershell
python -m sdk.enemy_logic_exporter --work-dir $work manifest --exe $exe --enemy Em0001_00 --selection base --output "$work/base-manifest.json"
python -m sdk.enemy_logic_exporter --work-dir $work manifest --exe $exe --enemy Em0001_00 --selection upstream --helper 0x140196660 --helper 0x143928820 --helper 0x145cbd510 --helper 0x145cc7880 --output "$work/upstream-manifest.json"
```

这些 helper 地址只适用于本配方核实时的构建。游戏更新后应从当前调用点重新定位 helper，再传入 `--helper`，不能原样照抄。其他怪物可指定如 `--enemy Em0022_00 --selection all`，其输出仍需人工核实，不能直接当作已核实配方。

   调度槽证据随游戏更新重新生成，并检查 `boundaries` 中只剩转发参数的包装方法：

```powershell
python -m sdk.enemy_logic_exporter scheduler-slots --exe $exe
```

2. **选择性反编译。** 默认缓存项目以 EXE 文件名命名（`MHWS_<文件名>`）；游戏更新后应使用新的项目目录。不默认对整个游戏运行自动分析。失败行保留错误，退出码非零；不得把失败伪装成已导出逻辑。`--limit` 用于小范围诊断，不能将其结果当作完整清单。

```powershell
python -m sdk.enemy_logic_exporter --work-dir $work decompile --exe $exe --manifest "$work/base-manifest.json" --output "$work/decompiled.json"
python -m sdk.enemy_logic_exporter --work-dir $work decompile --exe $exe --manifest "$work/upstream-manifest.json" --output "$work/continued-python.json"
python -m sdk.enemy_logic_exporter verify --exe $exe --evidence "$work/continued-python.json"
```

`.tmp` 中的反编译证据保存类型、完整方法名、VA 起止、原生字节摘要、参数与字段、地址别名、反编译状态和伪 C。schemaVersion=2 的研究索引将共同字节身份、地址别名和字段各保存一次，通过引用复用，但不能合并不同类型、参数布局或调用上下文。兼容旧行数组。基本块与 P-code 的状态为 `unreviewed_native_control_flow`，不能直接等同于动作图；固化前仍须逐个核实语义与原生字节。

完整批次使用 `analyze`，扫描全部 34 个大型怪物（排除训练靶），按实际 BTableList 和导入关系确定资源范围。它提取各行为表的全部 `table_` 和 `updateTableInpl` 方法，以原生字节身份去重、压缩并保存到 `.tmp`，不会向 Git 写入大型原生 JSON。缓存续跑仍会核对方法范围、原生字节与压缩体摘要。

```powershell
python -m sdk.enemy_logic_exporter --work-dir $work analyze --exe $exe --ghidra $env:GHIDRA_INSTALL_DIR --output "$work/full-run/result" --cache-dir "$work/full-run/native"
```

结果只包含离线 JSON、运行回执与相邻 ZIP：`inventory.json`、`monster-scopes.json`、`action-requests.json`、`run-result.json` 及 `semantic-graphs/`。大型原生缓存不打包。必须查看 `semanticRecovery`、`missingSemanticModels` 和 `releaseReady`，不能将完整批次退出成功写成全怪物语义恢复完成。SDK 已不再调用旧研究绘图器。

3. **人工核实条件与状态机。** 阅读方法分支、状态编号和调用点，必要时对照反汇编。追踪 `_CommandArgArray` 字段偏移到资源参数索引、命令工厂类型、子表 GUID、动作 ID、参数变体、变量与计时器 GUID。参数数组顺序不能当作执行顺序。`table_<GUID>` 的编译状态与保存位置决定分支和继续执行的位置；动作请求与子表调用必须保存恢复位置。

可在已有全量原生索引、命令实现缓存、资源清单和动作请求证据上运行 `recover`，逐个生成 34 个怪物的条件参数、动作名称、跨表调用、位置记录、状态写入和实现详情。命令工厂按实际类型查询，既覆盖 `app.btable.Em…BTableCommand`，也覆盖 `app.Em…BTableCommand`。导入字段必须是实际导出表类型，不能用偏移相同的静态随机字段覆盖。调用参数的索引及资源类型匹配与命令语义核查分别记录；空工厂、参数未唯一恢复及字段类型冲突保留边界。

```powershell
python -m sdk.enemy_logic_exporter requests --exe $exe --index "$work/full-run/native/index.json" --inventory "$work/full-run/result/inventory.json" --output "$work/full-run/result/action-requests.json"
python -m sdk.enemy_logic_exporter recover --exe $exe --index "$work/full-run/native/index.json" --helpers "$work/per-monster/helpers/index.json" --inventory "$work/full-run/result/inventory.json" --requests "$work/full-run/result/action-requests.json" --output "$work/per-monster"
```

输出为 `commands/command-catalog.json`、按类型分片的命令实现 JSON，以及 `annotations/index.json` 和资源分片。每个怪物记录实际独立模块、资源闭包与原生方法上下文。命令与参数绑定、语义核查和整场战斗恢复分别记录。EM0166 阶段应用配方仍核对入口尾跳、Extend 方法、字节摘要与字段复制指令。结果中的 `semanticReviewComplete=false`、`releaseReady=false` 必须保留，不能将研究注释直接作为正式玩家图。

4. **核实随机与运行时限制。** 静态数组中的 key 含义若未知就保留未知。核实候选排除、空集合回退、整数权重、随机整数取模及候选目标的连接。当前疲劳判断先于怒判断；普通分支权重 25 的路径先调用吐息子表，返回后再检查远距条件，不能直接说成 25% 概率后空翻。非空跳过列表缺少运行时信息时必须返回未知。

5. **离线解析并核对玩家图。** SDK 的规则位于 `data/rules.v1.json`。`extract --enemy <ID>` 通过该怪物模块读取解包 JSON、IL2CPP 与 EXE，核对来源和最小原生证据，输出含条件、动作身份、名称、续招及恢复位置的已解析图 JSON。怪物模块没有 `build_model` 时明确拒绝，不能生成占位图。

34 个怪物均可通过 `extract --index --helpers --inventory` 直接提取，无需在网页端绑定资源。索引、辅助实现和资源发现必须来自同一构建的分析；`--requests` 用独立动作请求清单检查覆盖。该方式仍保留未核实条件和 `semanticReviewComplete=false`，不能当作整场恢复完成。EM0160_50 的 BTableList 实际复用 Em0160_00 Combat，独立模块保留变种完整身份及其 Repel 资源；不能按编号前缀强求所有变种资源的主人。

```powershell
python -m sdk.enemy_logic_exporter extract --enemy EM0002_00_0 --exe $exe --index "$work/full-run/native/index.json" --helpers "$work/per-monster/helpers/index.json" --inventory "$work/full-run/result/inventory.json" --requests "$work/full-run/result/action-requests.json" --output "$work/extracted"
python -m src.site_data --enemy-template "$work/extracted/em0002_00_0.v1.json" --output "$work/site-preview"

python -m sdk.enemy_logic_exporter extract-all --exe $exe --index "$work/full-run/native/index.json" --helpers "$work/per-monster/helpers/index.json" --inventory "$work/full-run/result/inventory.json" --requests "$work/full-run/result/action-requests.json" --output "$work/all-extracted"
python -m src.site_data --enemy-models "$work/all-extracted" --preview --output "$work/site-preview"
npm --prefix web run dev
```

现有研究缓存可通过 `--work-dir .tmp/enemy-action-tree` 复用。确认生成结果和差异后，用 `publish` 把 `.tmp` 中的完整研究模型写成网页模型并更新 `src/processed_data/enemy_battle_logic/models`（见下文“发布模型”）。该目录不保存待绑定模板或判断规则文件。预览数据写到 `$work/site-preview`，设置 `MHWS_SITE_DATA` 指向它后用 `npm --prefix web run dev` 浏览；已提交的 `src/site_data/data` 只放正式数据。不要将伪 C、EXE 或 Ghidra 缓存作为正式构建依赖。

已提取的完整研究模型可独立更新玩家展示字段，无需重新提取原生代码。`player-view` 只接受 `.tmp` 中的完整模型，拒绝已发布的精简模型：

```powershell
python -B -m sdk.enemy_logic_exporter player-view --models "$work/all-extracted" --output "$work/player-models"
python -B -m sdk.enemy_logic_exporter census --models "$work/player-models" --baseline src/processed_data/enemy_battle_logic/models
python -B -m sdk.enemy_logic_exporter uncertainty --models "$work/player-models"
python -B -m sdk.enemy_logic_exporter publish --models "$work/player-models"
python -B -m src.site_data   # 重新生成四语网站 JSON，与模型一并提交
```

`playerView` 保存声明式条件、准确的分支与动作继续位置。情境（`scenario`）明确写出：单人或作为主机的玩家是当前目标，怪物处于战斗 AI 状态，没有待切换状态，也没有待处理或已存在的诱导、骑乘、登场、退场中断，行为表动作请求未被屏蔽；这些都是可见的情境输入，不是隐含假设。计时器检查按 `variableCatalog` 的初始值作为“计时器到期”输入，布尔变量比较作为“行为表布尔变量”输入，浮点变量比较按阈值区间作为“行为表浮点变量”输入，站立状态与专用状态命令合成为“当前姿态”输入，`leafRules` 恢复的专用字段作为“专用状态 <字段>”输入（枚举字段显示枚举名），专用等级值作为“专用等级值 <类别>”输入，`cSetDest` 的返回结果按资源参数作为“能设置移动目的地（<类别>）”输入，地形高低与遮挡判定作为单个布尔输入，随机余数分支标为“随机”类别并给出按均匀分布估算的比例（随机源分布未核实）。入口按 `schedulerSlots` 分组：普通战斗选招之外，每个行为表槽（受击、闪光、骑乘、状态提示等）都是独立入口并列出请求它的 AI 状态或中断；没有已证实上游的局部树单独归入“接入位置待核查”组，不伪造接入线。命令上下文、目标模块与目标玩家有效性在“目标是该玩家、正在战斗”的情境中作为显式情境输入，不再让每个条件都显示为未知。网页把整只怪物画成同一棵可交互树：怪物 → 分组 → 行为表 → 条件分支 → 动作，节点就地展开或收起，内部检查保留为小节点，相同判断状态只在首次出现处展开，其他位置显示“同前”并可跳转；顶部可搜索动作/条件、按距离角度和怒/疲劳等设定情境。SDK 与网页端继续只通过 JSON 交接。动作说明名来自已绑定动作类的解释，不代表官方招式名或游戏内验证。游戏资源中没有动作中文名，也没有分支参数名：没有说明名的动作直接以 ActionID 中的类名为标题（`nameStatus=unresolved`），每个动作节点都带 `technicalName`，网页显示为副标题并可搜索。`technicalName` 在同一怪物内唯一：同类的分支参数按 `_BranchedParamsList` 中的位置写成“分支参数 n”，参数类与动作类不同时注明参数类，变种请求其他怪物 ActionID 表中的动作时注明“<主人> 动作表”，同一表中重复的类名再附加动作 GUID 前 8 位。不要用“未命名动作 N”之类的序号代替。

网站发布共用的 `data/enemy_battle_logic/index.json` 和每只怪物的 `tree.json`、`tables.json`、`flow.json`。每种语言在 `data/<locale>/enemy_battle_logic/` 发布索引和各怪物的 `<enemyId>/text.json`，怪物页面用它们显示官方名称与本地化的行动说明。发布压缩包不含网页，也不另外发布研究索引、伪 C 或重复 JSON。同一怪物只能有一个正式模型；重复版本、来源冲突、断开的连接或图数据不一致会阻止发布。CI 构建网站时读取已生成的网站 JSON，无需读取游戏资源、IL2CPP、EXE 或运行 SDK。SDK 依赖只为回归测试安装。网页显示离线提取时记录的来源核对状态；CI 的 JSON 校验不能证明之后的游戏原生代码没有变化。

正式范围是 EnemyData 中基础编号小于 1000 的完整 ID，排除训练靶 `EM0165_00_0`，当前为 34 个。全部怪物统一使用语义行动图；不得用资源清单或原生方法索引替代。默认构建校验 34 个模型、实际连接、方法/动作请求覆盖和网页数据一致性；按用户已确认的发布范围保留 partial 图，不再以全部语义审核完成或完整 Combat 总入口作为网页发布前提。发现记录与摘要必须一致。这些静态验收不代替人工语义审核或游戏内验证。

当前网页模型目录已有 34 份实际提取的 partial 图 JSON，均为 `publish` 生成的精简格式，未知分支和接入关系继续保留。显式 `--template` 或 `--preview-all` 可在 `.tmp` 生成单个或部分怪物预览；默认全量构建仍要求全部 34 个身份及结构检查通过。图保留 Combat 进入、更新、BTable 切换、中断和恢复的实际已核实部分，异步请求只连接到等待调度的目标，不当作同步调用。未知命令的真实 void 调用方连续流可保留，但其副作用仍标未知；未恢复的 Boolean 不能伪造为 0 或整个命令的 opaque 运行时布尔输入。

方法覆盖、原生字节位置覆盖和资源/类型/方法/命令/参数上下文覆盖分别记录。同址方法别名不能只靠地址 set 视为恢复完成；相同子表 GUID 出现在不同资源时保留独立图身份和 nativeTableGuid。非 Combat 的空声明资源不编造入口。当前元数据确认返回 Void、当前原生入口第一条指令为 ret 的空调度函数存入 resourceNonDispatchEntries，不为它补造子表入口；其他未恢复入口继续保留边界。逐候选跳过列表按各自参数槽绑定；新候选的 id 为实际池槽 `slot:<nativeCandidateIndex>`，nodeId 指向已核实的调用节点。多个槽可以汇入相同上下文的调用节点，各自保留 key、权重和筛选参数，不编造 PC 或合并权重。相同原生调用地址若参数、调用目标或实际保存位置不同，须保留独立语义节点（节点名为 `<地址>-variant-N`），完整研究模型中的 nativeSite 仍指向原指令；不能以同址为由覆盖恢复 PC 或复用其他路径的条件。旧 JSON 没有 nodeId 时，其 id 仍表示调用节点。真实动作 ID 与参数类名不同不代表绑定无效：核对唯一 GUID、所属参数槽及当前原生选择代码，保留两种类型及应用边界。缺少 ActionInfo 的已确认请求保留请求位置、原始身份和保存的恢复位置，不借用近似 GUID。

本版以既有 EM0166 研究页的详细程度为目标，不继续扩展 Life 历史缓存或通用栈存储模拟。尚未核实的辅助方法、恢复位置和运行时条件保持未知；深入探索代码只留存在 .tmp，不作为网页构建或正式 SDK 的依赖。

内联返回位置保存使用 `data/evidence/combat_position_push.v1.json` 中的布局和扩容 helper 字节；其中的方法列表是最初人工核对的样本，不是白名单。证明只依赖匹配的指令前缀、固定 POSITION 写入、正常扩容返回及准确子表调用，不推断游戏中的栈容量、异常、回调或不同缓存上下文等价性。纯返回位置分支和仍不明确的调用继续保留边界；该配方不表示完整 Combat 或整场战斗已恢复。

### 发布模型

`publish`（`shared/models/publish.py`）从完整研究模型生成 Git 中的网页模型：删除 `config.py` 中 `RESEARCH_ONLY_NODE_FIELDS`、`RESEARCH_ONLY_MODEL_FIELDS` 所列的研究字段（原生位置、继续位置证明、请求位置、源指针及与节点重复的谓词字段等），再把出现两次以上、序列化后不少于 `SHARED_VALUE_MIN_BYTES` 字节的 JSON 值写入一次 `sharedValues`，原位置写成 `{"$": 索引}`，并以 `storage.format = "shared-values-v1"` 标记。发布时逐个核对展开结果与删减后的模型完全一致；网页与 SDK 的读取器在任何校验之前展开引用。新增网页或校验所需字段时，必须同步检查这两个删除列表。研究字段只保留在 `.tmp` 的完整模型中。

原生研究索引只允许保存到 `.tmp`。Git 中的正式模型只保留语义、资源绑定及最小原生证据，可以用 `evidenceCatalog` 复用共同证据，并通过 `fragments` 拆分语义表。单个模型文件超过 10 MiB 提示审核，超过 25 MiB 拒绝读入（GitHub 单文件 50 MB 警告、100 MB 拒绝）；当前发布模型最大约 4.3 MB。缩小文件只能删除网页不读取的研究字段或共享重复值，不能删除条件、连接、动作身份等逻辑。旧的 34 个大型原生索引保存在 `.tmp/enemy-logic-exporter/legacy-native-models`，不参与正式构建。

## 游戏更新后的维护顺序

1. 取得同构建的 dump EXE、IL2CPP dump 和资源导出；先运行 `resolve-symbols` 将新 profile 写到 `.tmp` 临时路径，再不带 `--apply` 预览 `migrate-evidence` 并核对 `review` 与 `unsupportedDependencies`，复核通过后再 `--apply` 并覆盖 `data/profile.json`。
2. 用通用 `manifest` 重新定位方法；核对大 JSON 格式是否仍符合索引器的假设。索引失败应修正索引器，不能读旧地址兜底。
3. 对通用条件、getter、随机算子、计时器更新及具体怪物子表分别比较。只迁移被当前字节、字段布局与资源绑定支持的结论。
4. 逐项核对 `shared/config.py` 与各 `monster/<id>.py` 文件头部的常量（地址、偏移、内部名、方法后缀、字节摘要），并重新生成 `scheduler-slots` 证据，确认 `boundaries` 只剩转发参数的包装方法。
5. 更新经过核实的配方和对应 profile；新怪物编写独立配方。部位、目标、阶段、中断和动作内部条件没有证据时仍输出未知，不补造完整树。
6. 在 `.tmp` 中重新提取完整研究模型后先运行 `player-view`，再用 `census --models <本轮完整模型> --baseline <上版完整或正式模型>` 与 `uncertainty` 逐项对比（不把消失路径当恢复）；纯重构必须得到逐字节一致的输出。确认后才运行 `publish` 更新网页模型，并运行 `python -B -m src.site_data` 生成四语站点 JSON。
7. 运行回归测试 `python -B -m tests`。检查边界值、缺失状态、资源结构变化、跨表调用和返回位置。重建 HTML 后用真实浏览器检查展开/收起、搜索定位、情境筛选、“同前”跳转、缩放、离线使用及 SVG 导出。

```powershell
python -B -m sdk.enemy_logic_exporter player-view --models "$work/all-extracted" --output "$work/player-models"
python -B -m sdk.enemy_logic_exporter census --models "$work/player-models" --baseline src/processed_data/enemy_battle_logic/models
python -B -m sdk.enemy_logic_exporter uncertainty --models "$work/player-models"
python -B -m sdk.enemy_logic_exporter publish --models "$work/player-models"
python -B -m src.site_data
python -B -m tests
```

当前计时器：ACTIVATE 重置并启用，DEACTIVATE 保留值并停用，REACTIVATE 保留值并启用；更新到零后停用。时间增量单位未核实。角度特殊 Option、全局调度、实际动作中断仍有边界；不要将静态检查通过写成游戏内验证通过。

## 维护与扩展手册

本节给后续维护者（含模型）一份可以照做的流程。游戏会更新：地址、方法后缀、字段布局、怪物名单、行为表和命令实现都可能变化。原则不变：只采用有原生证据的结论，没有证据就保持未知，每次改动都要度量。

### 迭代与度量（每次改动都做）

在项目根目录运行（`$py` 为 `setup_env.ps1` 建的解释器；已设置 `MHWS_EXE`、`MHWS_IL2CPP`，研究缓存使用默认位置）：

```powershell
$py = '.tmp/sdk-venv/Scripts/python.exe'
$w = '.tmp/enemy-logic-exporter/fix'
& $py -B -m sdk.enemy_logic_exporter extract-all --output "$w/s1"      # 约 15 分钟
& $py -B -m sdk.enemy_logic_exporter player-view --models "$w/s1" --output "$w/s1p"
& $py -B -m sdk.enemy_logic_exporter census --models "$w/s1p" --baseline src/processed_data/enemy_battle_logic/models  # 与上版正式或完整 player-view 模型对比
& $py -B -m sdk.enemy_logic_exporter uncertainty --models "$w/s1p"     # 玩家战斗树中输入都已知后仍无法判定的条件
& $py -B -m sdk.enemy_logic_exporter publish --models "$w/s1p"
& $py -B -m src.site_data                                              # 四语网站 JSON，与模型一并提交
& $py -B -m unittest discover -s tests/sdk -t .
```

- 两项统计都要和上一轮对比：`census` 不带 `--baseline` 时 `unknownConditions` 等于各模型 `coverage.unknownConditions` 之和；`uncertainty` 的 `total.uncertain` 只看玩家战斗树。数字下降之外，还要抽查新恢复的公式与反编译、反汇编一致。
- `census --baseline` 中 `--models` 必须为完整 `player-view` 模型；`--baseline` 可全为已发布精简模型或全为上版完整 `player-view` 模型，但同一基线目录内不可混放两类模型。基线为精简模型时 `comparison` 为 `countsOnly`（失去绑定键，位点标为 `countOnly`，仅比净增减）；基线为完整模型时为 `positionsAndCounts`，按表内相对位置、资源、命令与参数槽跨版本配对（不使用绝对地址，原生地址仅作追溯），位点细分 `samePosition`（同一绑定下两侧各一条且同在当前视图）、`ambiguous`（同一绑定多条节点，需逐项核查）和 `unmatched`（一侧缺失或进出玩家战斗树）。**不能把 `unmatched` 或 `countOnly` 的减少（消失路径、截断下游、改名或缺少绑定键）当作条件已恢复**。
- 纯重构必须得到逐字节一致的模型；有意的语义变化要能逐条解释。
- 先用 `census` 找最大的类别，再看 `uncertainty` 的排行；后者只覆盖玩家战斗树，会漏掉生态、怪物间战斗等大类。
- 改了已被导入的模块后，正在运行的提取不会用到新代码，需要重启。
- 收尾前检查文档：命令、参数、默认路径、环境变量、依赖或输出有变化时，同步更新四份 SDK 文档（`sdk/README.md`、`sdk/docs/README.*.md`）与受影响的主 README 简介（见“维护边界”）。

### 为一个未知命令选择恢复方式

1. 读命令的 `onExecute`：helper 索引里有伪 C，x64 可用 Capstone 从 `PE` 直接反汇编。先判断它是“只读字段的组合”“调用 helper 后读字段”，还是依赖场景查询、物理射线、管理器查找、随机或循环。
2. 按下面的顺序选择，能在低层自动识别就不写专用配方：
   1. **自动识别**（不用改代码）：Extend 字段比较、伪 C 字段公式、x64 字段公式（含 helper 内联）、单次 Context 读取、x64 部分公式。提取后看模型 `leafRules[<命令>]` 的 `semanticStatus`、`inlinedHelpers`、`staticConstants` 与 `unknownPaths`，可以知道走了哪一层、哪条路径仍未知。
   2. **扩展 x64 识别器**：失败原因只是缺一条指令语义、一种位测试或一种常量来源时，在 `native_formula.py` 补上精确语义（见下一小节），同类命令会一起受益。
   3. **公共条件或规则**：多个怪物共用、语义需要人工核实的命令（例如按条件编号分派的 helper），写入 `common_conditions.py` 或 `data/rules.v1.json`。
   4. **怪物专用配方**：只属于一只怪物的命令，在 `monster/<id>.py` 用 `FIELD_CHECKS` 或 `recover_condition` 声明，常量放在文件头部并注明游戏版本。
   5. **玩家输入**：恢复出的新运行时键需要在 `player_view.py` 编译成输入，否则网页上仍是未知。新输入若依赖情境固定的键（如 `selected_target_key_type`），该键也必须作为输入暴露，否则分支永远不可达。
3. 不能做的事：把未核实的 helper 整体当成一个可设定的布尔输入；把缺少运行时值的比较默认为 0 或 false；为减少未知把条件写成固定值。

### 扩展 x64 识别器的规则

- 每条新支持的指令都要写出完整语义：读哪些操作数、写哪个寄存器的哪几位（32 位写入清零高位，8/16 位写入保留其余位）、标志位如何设置。拿不准就抛 `Unsupported`，让该路径保持未知。
- `Fatal` 只用于会改变程序状态或无法界定的情况（堆内存写入、路径过多、返回地址不平衡、无法解码）；部分模式不会把它们变成局部未知。
- 新的常量来源（如静态字段）必须能从原生字节证明取值，并把证明位置写进规则（参照 `staticConstants`）。只有名称或注释不算证据。
- helper 内联依靠真实寄存器状态，深度上限是 `MAX_CALL_DEPTH`；不要按名字白名单信任 helper。
- 虚函数只在“每个实现都直接返回常量”时展开；`VTABLE_METHODS_OFFSET` 与槽位换算是版本相关的布局，更新后要用一个已知类型的两个相邻槽重新核对（参照 `config.py` 注释）。当前本体 `cCheckDestinationRelation` 的 HIGH 特定地图区域物理回退已核实：沿同版 `checkRelation` 的 RIP 相对类型槽读取指针，并按 IL2CPP 元数据核实为 `app.Gm013_000`，支持按 `TERRAIN_CHARACTER` 原始射线命中列表及对象、组件有效性判断，缺失现场命中记录时保持未知；`isCurrentAcitonMoveSuccess` 的组件查找及其他无法核实类型（包括其他构建或未核实方法）继续保留未知。
- 合并模式（超过 `MAX_STEPS` 时启用）依赖 Windows x64 调用约定：调用返回后易失寄存器与标志无效。新增指令语义时，同时考虑它在合并模式下的状态比较（寄存器、调用者栈帧、标志、已绑定参数）。
- `REFERENCE_LOOKUPS` 只收“按键或模块定位另一个对象”的查找函数：先读完它的原生代码，确认它只是带校验地从管理器表中取对象、失败时返回空，并在注释里写明语义；返回对象之后的读取必须继续按原生指令执行和命名。计算数值、判断条件或有副作用的函数不能加入，也不能把它们的结果当成可设定的布尔输入。
- 验证：对 helper 索引中全部 `onExecute` 同时运行伪 C 与 x64 识别器，两者都成功时公式应一致（当前 66 条中 65 条一致，唯一差异是 x64 为无符号比较补上了非负条件，更精确）；再用完整与部分两种模式跑全部命令，确认没有未捕获的异常（未知寄存器、未知指令都应是 `Unsupported`）。行为变化补充 `tests/sdk/test_native_formula.py`，测试用手写机器码和假 PE，不依赖游戏文件。

### 游戏更新时的检查清单

1. `check-env`：确认 dump 出的 EXE、il2cpp dump、资源都来自更新后的游戏。
2. `resolve-symbols` 生成新 profile，处理 `moved`/`changed`/`review`；`migrate-evidence` 迁移证据，待复核行逐条核对（见“游戏更新与扩展”）。
3. 用 `analyze`、`requests`、`recover` 重新生成研究缓存（需要 Ghidra），用 `scheduler-slots` 重新生成调度槽证据。
4. `roster --write` 更新名单；新怪物用 `new-monster` 生成入口模块。
5. 核对 `shared/config.py` 的结构偏移（命令工作、目标模块、Extend 持有者等）与 `monster/<id>.py` 头部常量。x64 识别器按元数据中的字段名和偏移命名，字段偏移变化会自动跟随；入口寄存器约定、类继承检查 helper 与栈 cookie helper 来自 profile 符号，出现在 `changed` 中时要复核。
6. 全量提取后运行 `player-view`，再用 `census --models <本轮完整模型> --baseline <上版完整或正式模型>`、`uncertainty` 与上一版本对比：新出现的大类通常是新逻辑或识别器失效的位置；某类条件突然变多时，先查对应 helper 的字节是否变化，也不要把 `unmatched` / `countOnly` 的减少当成恢复。
7. 对比确认后运行 `publish`、`python -B -m src.site_data` 生成四语站点 JSON，再构建网页并在浏览器中检查（见“游戏更新后的维护顺序”第 7 步）。
8. 更新四份 SDK 文档（`sdk/README.md`、`sdk/docs/README.*.md`）与四份主 README 中受影响的步骤，再更新本文件中的统计数字。

### 网页标签约定

- 标签写玩家能直接读懂的短语，不放字段路径、优先级符号或括号里的规则说明；这些内容放进输入的 `hint`，网页在标签旁显示“?”按钮，点开后显示说明（`web/src/sites/enemy_battle_logic/MonsterPage.vue`）。例如“当前姿态”的 `hint` 解释专用状态、额外状态、普通站立状态三层的优先关系。
- 专有名词（怪物、部位、gimmick 等）只用 `*.msg.23.json` 中的官方名称；找不到时显示原类名或枚举名，并在 `hint` 里说明这是游戏内部名称，不自行翻译。
- 行为表计时器与变量用资源中的 `ExportValueName` 命名；资源未命名时用 GUID 前 8 位区分，完整 GUID、初始值、生命周期写在 `hint` 中。
- 标签也出现在树上的分支文字里（“<标签>：<选项>”“<标签>成立”），修改后要在浏览器中检查分支文字是否通顺。

## 玩家决策树绘制约定

每只怪物只有一棵树和一张画布，不拆分独立窗口：根节点为怪物，下一层按 `playerView.entries` 的 `group` 分组（与玩家战斗、与其他怪物、非战斗与生态、接入位置待核查的局部分支），再下一层是行为表入口，之后是条件、候选和动作。默认只展开普通战斗选招的前几层，其余就地展开。采用大纲式布局，父节点与第一分支对齐；SDK 标记为内部检查的条件画成小节点，不折叠进连线，以免未知检查使连线数量成倍增加。同一判断状态（节点、调用栈、动作后标记、情境输入与假设）只在首次出现处展开，其他位置画成虚线“同前”节点并可跳转。情境筛选只改变 `BattlePlayer` 引擎的输入，不修改 JSON。

## 技术图绘制约定

技术图由工具栏切换，用于核对原始子表。一个怪物的全部已恢复子表出现在同一张图中，以子表分组，共享子表只画一次。用固定版本的 elkjs（`web/package.json` 锁定 0.12.2）分层布局，先排列每个子表，再排列子表之间的调用关系；库随网站一起构建，打开技术图时才加载，不调用 CDN。跨表调用线从分组边框引出，标明实际调用节点和目标入口；精确节点 ID 仍保留在图数据中。普通实线为条件、调用与后续逻辑；虚线表示调用/动作保存的恢复位置。它是继续执行位置的说明，不是绕过被调用逻辑的执行边。不能将共享子表的所有结束节点连接到所有调用方，这会制造不存在的路径；实际返回由调用栈决定。
