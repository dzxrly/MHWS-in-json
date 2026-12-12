"""HunterSkill_019 弹道强化: extraction steps, meanings of its shown effect values, notes."""

from ..config import HUNTER_SKILL

SKILL_ID = "HunterSkill_019"

OVER_LIMIT = {
    "levels": [4],
    "note": "Lv.4 的最佳距离范围与 Lv.3 相同。在最佳距离命中时，弓的攻击力增加 10 点，弩炮按弹种增加 5 或 10 点。",
    "values": {
        "getSkillBallisticBeginWideRate_Gun": [
            {"applies": "【重弩、轻弩】贯穿弹", "situation": "", "values": {"4": 0.5}},
            {
                "applies": "【重弩、轻弩】通常弹、散弹、火炎弹、水冷弹、电击弹、冰结弹、灭龙弹",
                "situation": "",
                "values": {"4": 0},
            },
            {"applies": "【重弩】COMP_WATER", "situation": "", "values": {"4": 0}},
        ],
        "getSkillBallisticEndWideRate_Gun": [
            {"applies": "【轻弩】贯穿弹", "situation": "", "values": {"4": 1.25}},
            {"applies": "【重弩、轻弩】散弹", "situation": "", "values": {"4": 1.35}},
            {
                "applies": "【重弩、轻弩】通常弹、火炎弹、水冷弹、电击弹、冰结弹、灭龙弹",
                "situation": "",
                "values": {"4": 1.25},
            },
            {"applies": "【重弩】COMP_WATER", "situation": "", "values": {"4": 1.25}},
            {"applies": "【重弩】贯穿弹", "situation": "", "values": {"4": 1.2}},
        ],
        "getSkillBallisticBeginWideRate_Bow": [
            {
                "applies": "【弓】攀登射击、刚射/飞燕射击（箭矢）、刚连射、迅雷闪击、龙之箭（不含龙之箭·刹那）、龙之千矢、GOSHA_RAPID_ADDITIONAL",
                "situation": "",
                "values": {"4": 0.75},
            },
            {"applies": "【弓】通常射击", "situation": "", "values": {"4": 0.65}},
        ],
        "getSkillBallisticEndWideRate_Bow": [
            {
                "applies": "【弓】刚射/飞燕射击（箭矢）、刚连射、迅雷闪击、GOSHA_RAPID_ADDITIONAL",
                "situation": "",
                "values": {"4": 1.15},
            },
            {
                "applies": "【弓】通常射击、攀登射击、龙之箭（不含龙之箭·刹那）、龙之千矢",
                "situation": "",
                "values": {"4": 1.25},
            },
        ],
        "getOnHitAttackPowerAdd：PlayerSkillParam._Ballistic_Wp12AttackAdd、PlayerSkillParam._Ballistic_Wp13AttackAdd": [
            {"applies": "", "situation": "", "values": {"4": "5 / 10"}}
        ],
        "getOnHitAttackPowerAdd：PlayerSkillParam._Ballistic_Wp11AttackAdd": [
            {"applies": "【弓】", "situation": "", "values": {"4": 10}}
        ],
    },
    "evidence": "cHunterSkill.getSkillBallisticBeginWideRate_Gun、getSkillBallisticEndWideRate_Gun 及对应 _Bow 方法在 Lv.4 读取 _Ballistic_Wp11/12/13Data 的起止倍率 [6,7]。JUST 命中时 cHunterWp11Handling.getOnHitAttackPowerAdd 取 _Ballistic_Wp11AttackAddLv4。cHunterWpGunHandling.getOnHitAttackPowerAdd 优先使用 getSkillBallisticWp12ShellAttackAdd、getSkillBallisticWp13ShellAttackAdd 从 PlayerSkillParam 或 PlayerSkillParam02 的 _Ballistic_Wp12/13ShellAttackAdd 取出的正值，否则取 _Ballistic_Wp12/13AttackAddLv4。弩炮合并行无统一值。",
}

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillBallisticBeginWideRate_Gun": {
        "效果": "最佳距离起点倍率",
        "作用于": "弹种参数中的最佳距离起点（弩炮）",
        "计算": "乘算；瞄准距离 < 1.11 × 本倍率 × 起点时判为过近",
        "条件": "弩炮瞄准时",
        "单位": "倍",
        "依据": "cHunterWpGunHandling.updateAimRange",
    },
    "getSkillBallisticEndWideRate_Gun": {
        "效果": "最佳距离终点倍率",
        "作用于": "弹种参数中的最佳距离终点（弩炮）",
        "计算": "乘算；瞄准距离 > 0.9 × 本倍率 × 终点时判为过远",
        "条件": "弩炮瞄准时",
        "单位": "倍",
        "依据": "cHunterWpGunHandling.updateAimRange",
    },
    "getSkillBallisticBeginWideRate_Bow": {
        "效果": "最佳距离起点倍率",
        "作用于": "射击参数中的最佳距离起点（弓）",
        "计算": "乘算；瞄准距离 < 1.11 × 本倍率 × 起点时判为过近",
        "条件": "弓瞄准时",
        "单位": "倍",
        "依据": "cHunterWp11Handling.updateAimRange",
    },
    "getSkillBallisticEndWideRate_Bow": {
        "效果": "最佳距离终点倍率",
        "作用于": "射击参数中的最佳距离终点（弓）",
        "计算": "乘算；瞄准距离 > 0.9 × 本倍率 × 终点时判为过远",
        "条件": "弓瞄准时",
        "单位": "倍",
        "依据": "cHunterWp11Handling.updateAimRange",
    },
    "getOnHitAttackPowerAdd：PlayerSkillParam._Ballistic_Wp12AttackAdd、PlayerSkillParam._Ballistic_Wp13AttackAdd": {
        "效果": "最佳距离命中攻击力加算",
        "作用于": "命中时的攻击力（弩炮）",
        "计算": "加算",
        "条件": "Lv3 起，攻击数据的命中时机为 JUST 时",
        "单位": "点",
        "依据": "cHunterWpGunHandling.getOnHitAttackPowerAdd（app.cAttackParamPl._HitTiming == app.Hit.HIT_TIMING.JUST）",
    },
    "getOnHitAttackPowerAdd：PlayerSkillParam._Ballistic_Wp11AttackAdd": {
        "效果": "最佳距离命中攻击力加算",
        "作用于": "命中时的攻击力（弓）",
        "计算": "加算",
        "条件": "Lv3 起，攻击数据的命中时机为 JUST 时",
        "单位": "点",
        "依据": "cHunterWp11Handling.getOnHitAttackPowerAdd（app.cAttackParamPl._HitTiming == app.Hit.HIT_TIMING.JUST）",
    },
}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    shells = [
        (name, value)
        for name, value in context.world.layouts.enum_values(
            type_name="app.WeaponGunDef.SHELL_TYPE"
        ).items()
        if name != "MAX"
    ]
    # Gun range has two weapon cases and every real shell, including special shells past MAX.
    return context.extract_skill(
        skill_id=SKILL_ID,
        argument_values={
            (HUNTER_SKILL, "getSkillBallisticBeginWideRate_Gun"): {1: shells},
            (HUNTER_SKILL, "getSkillBallisticEndWideRate_Gun"): {1: shells},
            (HUNTER_SKILL, "getSkillBallisticWp12ShellAttackAdd"): {0: shells},
            (HUNTER_SKILL, "getSkillBallisticWp13ShellAttackAdd"): {0: shells},
        },
    )


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID)
