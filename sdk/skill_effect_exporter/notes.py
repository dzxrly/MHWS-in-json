"""Notes that hold for every skill (Simplified Chinese, verified against the
native code of config.GAME_VERSION, which each statement names). Notes on one skill are in
its module, skills/<id>.py NOTES. The extractor copies both into the link JSON.
"""

from .config import GAME_VERSION

# Groups and series: the level stored for the equipped skill is the number of
# equipped pieces; getSkillValue/getSkillLevelCore pick the SkillData row with
# the largest SkillLv not above it. This applies to every GROUP/SERIES skill.
GENERAL = [
    f"组合技能与系列技能的等级是装备件数；读取数值时取 SkillLv 不超过件数的最大一行（getSkillValue / getSkillLevelCore，{GAME_VERSION}）。",
    f"等级表的 _openSkill 列出该等级打开的技能。原生代码按 createSkillToGroupSkill 建立的映射读取组合或系列技能的等级与数值；与等级表的差异见链路索引 remapDifferences（{GAME_VERSION}）。",
]
