<div align="center">

# MHWS-in-json

[English](../README.md) | 简体中文 | [日本語](README.ja.md) | [繁體中文](README.zh-Hant.md)

</div>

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

从网站根地址打开时，网站优先采用上次手动选择的语言，其次匹配浏览器语言。无匹配时使用简体中文。可以用右上角的菜单切换语言，继续查看当前的任务、怪物、技能或武器。[打开网站](https://mhws-info.eggtargaryen.com/)

[简体中文](https://mhws-info.eggtargaryen.com/zh-hans/) · [English](https://mhws-info.eggtargaryen.com/en/) · [日本語](https://mhws-info.eggtargaryen.com/ja/) · [繁體中文](https://mhws-info.eggtargaryen.com/zh-hant/)

- 怪物行动逻辑：每只怪物的出招决策树，可按距离、角度和状态筛选。共 34 只怪物，变种各有独立页面。
- 技能效果数值：每个技能在各等级下的效果数值与生效条件。

全部任务和各游戏内分类的任务卡片都按星级从高到低排列。每个任务有独立网址，可以查看各目标的血量分布、不同状态与人数下的战斗倍率，以及任务报酬。动作值表可按武器查询，动作值右侧列出该命中判定的固定属性及数值。“—”表示该判定未指定固定属性。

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
  site_data/                 # 四语网站数据，生成的 data/ 随代码提交
sdk/                         # 读取游戏文件的离线 SDK
  enemy_logic_exporter/      # 怪物行动逻辑
    shared/  data/  monster/ #   公共代码、规则与证据、每只怪物一个模块
  skill_effect_exporter/     # 技能效果数值
    shared/  skills/         #   原生代码模拟与流程、每个技能一个模块
  action_map_exporter/       # ActionMap v2
web/                         # Vue + TypeScript 网站，使用 Vite 构建
tests/
```

源数据变化后，运行 `python -m src.site_data` 重新生成静态 JSON。导出时解析各语言的游戏文本，按 `src/site_data/data/<语言前缀>/<模块>/` 写出，网站通过 `/data/<语言前缀>/<模块>/` 读取。体积较大的怪物图数据按怪物存放在数据目录的 `enemy_battle_logic/<enemyId>/`，四语共用。测试会逐个比较已提交的 JSON 与重新生成的结果。使用 Node.js 22.12 或更新版本，先运行 `npm --prefix web ci`，再运行 `npm --prefix web run build`，即可独立构建网站并检查 TypeScript 类型。

构建将四语预渲染页面、`sitemap.xml` 和 `robots.txt` 写入 `web/dist/`。各语言页面包含规范链接和对应语言版本的链接。换域名时，在构建前将 `SITE_ORIGIN` 设为新站点的源地址，例如 `https://example.com`。预览部署可设置 `MHWS_SITE_PREVIEW=1` 生成限制抓取的规则。研究预览数据会自动启用这些规则。

## 发布压缩包

数据库压缩包和网站从同一提交发布。维护者在 **Actions → Publish database and website → Run workflow** 中选择 `main`，手动运行一次即可。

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

`enemy_battle_logic.json` 和 `skill_details.json` 分别包含怪物行动逻辑和技能效果的完整加工数据。四语网站 JSON 由 `python -m src.site_data` 单独生成。

`MHWS-in-json_<版本>.zip` 包含源 JSON，与工作簿分开打包。

## 项目工具

`sdk/` 下的离线工具读取游戏文件并输出静态 JSON。`python -m sdk` 打开提取菜单，也可以查看单独生成网站数据和技能工作簿的命令。它包含以下功能：

- 怪物行动逻辑（`sdk.enemy_logic_exporter`）：从游戏文件中提取怪物行动逻辑，生成行动图网页使用的 JSON。`src/processed_data/enemy_battle_logic/models` 中的 34 份模型保留未知分支的标记。
- 技能效果（`sdk.skill_effect_exporter`）：找出原生代码中使用每个技能的函数并按等级求值，生成 `SkillDetails.xlsx` 使用的技能效果链路 JSON。
- 武器动作映射（`sdk.action_map_exporter`）：用匹配的 dump 和转换后的 JSON 生成 `MHWS-in-json/ActionMap.json`，为 `WeaponActionValues.xlsx` 提供动作名称。

SDK 需要使用者提供从内存 dump 出的游戏 EXE（如 `MonsterHunterWilds_dump.exe`）和 REFramework `il2cpp_dump.json`，不记录游戏版本。环境搭建（`sdk/setup_env.ps1`）与用法见 [SDK 使用说明](../sdk/docs/README.zh-Hans.md)。只重新生成网站或表格时不需要 SDK。

## 数据说明

- `SkillDetails.xlsx`：每行是一个技能在某一等级的一个效果，列出数值、作用对象、计算方式、生效条件和单位。数值按“只装备该技能”求得；随情形变化的数值按情形分行列出。
- `MissionData.xlsx`：每个任务完成条件占一行。`SoloHealth` 列出可能的初始单人最大血量，计入任务难度、随机血量档位和 Legendary 倍率。
- `WeaponActionValues.xlsx` 需要 `MHWS-in-json/ActionMap.json`，可使用同版本输入运行 `python -m sdk.action_map_exporter extract` 重新生成，或通过 `MHWS_ACTION_MAP_PATH` 指定其他文件。`MappingNameSource` 表示显示名称取自哪里，`MappingConfidence` 表示动作与命中判定之间的映射有何种程度的依据。未匹配到的动作 `MappingName` 留空。
