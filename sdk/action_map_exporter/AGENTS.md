# 武器动作映射提取与维护

本目录是离线 Python SDK。输入为同一游戏导出的内存 dump EXE、IL2CPP JSON，以及 `MHWA_OBT-in-json/natives` 中转换后的 MOTBANK、MOTLIST、PFB、RCOL 和 USER JSON。入口为 `python -m sdk.action_map_exporter extract`，默认输出 `MHWA_OBT-in-json/ActionMap.json`。EXE 与 IL2CPP 用 `-e/-i` 或 `MHWS_EXE/MHWS_IL2CPP` 指定，不猜测安装路径。

## 维护边界

- 不运行游戏或 EXE，不注入或 Hook；EXE 只作为字节数据读取。
- SDK 与 `src`、`web` 只通过 JSON 交接，不能互相导入。不要依赖另一仓库的 Python 模块、PAK、Release list、原始 PFB/MOTBANK、REE-Lib 或 .NET。
- 调试输出与一次性脚本放在项目根目录 `.tmp`，不提交 EXE、IL2CPP、反汇编缓存。
- 输入由独立资源转换工具导出，本目录检查所需资源及其引用闭包。无关 PFB 失败或重复版本不阻断 ActionMap；只在实际解析所需 PFB 时检查版本歧义。必需根文件及任意层子 PFB 缺失、引用歧义与损坏格式必须在写出前报错，并指出缺失资源或候选文件及引用来源，不能使用旧文件静默兜底。
- Schema 在 `data/action-map-v2.schema.json`，生成端测试在 `tests/sdk/action_map`；`src/shared/action_values/action_map.py` 独立检查消费契约。两端字段、枚举和精确身份规则变化时同步维护。
- 只有直接游戏代码或资源证据支持的关系才能标记为 `proven`；推导关系保留 `derived` 或 `structural`。继承、运行时规则、未解析动作和条件均须保留，不能为提高覆盖率而升级证据等级。
- 动作、分支条件与弹体归属只按元数据和实际执行分支识别：追踪同对象到读取点的最终值，以及弹种选择和父子精确引用。播放与弹体路径须逐路径记录各自条件和证据级别，多路径表示可选分支，不能据同号或名称互相替代，也不能因合并提高推断级别（含 `native_shell_path` 时整体等级受 `shell_path_confidence` 约束）。词法猜测不能进入正式关系，不以覆盖率作为发布门槛。
- `relation_audit.py` 以 `-o` 指定的现有输出文件本身为差异基线，不会自动读取其他路径的旧表。无论是否有旧表，强校验都会阻断无效、非唯一或重复的身份，缺失 `resolutionMethods`，非弩弹误用 `weapon_gun_static_item_table`，词法推断方法，`motion_selection` 缺播放证据，以及 `native_shell_path` 的证据/条件冲突或等级不符；有旧表时还会对当前动作与目标仍存在的 `actionRelations` 阻断 `motionBranch`/`fieldWrite` 播放证据丢失，以及仍存活或记入 `unresolvedShellEntries` 的 `proven` 弹体路径丢失或降级。关系增删、移位、来源/角色/条件/置信度变化及未解析项增减仅作报告。强校验失败时不覆盖旧输出。
- 保持确定性排序与原子写出。生成失败时保留原输出；试导出且需对比差异与回归检查时，先将已审核的 `ActionMap.json` 复制到 `.tmp/` 下作为 `-o` 目标，确认变化后再生成正式表，不得靠删除旧表绕过检查。
- 同次生成只流式扫描一次 IL2CPP，保留精简的方法、继承、动作字段及全局函数地址索引，以及原生规则必需的少量类型记录。先用同源严格索引完成原生规则校验，再从内存选择动作方法；禁止为规则校验与动作扫描分别完整读取 metadata，不把完整 dump 载入内存或增加跨运行磁盘缓存。

## 游戏更新

1. 转换新版资源并复制进项目，使用同一更新后的 EXE 和 IL2CPP 重建 ActionMap。
2. 碰撞规则中的版本常量必须由 `shared/native_validation.py` 和 `data/native_rules.v1.json` 核对。运行时按同构建 IL2CPP 声明类型、去后缀签名、字段/枚举、实际调用及 RIP 引用定位；绝对地址、本版字节与本版偏移不作跨构建选择键或回退。难以自动重定位的版本证据集中维护并列明复核依据与失败处理，导出 JSON 中的地址字段仅作证据记录、不作定位逻辑。完整指令、被调方身份、引用表、布局或枚举变化时先复核原生代码。不能只刷新证明以绕过检查，也不能因所有 ID 仍存在就认定规则有效。
3. 审阅自动差异报告中的重要关系差异、有效新增、移除和待查项，对比关系、条件、证据等级、未解析项和统计，再对照实际 RCOL，按 scope、RCOL 路径、requestSet ID、key hash 和源序号核对工作簿使用的绑定。地址移动与业务规则改变分开判断；结构或已审核原生规则失效时须复核并更新规则。
4. 运行相关 SDK 与消费者测试，实际导出 `WeaponActionValues.xlsx`；其他技能、怪物 JSON 由各自 SDK 更新。
5. 命令或参数变化时同步更新 `sdk/README.md`、`sdk/docs/README.zh-Hans.md`、`sdk/docs/README.ja.md`、`sdk/docs/README.zh-Hant.md` 及四份主 README 的相关入口。
