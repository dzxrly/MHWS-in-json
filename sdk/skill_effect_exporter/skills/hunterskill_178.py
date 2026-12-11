"""HunterSkill_178 狱焰蛸之反叛: extraction steps, meanings of its shown effect values, notes."""

from ..config import GAME_VERSION, HUNTER_SKILL

SKILL_ID = "HunterSkill_178"

# Shown effect key (src effect_links) -> meaning; see config.MEANING_FIELDS.
MEANINGS = {
    "getSkillViolentAddDamage": {
        "效果": "追加伤害基础值",
        "作用于": "攻击时额外造成的伤害",
        "计算": "按下位、上位或大师等级取基础值，实际追加伤害随命中部位的肉质变化",
        "条件": "“怨恨”技能发动时（游戏说明）",
        "单位": "点",
        "依据": (
            "cHunterSkill.calcSkillAdditionalDamage 按 EnvironmentManager.CurrentRank "
            "向 getSkillViolentAddDamage 传入任务等级。下位读 SkillData 槽 0，上位和大师等级分别读取 _ViolentData 的对应档位。"
            "缺少怪物上下文时也读槽 0。"
        ),
        "情形": {
            "参数1=STORY": "下位",
            "参数1=EX": "上位",
            "参数1=MASTER": "大师等级",
        },
    }
}

# Verified statements shown in the 技能 sheet; each names config.GAME_VERSION.
NOTES = [f"{GAME_VERSION}：装备 2 件发动“恨击Ⅰ”，装备 4 件强化为“恨击Ⅱ”。"]


def extract(context):
    """Links of the functions using this skill and of its accessors' callers."""
    ranks = context.world.layouts.enum_values(type_name="app.QuestDef.RANK")
    return context.extract_skill(
        skill_id=SKILL_ID,
        argument_values={
            (HUNTER_SKILL, "getSkillViolentAddDamage"): {
                0: [(name, value) for name, value in ranks.items() if name != "INVALID"]
            }
        },
    )


def extract_parameters(context):
    """Parameter fields no path valued, focused where they are read."""
    return context.extract_parameters(SKILL_ID)
