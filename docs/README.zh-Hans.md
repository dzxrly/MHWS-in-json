<div align="center">

# MHWA-in-json

[日本語](README.ja.md) | [English](../README.md) | [繁體中文](README.zh-Hant.md) | 简体中文

</div>

将仓库中《怪物猎人荒野：凌越》公开测试版的 JSON 数据转换为 Excel 工作簿和发布压缩包。JSON 目录结构参考 [eigeen/mhws-data-dump-scripts](https://github.com/eigeen/mhws-data-dump-scripts) 和 [dtlnor/MHWs-in-json](https://github.com/dtlnor/MHWs-in-json)。

<div align="center">

<a href="https://github.com/dzxrly/PyREUser3">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-dark.svg">
    <img alt="Powered by PyREUser3" src="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-light.svg">
  </picture>
</a>

</div>

## 网站

[打开网站](https://mhwa-info.eggtargaryen.com/)

- **任务信息**：按分类、星级与历战状态筛选或搜索，列表与各分类均按星级从高到低排列。每个任务有独立页面，可查看目标血量分布、不同状态与人数等条件下的战斗倍率与报酬。大师等级任务用 M★ 标示星级。可按战斗状态查看任务中大型怪物的部位肉质，含伤口、弱点和隐藏部位。仅在数值有差异时显示「对比默认肉质」。
- **怪物行动逻辑**提供 5 只大型怪物的出招决策树、原始流程图和动作名称对照表，变种各有独立页面。决策树可按距离、角度和状态筛选，支持搜索和导出 SVG。尚未确认接入位置的局部入口会标明待核查。根据测试版战斗音乐推定的条目保留原始 `DUMMY` 或 `EM` 编号，详情页标明缺失行动逻辑。暂无名称的条目同时显示音乐键对应的编号，护龙名称沿用本体的命名方式。节点“目标猎人是否需要特殊应对”按首目标、绳索悬挂或摆荡动作、导航查询及特殊区域条件判断。结果为真时开启该状态，缺少场景信息时保留两支，具体后续由怪物分支决定。
- **技能效果数值**：查看每个技能在各等级下的效果数值、计算方式与生效条件，支持按类别筛选和关键词搜索。每个技能有独立页面，附带适用情形与代码依据。技能名缺失或已拒用时显示技能 ID，已拒用的说明不予展示；`FullText.xlsx` 保留拒用文本。
- **武器动作值**：覆盖全部 14 种武器与弹药，可按武器切换并搜索动作名。沿用静态映射按不同判定路径呈现适用条件与帧区间（区分投射物的触发帧与命中帧，并明确标出未知条件），同时列出各命中的源动作值（`_Attack`）、固定属性及数值（“—”表示未指定固定属性）、固定异常类型及原始数值（0 与未设置的“—”不同，并非触发概率或总伤害）、固定伤害、眩晕值、属性／异常／部位破坏倍率。每条判定列出增幅标记与充能，另按武器列出条件修正。只有单条判定的动作也同样显示组标题。
- **弩弹数据**：按弹种对照重弩炮与轻弩炮单次命中的物理动作值与倍率（数值不等于实际扣血量），将命中追加攻击力单列展示，并列出固定异常类型及原始数值（0 与未设置的“—”不同，并非触发概率或总伤害）。一维距离图支持切换「弹道强化」等级并指定命中距离，区分最佳射程的实际判定与准星提示范围。

## 运行

```powershell
python -m pip install -r requirements.txt
python main.py
```

在根目录的 [config.py](../config.py) 中设置路径和语言。`GAME_VERSION` 表示技能说明所依据的已核对游戏构建，`VERSION` 控制发布包命名。入口不接收命令行参数，结果写入 `output/`。导出失败时保留上一次输出。测试命令为 `python -B -m tests`。

## 代码结构

```text
main.py, config.py           # 入口与设置
MHWA_OBT-in-json/                # 源 JSON
src/
  database/                  # 数据库工作簿
  processed_data/            # 后处理工作簿与 JSON；怪物行动模型
  shared/                    # 源数据、文本、RCOL、Excel 和日志工具
  pipeline/                  # 导出、校验、打包和发布
  site_data/                 # 多语言网站数据，生成的 data/ 随代码提交
sdk/                         # 读取游戏文件的离线 SDK
  enemy_logic_exporter/      # 怪物行动逻辑
    shared/  data/  monster/ #   公共代码、规则与证据、每只怪物一个模块
  skill_effect_exporter/     # 技能效果数值
    shared/  skills/         #   原生代码模拟与流程、每个技能一个模块
  action_map_exporter/       # ActionMap v2
web/                         # Vue + TypeScript 网站，使用 Vite 构建
tests/
```

源数据变化后，运行 `python -m src.site_data` 重新生成静态 JSON。导出时解析各语言的游戏文本，按 `src/site_data/data/<语言前缀>/<模块>/` 写出，网站通过 `/data/<语言前缀>/<模块>/` 读取。体积较大的怪物图数据按怪物存放在数据目录的 `enemy_battle_logic/<enemyId>/`，由各语言版本共用。测试会逐个比较已提交的 JSON 与重新生成的结果。推荐使用与 CI 同版的 Node.js 26，先运行 `npm --prefix web ci`，再运行 `npm --prefix web run build`，即可独立构建网站并检查 TypeScript 类型。

构建将多语言预渲染页面、`sitemap.xml` 和 `robots.txt` 写入 `web/dist/`。各语言页面包含规范链接和对应语言版本的链接。换域名时，在构建前将 `SITE_ORIGIN` 设为新站点的源地址，例如 `https://example.com`。预览部署可设置 `MHWS_SITE_PREVIEW=1` 生成限制抓取的规则。研究预览数据会自动启用这些规则。

## 发布压缩包

数据库压缩包和网站从同一提交发布。维护者在 **Actions → Publish database and website → Run workflow** 中手动选择 `MHWAOBT` 运行，发布为独立的 `mhwa-obt-*` 预发布。

`DATABASE_<语言>_<版本>.zip` 每种语言一份，包含该语言的数据库工作簿：

```text
AmuletCollection.xlsx
EquipCollection.xlsx
EquipRecipeCollection.xlsx
FullText.xlsx
ItemDataCollection.xlsx
MissionData.xlsx
SkillCollection.xlsx
WeaponActionValues.xlsx
```

`PROCESSED_DATA_<版本>.zip` 包含后处理数据，仅提供简体中文版：

```text
Bowgun_Custom.xlsx
EnemyActionNames.xlsx
HeavyBowgun.xlsx
LightBowgun.xlsx
SkillDetails.xlsx
amulet_pool.json
enemy_battle_logic.json
graphic_preset.xlsx
skill_details.json
skill_pool.json
```

`enemy_battle_logic.json` 和 `skill_details.json` 分别包含怪物行动逻辑和技能效果的完整加工数据。多语言网站 JSON 由 `python -m src.site_data` 单独生成。

`MHWA_OBT-in-json_<版本>.zip` 包含源 JSON，与工作簿分开打包。`Enums_Internal.json` 中的 `_Fixed` ID 可能为负，按原值与资源表匹配即可。

## 项目工具

`sdk/` 下的离线工具读取游戏文件并输出静态 JSON。`python -m sdk` 打开提取菜单，也可以查看单独生成网站数据和技能工作簿的命令。它包含以下功能：

- 怪物行动逻辑（`sdk.enemy_logic_exporter`）：从游戏文件中提取怪物行动逻辑，生成行动图网页使用的 JSON。`src/processed_data/enemy_battle_logic/models` 中的 5 份模型保留未知分支的标记。
- 技能效果（`sdk.skill_effect_exporter`）：找出原生代码中使用每个技能的函数并按等级求值，生成 `SkillDetails.xlsx` 使用的技能效果链路 JSON。
- 武器动作映射（`sdk.action_map_exporter`）：沿用原入口读取静态资源（含重新导出的 OBT MOTLIST JSON）与同版 dump，仅输出 `MHWA_OBT-in-json/ActionMap.json`，供 `WeaponActionValues.xlsx` 与网站使用。

SDK 需要使用者提供从内存 dump 出的游戏 EXE（如 `MonsterHunterWilds_dump.exe`）和 REFramework `il2cpp_dump.json`，不记录游戏版本。环境搭建（`sdk/setup_env.ps1`）与用法见 [SDK 使用说明](../sdk/docs/README.zh-Hans.md)。只重新生成网站或表格时不需要 SDK。

## 数据说明

- `SkillDetails.xlsx`：每行是一个技能在某一等级的一个效果，列出数值、作用对象、计算方式、生效条件和单位。数值按“只装备该技能”求得；随情形变化的数值按情形分行列出。 “未列出”收录 OBT 原表缺失的技能编号。有原生链路的技能按探测等级 Lv.1–5 取值，正式等级上限未知。缺少已核实名称时，保留技能编号、原生方法名或字段名。`SkillDetails.xlsx` 与网站技能页还会标出按原生代码确认的超限等级（仅有阈值时并未确定最高等级），当前 OBT 原表未提供解锁配置。未取得的超限数值显示“数值被隐藏”，不适用情形保留原空位；这与原表未收录技能所用的探测等级为独立概念。“技能”表的“映射技能”列可点击直达游戏代码映射的目标技能，与来自资源表的“打开技能”相区分。
- `MissionData.xlsx`：每个任务完成条件占一行。`SoloHealth` 列出可能的初始单人最大血量，计入任务难度、随机血量档位和 Legendary 倍率。
- `WeaponActionValues.xlsx` 与网站读取 `MHWA_OBT-in-json/ActionMap.json`。使用同构建 dump 与重新导出的 MOTLIST JSON 等静态资源运行 `python -m sdk.action_map_exporter extract` 即可重建，也可通过 `MHWS_ACTION_MAP_PATH` 指定其他文件。映射沿真实播放与触发阶段保留共享判定、条件与证据级别，弱词法匹配不发布为动作。`动画判定路径` 工作表中每条动画判定路径独立一行，按 `来源行` 链接可回到武器表。`requestSetID` 与 `_Attack` 为原判定值，`命中起始帧`、`命中结束帧` 与 `投射物触发帧` 分列展示，同一动作不同路径的数值不要直接相加。`MappingNameSource` 表示显示名称取自哪里，`MappingConfidence` 表示映射依据的证据级别。`MappingCondition` 记录已核实的条件，如方向、模式与阶段、动画判定路径，以及弹体各自的触发条件。同一条 `shell_path` 中的条件要同时满足，多条 `shell_path` 表示可选路径。不要把受条件约束的攻击当作必定同时命中。未知或未匹配项留空。
- `graphic_preset.xlsx`：`StreamingMeshLimit` 作为独立工作表按源顺序保留网格质量、两种最低细节层次与显存上下阈值，不再仅凭单一 LOD 匹配预设。
