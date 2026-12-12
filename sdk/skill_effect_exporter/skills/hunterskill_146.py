"""HunterSkill_146 锁刃刺击: extraction steps, meanings of its shown effect values, notes."""

SKILL_ID = "HunterSkill_146"

OVER_LIMIT = {
    "levels": [6, 7],
    "note": "Lv.6、Lv.7 的追加无属性伤害基值在上位分别为 500、600 点，在大师等级分别为 650、800 点。下位数值被隐藏。",
    "values": {
        "calcSkillAdditionalDamage→_HunterSkillParamInfo._StabbingIntervalTime：_StabbingData": [
            {"applies": "", "situation": "", "values": {"6": 0.5, "7": 0.5}}
        ]
    },
    "evidence": "cHunterSkill.getSkillStabbingAddDamage 按 EnvironmentManager.CurrentRank 选择 PlayerSkillParam._StabbingData，上位取 [12,13]，大师等级取 [14,15]。下位或无怪物上下文走 SkillData 槽 1。calcSkillAdditionalDamage 按 [5] 判定，写入 _StabbingIntervalTime 的 [6] 与等级无关。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillStabbingScarRate": {
        "效果": "造成创伤倍率",
        "作用于": "怪物伤口积蓄的伤害",
        "计算": "乘算",
        "条件": "攻击大型怪物时",
        "单位": "倍",
        "依据": "cEnemyStockDamage.detailCalcDamageRate_PlOt",
    },
    "getSkillStabbingAddDamage": {
        "效果": "追加无属性伤害",
        "作用于": "怪物体力",
        "计算": "每次触发追加表中点数的无属性伤害",
        "条件": "攻击积蓄达到阈值时",
        "单位": "点",
        "依据": (
            "cHunterSkill.getSkillStabbingAddDamage 按 EnvironmentManager.CurrentRank 取值。"
            "下位（STORY）读 SkillData 槽 1，上位（EX）读 _StabbingData。"
            "未传入已初始化的怪物上下文时也读槽 1。"
            "cEnemyBadConditionSkillStabbing.onActivate 将该值直接传给 EnemyCharacter.requestDamage"
        ),
        "情形": {
            "_StabbingData": "上位",
            "SkillData 槽1": "下位",
        },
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
