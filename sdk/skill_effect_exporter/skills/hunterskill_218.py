"""HunterSkill_218 刃鳞增装: extraction steps, meanings of its shown effect values, notes."""

from ..config import GAME_VERSION

SKILL_ID = "HunterSkill_218"

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkill218AttackRate_Gun": {
        "效果": "攻击力倍率（弩炮）",
        "作用于": "攻击力",
        "计算": "乘算",
        "条件": "调用处未追踪到",
        "单位": "倍",
    },
    "getSkill218AttackRate_Bow": {
        "效果": "攻击力倍率（弓）",
        "作用于": "攻击力",
        "计算": "乘算",
        "条件": "调用处未追踪到",
        "单位": "倍",
    },
    "beginSkill217or→cHunterWp11Handling.<Skill218BottleNum>k__BackingField：_Skill218or217AddDataPack": {
        "效果": "弓瓶追加数量",
        "作用于": "弓的 Skill218BottleNum",
        "计算": "从 _Skill218or217AddDataPack 读取数量并写入当前弓的状态字段",
        "条件": "cHunterWp11Handling.beginSkill217or218 发动时",
        "单位": "瓶",
        "依据": "cHunterWp11Handling.beginSkill217or218 写入 <Skill218BottleNum>k__BackingField。",
    },
    "beginSkill217or→cHunterWp11Handling._Skill218or217Timer：_Skill217or218_MaxTime": {
        "效果": "刃鳞增装持续时间（弓）",
        "作用于": "弓的 _Skill218or217Timer",
        "计算": "将计时器设为 _Skill217or218_MaxTime",
        "条件": "cHunterWp11Handling.beginSkill217or218 发动时",
        "单位": "时间（游戏内部单位）",
        "依据": "cHunterWp11Handling.beginSkill217or218 写入 _Skill218or217Timer。",
    },
    "beginSkill217or→cHunterWpGunHandling.<Skill218AdditionalShellMaxNum>k__BackingField：_Skill218or217AddDataPack": {
        "效果": "追加弹数上限",
        "作用于": "弩炮状态 Skill218AdditionalShellMaxNum",
        "计算": "设为该值（按武器取不同数据）",
        "条件": "技能效果开始时",
        "单位": "发",
        "依据": "cHunterWpGunHandling.beginSkill217or218",
    },
    "beginSkill217or→cHunterWpGunHandling._Skill218or217Timer：_Skill217or218_MaxTime": {
        "效果": "效果持续时间",
        "作用于": "弩炮状态 _Skill218or217Timer",
        "计算": "设为该值",
        "条件": "技能效果开始时",
        "单位": "时间（游戏内部单位）",
        "依据": "cHunterWpGunHandling.beginSkill217or218",
    },
}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


# Functions using this skill that are recorded as links but not evaluated:
# (type, method, the evidence that they give the skill no shown value).
SKIPPED_FUNCTIONS = [
    (
        "app.cHunterWpGunHandling",
        "doOnHit_AttackPre",
        f"{GAME_VERSION} 的 --all-links 对照覆盖 2 条链路、516 个等级与参数组合。与常规提取逐行对照，这些链路没有增加本技能可展示的效果。",
    ),
]


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(SKILL_ID, SKIPPED_FUNCTIONS)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID, SKIPPED_FUNCTIONS)
