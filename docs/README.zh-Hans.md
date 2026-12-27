<div align="center">

# MHWS-in-json

[日本語](README.ja.md) | [English](../README.md) | [繁體中文](README.zh-Hant.md) | 简体中文

</div>

> [!IMPORTANT]
> 需要《怪物猎人荒野：凌越》的数据库吗？请参阅 <https://github.com/dzxrly/MHWS-in-json/blob/MHWAOBT/docs/README.zh-Hans.md>。

将仓库中的 MHWS JSON 数据转换为 Excel 工作簿和发布压缩包。JSON 目录结构参考 [eigeen/mhws-data-dump-scripts](https://github.com/eigeen/mhws-data-dump-scripts) 和 [dtlnor/MHWs-in-json](https://github.com/dtlnor/MHWs-in-json)。

<div align="center">

<a href="https://github.com/dzxrly/PyREUser3">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-dark.svg">
    <img alt="Powered by PyREUser3" src="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-light.svg">
  </picture>
</a>

</div>

## 网站

[打开网站](https://mhws-info.eggtargaryen.com/)

- **任务信息**：按分类、星级与历战状态筛选或搜索，列表与各分类均按星级从高到低排列。每个任务有独立页面，可查看目标血量分布、不同状态与人数等条件下的战斗倍率与报酬。
- **怪物行动逻辑**：共 34 只大型怪物，变种各有独立页面。提供可按距离、角度和状态筛选的出招决策树（支持搜索与导出 SVG），以及原始流程图与动作名称对照表。普通战斗选招与尚未证实上游调度的局部入口分开列出。特殊应对判断涵盖特定绳索悬挂/摆荡动作、目标附近的导航情况或指定战斗区边界分隔等场景，后续行为按各怪原表执行。位置引用异常或场景信息不足时保持未知并保留两条分支。
- **技能效果数值**：查看每个技能在各等级下的效果数值、计算方式与生效条件，支持按类别筛选和关键词搜索。每个技能有独立页面，附带适用情形与代码依据。
- **武器动作值**：覆盖全部 14 种武器与弹药，可按武器切换并搜索动作名。列出各命中判定的动作值、固定属性及数值（“—”表示未指定固定属性）、固定伤害、眩晕值、属性／异常／部位破坏倍率、固定异常种类及原始值（保留 `0`，“—”表示未指定，与倍率及实际触发概率和伤害区分）与判定说明。单判定与多判定动作均使用整宽吸附组头。
- **弩弹数据**：按弹种比较重弩炮与轻弩炮默认单次命中的物理动作值与倍率（动作值不等于实际伤害），并将命中攻击力加算单列展示；原始参数表同时列出固定异常种类及原始值（保留 `0`，“—”表示未指定，与倍率及实际触发概率和伤害区分）。距离图支持调整「弹道强化」等级与命中距离，区分实际最佳距离与准星提示范围。
- **自动配装器**按目标技能和最低等级搜索配装，武器与技能长列表支持输入关键词筛选。默认搜索完整护石池（只包含合法组合）、假定装饰品充足并最多返回 200 套配装，结果上限与装饰品库存均可调整。你可以往“我的护石”中添加固定护石和自定义随机护石，添加随机护石时会自动筛选能同时出现的孔位、技能和等级，勾选“允许非法组合”后也可保存池外护石。池外护石仅在“仅使用我的护石”且该条目被勾选时参与配装，个人设置保存在当前浏览器中。

## 运行

```powershell
python -m pip install -r requirements.txt
python main.py
```

在根目录的 [config.py](../config.py) 中设置路径和语言。`GAME_VERSION` 表示技能说明所依据的已核对游戏构建，`VERSION` 控制发布包命名。入口不接收命令行参数，结果写入 `output/`。导出失败时保留上一次输出。测试命令为 `python -B -m tests`。

## 代码结构

```text
main.py, config.py           # 入口与设置
MHWS-in-json/                # 源 JSON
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

源数据变化后，运行 `python -m src.site_data` 重新生成静态 JSON。导出时解析各语言的游戏文本，按 `src/site_data/data/<语言前缀>/<模块>/` 写出，网站通过 `/data/<语言前缀>/<模块>/` 读取。体积较大的怪物图数据按怪物存放在数据目录的 `enemy_battle_logic/<enemyId>/`，由各语言版本共用。配装器的共享规则与分语言名称分别写入同一数据目录下的 `equipment_builder/data.json` 和 `<locale>/equipment_builder/index.json`。测试会逐个比较已提交的 JSON 与重新生成的结果。使用 Node.js 22.12 或更新版本，先运行 `npm --prefix web ci`，再运行 `npm --prefix web run build`，即可独立构建网站并检查 TypeScript 类型。

构建将多语言预渲染页面、`sitemap.xml` 和 `robots.txt` 写入 `web/dist/`。各语言页面包含规范链接和对应语言版本的链接。换域名时，在构建前将 `SITE_ORIGIN` 设为新站点的源地址，例如 `https://example.com`。预览部署可设置 `MHWS_SITE_PREVIEW=1` 生成限制抓取的规则。研究预览数据会自动启用这些规则。

## 发布压缩包

数据库压缩包和网站从同一提交发布。维护者在 **Actions → Publish database and website → Run workflow** 中选择 `main`，手动运行一次即可。`stage_only` 默认为 `false`；设为 `true` 时仍部署网站，数据库压缩包与 `release.json` 仅在 Actions artifact 中保留 3 天。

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

`MHWS-in-json_<版本>.zip` 包含源 JSON，与工作簿分开打包。`Enums_Internal.json` 中的 `_Fixed` ID 可能为负，按原值与资源表匹配即可。

## 项目工具

`sdk/` 下的离线工具读取游戏文件并输出静态 JSON。`python -m sdk` 打开提取菜单，也可以查看单独生成网站数据和技能工作簿的命令。它包含以下功能：

- 怪物行动逻辑（`sdk.enemy_logic_exporter`）：从游戏文件中提取怪物行动逻辑，生成行动图网页使用的 JSON。`src/processed_data/enemy_battle_logic/models` 中的 34 份模型保留未知分支的标记。
- 技能效果（`sdk.skill_effect_exporter`）：找出原生代码中使用每个技能的函数并按等级求值，生成 `SkillDetails.xlsx` 使用的技能效果链路 JSON。
- 武器动作映射（`sdk.action_map_exporter`）：用匹配的 dump 和转换后的 JSON 生成 `MHWS-in-json/ActionMap.json`，为 `WeaponActionValues.xlsx` 提供动作名称。

SDK 需要使用者提供从内存 dump 出的游戏 EXE（如 `MonsterHunterWilds_dump.exe`）和 REFramework `il2cpp_dump.json`，不记录游戏版本。环境搭建（`sdk/setup_env.ps1`）与用法见 [SDK 使用说明](../sdk/docs/README.zh-Hans.md)。只重新生成网站或表格时不需要 SDK。

## 数据说明

- `SkillDetails.xlsx`：每行是一个技能在某一等级的一个效果，列出数值、作用对象、计算方式、生效条件和单位。数值按“只装备该技能”求得；随情形变化的数值按情形分行列出。“技能”概览表保留映射源 ID，有明确映射目标的在“映射技能”列链接到目标行（标为“见映射技能”），仅存在资源关联的标为“仅资源关联”。
- `MissionData.xlsx`：每个任务完成条件占一行。`SoloHealth` 列出可能的初始单人最大血量，计入任务难度、随机血量档位和 Legendary 倍率。
- `WeaponActionValues.xlsx` 需要 `MHWS-in-json/ActionMap.json`。使用同构建输入运行 `python -m sdk.action_map_exporter extract` 即可重建，也可通过 `MHWS_ACTION_MAP_PATH` 指定其他文件。映射沿真实播放与触发阶段保留共享判定、条件与证据级别，弱词法匹配不发布为动作。`MappingNameSource` 表示显示名称取自哪里，`MappingConfidence` 表示映射依据的证据级别。`MappingCondition` 记录已核实的条件，如斩击方向、模式与阶段、关联轨道条件（蓄力等级、真·蓄力斩第二段是否强化、蚀攻衣装是否生效），以及弹体各自的触发条件。同一条 `shell_path` 中的条件要同时满足，多条 `shell_path` 表示可选路径。不要把受条件约束的攻击当作必定同时命中。未知或未匹配项留空。
- `graphic_preset.xlsx`：`StreamingMeshLimit` 独立工作表按源顺序保留记录，包括相同阈值与 `0`。
