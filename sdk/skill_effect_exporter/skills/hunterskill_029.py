"""HunterSkill_029 拔刀术【技】: extraction steps, meanings of its shown effect values, notes."""

from ..config import GAME_VERSION

SKILL_ID = "HunterSkill_029"

OVER_LIMIT = {
    "levels": [4, 5],
    "note": "Lv.4、Lv.5 的拔刀判定时间分别延长至 13、16，发动后的持续时间分别延长至 5、7。",
    "values": {
        "getSkillBattoWazaPreAttackTime": [
            {"applies": "", "situation": "", "values": {"4": 13, "5": 16}}
        ],
        "getSkillBattoActiveTime": [
            {"applies": "", "situation": "", "values": {"4": 5, "5": 7}}
        ],
    },
    "evidence": "cHunterSkill.getSkillBattoWazaPreAttackTime 和 getSkillBattoActiveTime 分别取 PlayerSkillParam._BattoWazaData 的 [2,4] 和 [3,5]。getSkillBattoWazaCritiicalAdd 依赖 SkillData 槽 0。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillBattoWazaCritiicalAdd": {
        "效果": "会心率加算",
        "作用于": "会心率",
        "计算": "加算（SkillData 槽 0），并入会心率汇总",
        "条件": "拔刀攻击（游戏说明）",
        "单位": "%",
        "依据": "cHunterSkill.getCalcCriticalAdd",
    },
    "getSkillBattoWazaPreAttackTime": {
        "效果": "拔刀判定时间",
        "作用于": "技能状态 _BattoWazaInfo._PreAttackTimer",
        "计算": "设为该值",
        "条件": "开始拔刀动作时写入；计时结束前的攻击视为拔刀攻击（推测，未核实）",
        "单位": "时间（游戏内部单位）",
        "依据": "cHunterSkill.beginSkillBattoWazaPreAttackTime 将返回值写入 _BattoWazaInfo._PreAttackTimer。",
    },
    "getSkillBattoActiveTime": {
        "效果": "拔刀术发动持续时间",
        "作用于": "技能状态 _BattoWazaInfo._Timer 与 _MaxTimer",
        "计算": "开始计时时将两个字段设为该值",
        "条件": "beginSkillBattoWaza 发动时",
        "单位": "时间（游戏内部单位）",
        "依据": "cHunterSkill.beginSkillBattoWaza 调用 getSkillBattoActiveTime 后写入持续时间。",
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
