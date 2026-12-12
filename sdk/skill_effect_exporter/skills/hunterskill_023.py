"""HunterSkill_023 强化持续: extraction steps, meanings of its shown effect values, notes."""

SKILL_ID = "HunterSkill_023"

OVER_LIMIT = {
    "levels": [4],
    "note": "Lv.4 进一步延长部分武器的强化时间，暗黑剑的持续时间倍率仍为 1 倍。",
    "values": {
        "getSkillPowerProlongeTimeRate": [
            {"applies": "【单手剑】", "situation": "", "values": {"4": 1.4}},
            {"applies": "【双刀】", "situation": "", "values": {"4": 2}},
            {
                "applies": "【太刀、盾斧、操虫棍】",
                "situation": "",
                "values": {"4": 1.6},
            },
            {"applies": "【斩击斧】", "situation": "", "values": {"4": 2.4}},
        ],
        "getSkillPowerProlongeExEmote00TimeRate": [
            {"applies": "", "situation": "", "values": {"4": 1.6}}
        ],
        "getSkillPowerProlongeDarkBladeTimeRate": [
            {"applies": "", "situation": "", "values": {"4": 1}}
        ],
        "getSkillDarkBladeAttackUpTime": [
            {"applies": "", "situation": "", "values": {"4": 30}}
        ],
    },
    "evidence": "cHunterSkill.getSkillPowerProlongeTimeRate 在 Lv.4 读取 PlayerSkillParam._PowerProlongeWp01/02/03/08/09/10Data[3]。getSkillPowerProlongeExEmote00TimeRate 和 getSkillPowerProlongeDarkBladeTimeRate 分别取 _PowerProlongeExEmote00[3]、_PowerProlongeDarkBlade[3]，getSkillDarkBladeAttackUpTime 将后者乘以 _DarkBladeData[1]。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillPowerProlongeTimeRate": {
        "效果": "强化状态持续时间倍率",
        "作用于": "武器强化状态的持续时间（如双刀见切增益、盾斧强化计时）",
        "计算": "设定时乘算；逐帧递减时除以本倍率",
        "条件": "对应强化状态中",
        "单位": "倍",
        "依据": "cHunterWp02Handling.doMikiriSuccess、cHunterWp09Handling.doUpdateReserve",
    },
    "getSkillPowerProlongeExEmote00TimeRate": {
        "效果": "强化状态持续时间倍率（ExEmote00）",
        "作用于": "ExEmote00 相关强化状态的持续时间",
        "计算": "乘算",
        "条件": "调用处未追踪到",
        "单位": "倍",
    },
    "getSkillPowerProlongeDarkBladeTimeRate": {
        "效果": "强化状态持续时间倍率（DarkBlade）",
        "作用于": "DarkBlade 相关强化状态的持续时间",
        "计算": "乘算",
        "条件": "调用处未追踪到",
        "单位": "倍",
    },
    "getSkillDarkBladeAttackUpTime": {
        "效果": "DarkBlade 攻击力提升时间",
        "作用于": "DarkBlade 状态的攻击力提升持续时间",
        "计算": "设为该值",
        "条件": "调用处未追踪到",
        "单位": "时间（游戏内部单位）",
        "依据": "cHunterSkill.beginSkillDarkBlade（按技能等级）",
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
