"""HunterSkill_075 回避性能: extraction steps, meanings of its shown effect values, notes."""

from ..config import GAME_VERSION

SKILL_ID = "HunterSkill_075"

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getDodgeNoHitTime": {
        "效果": "回避无敌时间",
        "作用于": "回避动作的无敌时间",
        "计算": "设为该值；按回避动作取不同数据",
        "条件": "回避时",
        "单位": "时间（游戏内部单位）",
        "依据": (
            "cHunterSkill.getDodgeNoHitTime。双刀 cJustDodgeBase.doEnter 在 _IsFromBuff 分支检查 "
            "isWearActiveMantle(A_SKILL_004)，衣装生效时由 cDodge.doEnter 传入类型 5。"
            "狩猎笛 cSpParrySoundAttack.doEnter 向无敌时间入口传入类型 9"
        ),
    }
}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = []


# Functions using this skill that are recorded as links but not evaluated:
# (type, method, the evidence that they give the skill no shown value).
SKIPPED_FUNCTIONS = [
    (
        "app.cHunterSkill",
        "getNpcDodgeNoHitTime",
        f"{GAME_VERSION} 的 --all-links 对照覆盖 1 条链路、130 个等级与参数组合。与常规提取逐行对照，这些链路没有增加本技能可展示的效果。",
    ),
]


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    return context.extract_skill(SKILL_ID, SKIPPED_FUNCTIONS)


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID, SKIPPED_FUNCTIONS)
