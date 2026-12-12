"""HunterSkill_030 拔刀术【力】: extraction steps, meanings of its shown effect values, notes."""

from ..config import GAME_VERSION

SKILL_ID = "HunterSkill_030"

OVER_LIMIT = {
    "levels": [4, 5],
    "note": "Lv.4、Lv.5 的拔刀攻击分别增加 15、20 点基础攻击力，眩晕值按武器基值的 140%、200% 计算。",
    "values": {
        "getSkillBattoPowerStunadd": [
            {"applies": "", "situation": "", "values": {"4": 0, "5": 0}},
            {
                "applies": "【大剑、单手剑、双刀、太刀、弓】",
                "situation": "",
                "values": {"4": 28, "5": 40},
            },
            {
                "applies": "【大锤、狩猎笛、重弩、轻弩】",
                "situation": "",
                "values": {"4": 14, "5": 20},
            },
            {
                "applies": "【长枪、铳枪、斩击斧、盾斧、操虫棍】",
                "situation": "",
                "values": {"4": 35, "5": 50},
            },
        ],
        "getSkillBattoPowerAttackAdd": [
            {"applies": "", "situation": "", "values": {"4": 15, "5": 20}}
        ],
    },
    "evidence": "cHunterSkill.getSkillBattoPowerAttackAdd 取 PlayerSkillParam._BattoPowerData[20,21]。getSkillBattoPowerStunadd 取 [22,23] 乘 0.01，再乘各武器对应的 [6..19]，无对应武器时乘 0。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillBattoPowerStunadd": {
        "效果": "拔刀攻击眩晕值加算",
        "作用于": "拔刀攻击的眩晕值",
        "计算": "加算；按武器取不同数据",
        "条件": "拔刀攻击（游戏说明）",
        "单位": "点",
        "依据": "cHunterSkill.startBttoWaza（按技能等级）",
    },
    "getSkillBattoPowerAttackAdd": {
        "效果": "拔刀攻击基础攻击力加算",
        "作用于": "拔刀攻击的基础攻击力",
        "计算": "加算",
        "条件": "拔刀攻击（游戏说明）",
        "单位": "点",
        "依据": "cHunterSkill.startBttoWaza（按技能等级）",
    },
}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


# Functions using this skill that are recorded as links but not evaluated:
# (type, method, the evidence that they give the skill no shown value).
SKIPPED_FUNCTIONS = [
    (
        "app.cHunterSkill",
        "update",
        f"{GAME_VERSION} 的 --all-links 对照覆盖 2 条链路、84 个等级与参数组合。与常规提取逐行对照，这些链路没有增加本技能可展示的效果。",
    ),
]


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(SKILL_ID, SKIPPED_FUNCTIONS)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID, SKIPPED_FUNCTIONS)
