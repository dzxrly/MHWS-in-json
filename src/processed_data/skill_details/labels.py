"""Reviewed applicability labels for the skill effect sheet."""

from functools import partial

from src.shared.text.bowgun import bowgun_message, compressed_ammo_template

WEAPONS = {
    "LONG_SWORD": "大剑",
    "SHORT_SWORD": "单手剑",
    "TWIN_SWORD": "双刀",
    "TACHI": "太刀",
    "HAMMER": "大锤",
    "WHISTLE": "狩猎笛",
    "LANCE": "长枪",
    "GUN_LANCE": "铳枪",
    "SLASH_AXE": "斩击斧",
    "CHARGE_AXE": "盾斧",
    "ROD": "操虫棍",
    "BOW": "弓",
    "HEAVY_BOWGUN": "重弩",
    "LIGHT_BOWGUN": "轻弩",
}
# Weapon number in data and method names (Wp00..Wp13) to the weapon type label.
WEAPON_CODES = {f"Wp{i:02d}": name for i, name in enumerate(WEAPONS)}

DIMENSION_NAMES = {
    "武器": "武器",
    "TYPE": "武器",
    "SHELL_TYPE": "弹种",
    "弹种": "弹种",
    "BALLISTIC_ARROW_TYPE": "射击",
    "DODGE_TYPE": "回避动作",
    "KIREAJI_TYPE": "斩味",
}
# Some enum names in the dump are only meaningful for a particular effect.
EFFECT_DIMENSION_NAMES = {
    "forceActivate→cEx00._DurationTime：_BubbleDance_MaxActiveTime": {
        "武器": "泡沫状态"
    },
    "damageAttrApply→_RyukiInfo._Timer：_RyukilData": {"ATTR": "受击属性"},
    "beginMeatGrillMaster→_MeatGrillMasterInfo._Timer：_MeatGrillMasterData": {
        "RESULT": "烤肉结果"
    },
}
# Keyed by the dimension names above.
ENUMS = {
    "武器": WEAPONS,
    "弹种": {
        "NORMAL": "通常弹",
        "PENETRATE": "贯穿弹",
        "SHOT_GUN": "散弹",
        "GRENADE": "榴弹",
        "MORTAR": "扩散弹",
        "SLASH": "斩裂弹",
        "RYUUGEKI": "龙击弹",
        "FIRE": "火炎弹",
        "WATER": "水冷弹",
        "ELEC": "电击弹",
        "ICE": "冰结弹",
        "DRAGON": "灭龙弹",
        "POISON": "毒弹",
        "PARALYSE": "麻痹弹",
        "SLEEP": "睡眠弹",
        "STAMINA": "减气弹",
        "HEAL": "回复弹",
        "KIJIN": "鬼人弹",
        "KOUKA": "硬化弹",
        "CAPTURE": "捕获用麻醉弹",
        "SET_BOMB": "设置炸弹",
    },
    "射击": {
        "NORMAL": "通常射击",
        "DASH_CLIMB": "攀登射击",
        "GOSHA_JUMP": "刚射/飞燕射击（箭矢）",
        "GOSHA_RAPID": "刚连射",
        "QUICK_SHOT": "迅雷闪击",
        "SPECIAL": "龙之箭（不含龙之箭·刹那）",
        "TWIN": "龙之千矢",
    },
    "回避动作": {
        "NORMAL": "翻滚",
        "STEP": "垫步",
        "EX_FIELD": "水下回避",
        "WP01_BACK_STEP": "后跳",
        "WP02_JUST_DODGE": "精准回避",
        "WP02_KIJIN_DODGE": "鬼人回避",
        "WP02_BUFF_JUST_DODGE_ASKILL004": "精准回避（强化分支，回避衣装生效时）",
        "WP03_MIKIRI": "看破斩",
        "WP03_MIKIRI_RED": "看破斩·旋",
        "WP04_CHARGE_DODGE": "蓄力中回避",
        "WP05_SP_PARRY_SOUND_ATTACK": "抵消之曲",
        "WP10_AIR_DODGE": "空中回避",
        "WP10_JUMP_BACK": "后跳",
        "WP11_CHARGE_STEP": "蓄力垫步",
        "WP12_DODGE": "回避",
        "WP13_SLIDING": "滑步",
    },
    "斩味": {
        "RED": "红",
        "ORANGE": "橙",
        "YELLOW": "黄",
        "GREEN": "绿",
        "BLUE": "青",
        "WHITE": "白",
        "PURPLE": "紫",
    },
    "泡沫状态": {"SMALL": "泡沫状态【小】"},
    "受击属性": {
        "DRAGON": "龙",
        "ELEC": "雷",
        "FIRE": "火",
        "ICE": "冰",
        "WATER": "水",
    },
    "烤肉结果": {
        "BURNED": "烤焦的肉",
        "RARE": "半生肉",
        "WELL_DONE": "烤熟的肉",
    },
}
EFFECT_ENUMS = {
    "getDodgeNoHitTime": {("回避动作", "EX_FIELD"): "水下回避（含快速上浮、下潜）"},
    "getDodgeDistRate": {
        (
            "回避动作",
            "WP05_SP_PARRY_SOUND_ATTACK",
        ): "抵消之曲（动作实际移动是否使用此倍率待核实）",
    },
}


AMMO_MESSAGES = {
    "通常弹": "Item_IT_38",
    "贯穿弹": "Item_IT_39",
    "散弹": "Item_IT_40",
    "火炎弹": "Item_IT_43",
    "水冷弹": "Item_IT_44",
    "电击弹": "Item_IT_45",
    "冰结弹": "Item_IT_46",
    "灭龙弹": "Item_IT_47",
}


def ballistic_names(*, text_source, language_id):
    """Resolve the range table's labels without falling back to another language."""

    message = partial(
        bowgun_message,
        text_source=text_source,
        language_id=language_id,
    )
    template = compressed_ammo_template(
        text_source=text_source,
        language_id=language_id,
    )
    names = {
        WEAPONS["HEAVY_BOWGUN"]: message(key="RefEquipment_0001_012"),
        WEAPONS["LIGHT_BOWGUN"]: message(key="RefEquipment_0001_013"),
    }
    for shell, label in ENUMS["弹种"].items():
        if label in AMMO_MESSAGES:
            names[label] = message(key=AMMO_MESSAGES[label])
            names[f"COMP_{shell}"] = template.format(names[label])
    return names


def ballistic_applies(*, text, names):
    weapons, ammo = text.removeprefix("【").split("】")
    group = "、".join(names[weapon] for weapon in weapons.split("、"))
    shells = "、".join(names[shell] for shell in ammo.split("、"))
    return f"【{group}】{shells}"


def enum_label(dimension: str, value: str, effect_key: str = "") -> str:
    override = EFFECT_ENUMS.get(effect_key, {}).get((dimension, value))
    if override is not None:
        return override
    return ENUMS.get(dimension, {}).get(value, value)
