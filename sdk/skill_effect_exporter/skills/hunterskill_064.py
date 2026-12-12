"""HunterSkill_064 精神抖擞: extraction steps, meanings of its shown effect values, notes."""

SKILL_ID = "HunterSkill_064"

OVER_LIMIT = {
    "levels": [4, 5],
    "note": "Lv.4、Lv.5 时，消耗耐力后解除效果的时间阈值分别延长至 3 秒、4 秒。",
    "values": {
        "isCanDeactiveKonshin：PlayerSkillParam._Konshin_MaxUseStaminaTime": [
            {
                "applies": "",
                "situation": "_KonshinStaminaUseTime < 2.0",
                "values": {"4": None, "5": None},
            },
            {
                "applies": "",
                "situation": "_KonshinStaminaUseTime >= 2.0",
                "values": {"4": None, "5": None},
            },
        ]
    },
    "evidence": "cHunterSkill.isCanDeactiveKonshin 在 Lv.4/5 将 _KonshinStaminaUseTime 与 PlayerSkillParam._Konshin_MaxUseStaminaTimeLv4、_Konshin_MaxUseStaminaTimeLv5 比较。两条以 2.0 为界的布尔结果不再适用。getSkillKonshin_CriricalAdd 与 getSkillKonshin_DamageRate 依赖 SkillData。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillKonshin_CriricalAdd": {
        "效果": "会心率加算",
        "作用于": "会心率",
        "计算": "加算（SkillData 槽 0），并入会心率汇总",
        "条件": "耐力槽全满维持一段时间后（游戏说明）",
        "单位": "%",
        "依据": "cHunterSkill.getCalcCriticalAdd",
    }
}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(SKILL_ID)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID)
