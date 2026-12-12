"""HunterSkill_114 连击: extraction steps, meanings of its shown effect values, notes."""

SKILL_ID = "HunterSkill_114"

OVER_LIMIT = {
    "levels": [6, 7],
    "note": "Lv.6、Lv.7 提高连续命中 5 次后的攻击力和属性值加成，具体数值随武器或联动攻击而异。命中不足 5 次时加成不变。",
    "values": {
        "calcContinuousAttackAddAttack": [
            {
                "applies": "",
                "situation": "连续命中不足 5 次",
                "values": {"6": 5, "7": 5},
            },
            {
                "applies": "【单手剑、双刀、太刀、大锤、长枪、铳枪、斩击斧、盾斧、操虫棍】",
                "situation": "连续命中 5 次及以上",
                "values": {"6": 21, "7": 24},
            },
            {
                "applies": "【大剑、狩猎笛】",
                "situation": "按当前武器计算；连续命中 5 次及以上",
                "values": {"6": 20, "7": 22},
            },
            {
                "applies": "【大剑、狩猎笛】",
                "situation": "按联动攻击计算（豪鬼专用动作、绘灵魔法、暗黑骑士专用攻击）；连续命中 5 次及以上",
                "values": {"6": 21, "7": 24},
            },
            {
                "applies": "【大剑、狩猎笛】",
                "situation": "连续命中 5 次及以上",
                "values": {"6": None, "7": None},
            },
            {
                "applies": "【弓、重弩、轻弩】",
                "situation": "按当前武器计算；连续命中 5 次及以上",
                "values": {"6": 11, "7": 12},
            },
            {
                "applies": "【弓、重弩、轻弩】",
                "situation": "按联动攻击计算（豪鬼专用动作、绘灵魔法、暗黑骑士专用攻击）；连续命中 5 次及以上",
                "values": {"6": 21, "7": 24},
            },
        ],
        "calcContinuousAttackAddElem": [
            {
                "applies": "【单手剑、太刀、大锤、长枪、铳枪、斩击斧、盾斧、操虫棍】",
                "situation": "连续命中 5 次及以上",
                "values": {"6": 16, "7": 18},
            },
            {
                "applies": "【双刀、弓】",
                "situation": "连续命中 5 次及以上",
                "values": {"6": 14, "7": 16},
            },
            {
                "applies": "【双刀、弓】",
                "situation": "连续命中不足 5 次",
                "values": {"6": 3, "7": 3},
            },
            {
                "applies": "【大剑、单手剑、太刀、大锤、狩猎笛、长枪、铳枪、斩击斧、盾斧、操虫棍】",
                "situation": "连续命中不足 5 次",
                "values": {"6": 5, "7": 5},
            },
            {
                "applies": "【大剑、狩猎笛】",
                "situation": "连续命中 5 次及以上",
                "values": {"6": 24, "7": 28},
            },
        ],
    },
    "evidence": "cHunterSkill.calcContinuousAttackAddAttack 和 calcContinuousAttackAddElem 在 _HitCount < 5 时按 _ContinuousAttackWpXXData[1] 取攻击、[2] 取近战与弓的属性。达到 5 次后，Lv.6/7 的近战与弓取 [13,15] 和 [14,16]，重弩、轻弩与联动攻击分别取 _ContinuousAttackWp12/13Data[7,8]、_ContinuousAttackExEmote00Data[7,8]。大剑、狩猎笛在 Lv.5 同值合并，Lv.6/7 区分武器与联动。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "calcContinuousAttackAddAttack": {
        "效果": "基础攻击力加算",
        "作用于": "基础攻击力",
        "计算": "按当前武器或联动攻击取值，加到基础攻击力上",
        "条件": "攻击连续命中时",
        "单位": "点",
        "依据": (
            "cHunterSkill.calcContinuousAttackAddAttack 检查当前联动动作状态。"
            "收起武器后，还会沿用上一次计入连击的联动攻击标记。"
            "游戏教程列有豪鬼专用动作、绘灵魔法和暗黑骑士的暗黑剑。"
        ),
        "情形": {
            "_ContinuousAttackExEmote00Data": "按联动攻击计算（豪鬼专用动作、绘灵魔法、暗黑骑士专用攻击）",
            "_ContinuousAttackWp": "按当前武器计算",
            "_HitCount < 5": "连续命中不足 5 次",
            "_HitCount >= 5": "连续命中 5 次及以上",
        },
    },
    "calcContinuousAttackAddElem": {
        "效果": "属性值加算",
        "作用于": "武器的属性值",
        "计算": "加算，按武器取不同数据，并入属性值加算汇总",
        "条件": "攻击连续命中时",
        "单位": "点（内部值，推测游戏内显示为其 10 倍）",
        "依据": "cHunterSkill.calcContinuousAttackAddElem",
        "情形": {
            "_HitCount < 5": "连续命中不足 5 次",
            "_HitCount >= 5": "连续命中 5 次及以上",
            "_ContinuousAttackWp": "按当前武器计算",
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
