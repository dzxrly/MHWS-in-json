"""HunterSkill_189 束缚耐性: extraction steps, meanings of its shown effect values, notes."""

SKILL_ID = "HunterSkill_189"

OVER_LIMIT = {
    "levels": [],
    "note": "技能超限后，束缚判定触发减伤时，接下来的 20 秒内受到的伤害减半。",
    "values": {},
    "evidence": "束缚判定进入超限分支时，cHunterSkill.setSkillBadCondOverLimitBlessRate 设置减伤。getSkillBadCondOverLimitTime 取 PlayerSkillParam02._SkillBadCondOverlimitSkill189Time，cHunterStatus.applyDamage 在计时期间按 _SkillBadCondOverlimitBlessRate 乘算受伤值。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillRestraintResistanceRate_Sticky": {
        "效果": "丝线束缚持续时间倍率",
        "作用于": "cSticky 与 cStickyLow 的持续时间",
        "计算": "分别用 7 和 3 乘以该倍率",
        "条件": "丝线束缚开始时",
        "单位": "倍",
        "依据": "cSticky.onDamageActionBegin 与 cStickyLow.onDamageActionBegin 写入 _DurationTime。",
    },
    "getSkillRestraintResistanceRate_Frozen": {
        "效果": "冻结持续时间倍率",
        "作用于": "cFrozen 的持续时间",
        "计算": "用 8 乘以该倍率",
        "条件": "冻结开始时",
        "单位": "倍",
        "依据": "cFrozen.onDamageActionBegin 写入 _DurationTime。",
    },
    "getSkillRestraintResistanceRate_Fungus": {
        "效果": "Fungus 状态持续时间倍率",
        "作用于": "cFungus 的持续时间",
        "计算": "用当前预设的 _Fungus_DurationTime 乘以该倍率",
        "条件": "cFungus 状态开始时",
        "单位": "倍",
        "依据": "cFungus.onDamageActionBegin 写入 _DurationTime。",
    },
}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(SKILL_ID)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID)
