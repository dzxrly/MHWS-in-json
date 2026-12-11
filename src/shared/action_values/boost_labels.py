"""Localized labels for the conditional values shared with the weapon action site."""

from dataclasses import asdict

from .boost import BoostModifier

# English, Japanese, Traditional Chinese, Simplified Chinese.
_LABELS = {
    "title": (
        "Boost & Conditions",
        "ブーストと条件補正",
        "增幅與條件修正",
        "增幅与条件修正",
    ),
    "scope": ("Weapon", "武器", "武器", "武器"),
    "condition": ("Condition", "条件", "條件", "条件"),
    "subject": ("Item / ammo", "アイテム・弾", "道具／彈種", "道具／弹种"),
    "move": ("In-game action", "ゲーム内のアクション名", "遊戲內招式", "游戏内招式"),
    "level": ("Level / index", "段階・添字", "等級／索引", "等级／索引"),
    "channel": ("Affected value", "対象値", "作用對象", "作用对象"),
    "operation": ("Operation", "処理", "運算", "运算"),
    "value": ("Value", "数値", "數值", "数值"),
    "ordinary": ("Without Boost", "通常時", "普通狀態", "普通状态"),
    "duration": ("Duration (s)", "持続時間（秒）", "持續時間（秒）", "持续时间（秒）"),
    "note": ("Mechanic", "仕組み", "機制說明", "机制说明"),
    "field": ("Field", "フィールド", "欄位", "字段"),
    "source": ("Source", "出典", "來源", "来源"),
    "all": ("All weapons", "全武器", "全部武器", "全部武器"),
    "physical": (
        "Physical (_Attack)",
        "物理 (_Attack)",
        "物理 (_Attack)",
        "物理 (_Attack)",
    ),
    "fixed": (
        "Fixed (_FixAttack)",
        "固定 (_FixAttack)",
        "固定 (_FixAttack)",
        "固定 (_FixAttack)",
    ),
    "element": ("Element", "属性", "屬性", "属性"),
    "status": ("Status buildup", "状態異常蓄積", "異常累積", "异常积累"),
    "gauge": ("Boost gauge", "ブーストゲージ", "增幅槽", "增幅槽"),
    "skill_add": ("SkillAdditionalDamge",) * 4,
    "affinity": ("Affinity", "会心率", "會心率", "会心率"),
    "health": ("Health recovery", "体力回復", "體力回復", "体力回复"),
    "points": ("Add percentage points", "加算（ポイント）", "加百分點", "加百分点"),
    "coefficient": ("Coefficient", "係数", "係數", "系数"),
    "multiply": ("Multiply", "乗算", "相乘", "相乘"),
    "total": ("Combined multiplier", "合成倍率", "合計倍率", "合计倍率"),
    "base": ("Base value", "基礎値", "基礎值", "基础值"),
    "spend": ("Gauge cost", "ゲージ消費量", "槽消耗量", "槽消耗量"),
    "pending": ("Unconfirmed trigger", "発動未確認", "觸發待核實", "触发待核实"),
    "enchant": (
        "Item enchant active",
        "アイテム付与中",
        "道具附魔生效",
        "道具附魔生效",
    ),
    "heal": ("Item enchant on hit", "付与中に命中", "附魔命中回血", "附魔命中回血"),
    "stinger": (
        "Empowered thrust active",
        "突き強化中",
        "突刺強化狀態",
        "突刺强化状态",
    ),
    "rush": ("Boost rush", "ブースト突進", "增幅突進", "增幅突进"),
    "phials": (
        "Sword enhanced • stored phials",
        "剣強化・ビン数",
        "劍強化・瓶數",
        "剑强化・瓶数",
    ),
    "charge": (
        "Boost charge level",
        "ブースト溜め段階",
        "增幅蓄力等級",
        "增幅蓄力等级",
    ),
    "step": (
        "Boost vault off monster",
        "ブースト踏みつけ跳躍",
        "增幅踩踏跳躍",
        "增幅踩踏跳跃",
    ),
    "dive": ("Boost diving attack", "ブースト急襲突き", "增幅下刺", "增幅下刺"),
    "rail_charge": (
        "Railgun charge index",
        "レールガンの溜め段階",
        "軌道炮蓄力索引",
        "轨道炮蓄力索引",
    ),
    "rail_custom": (
        "Railgun customization index",
        "レールガンのカスタム段階",
        "軌道炮改裝索引",
        "轨道炮改装索引",
    ),
    "boost_shell": (
        "Dedicated Boost projectile",
        "ブースト専用弾",
        "專用增幅彈",
        "专用增幅弹",
    ),
    "WpGunShell_Boost": (
        "Heavy Boost projectile",
        "ヘビィ専用ブースト弾",
        "重弩增幅彈",
        "重弩增幅弹",
    ),
    "WpGunShell_Wp13Boost": (
        "Light Boost projectile",
        "ライト専用ブースト弾",
        "輕弩增幅彈",
        "轻弩增幅弹",
    ),
    "WP13_BOOST": ("Boost ammo", "ブースト弾", "增幅彈", "增幅弹"),
    "NORMAL": ("Normal ammo", "通常弾", "通常彈", "通常弹"),
    "kick": ("Kick-up", "蹴り上げ", "踢起", "踢起"),
    "perfect_bonus": (
        "Perfect kick-up bonus",
        "ジャスト蹴り上げの追加補正",
        "精準踢起追加修正",
        "精准踢起追加修正",
    ),
    "perfect_total": (
        "Perfect kick-up, including kick-up",
        "ジャスト蹴り上げ・合成結果",
        "精準踢起合計",
        "精准踢起合计",
    ),
    "variable": ("Variable shot", "変換射撃", "變換射擊", "变换射击"),
    "rapid_last": (
        "Last rapid variable shot",
        "速射変換の最終弾",
        "速射變換末發",
        "速射变换末发",
    ),
    "variable_global": (
        "Boost variable shot • global factor",
        "ブースト変換射撃・共通補正",
        "增幅變換射擊全域修正",
        "增幅变换射击全局修正",
    ),
    "rapid_global": (
        "Boost rapid variable shot • global factor",
        "ブースト速射変換・共通補正",
        "增幅速射變換全域修正",
        "增幅速射变换全局修正",
    ),
    "old_wound": (
        "Old wound + Boost hit flag",
        "古傷かつブースト命中フラグ",
        "舊傷口且增幅命中標記有效",
        "旧伤口且增幅命中标记有效",
    ),
    "physical_only": (
        "Perfect timing adds a multiplier to physical attack only.",
        "ジャスト補正は物理攻撃だけに乗る。",
        "精準判定僅追加物理倍率。",
        "精准判定仅追加物理倍率。",
    ),
    "old_note": (
        "OLD and IS_HIT_BOOST_ATTACK add runtime attack × this coefficient to SkillAdditionalDamge. No OBT main-chain caller was found. Base values are shown as recorded.",
        "OLD と IS_HIT_BOOST_ATTACK が成立すると実行時の攻撃値×係数を加算。OBT の主要経路からの呼び出しは未確認。基礎値には含めない。",
        "OLD 且 IS_HIT_BOOST_ATTACK 時累加當前物理攻擊值 × 此係數。OBT 未發現主鏈呼叫，基礎動作值不含此項。",
        "OLD 且 IS_HIT_BOOST_ATTACK 时累加当前物理攻击值 × 此系数。OBT 未发现主链调用，基础动作值不含此项。",
    ),
    "base_gauge": (
        "Charge from damage • base",
        "ダメージによる蓄積・通常",
        "傷害充能・通常",
        "伤害充能・通常",
    ),
    "active_gauge": (
        "Charge from damage • Boost active",
        "ダメージによる蓄積・ブースト中",
        "傷害充能・增幅中",
        "伤害充能・增幅中",
    ),
    "weak": ("Hit a weak part", "弱点部位に命中", "命中弱部位", "命中弱部位"),
    "weak_scar": ("Hit a weak wound", "弱点の傷口に命中", "命中弱傷口", "命中弱伤口"),
    "large": (
        "Hit a large monster",
        "大型モンスターに命中",
        "命中大型怪物",
        "命中大型怪物",
    ),
    "small": (
        "Hit a small monster",
        "小型モンスターに命中",
        "命中小型怪物",
        "命中小型怪物",
    ),
    "weapon_gauge": (
        "Charge from weapon attacks",
        "武器攻撃による蓄積",
        "武器攻擊充能",
        "武器攻击充能",
    ),
    "activate": ("Activate BOOST", "BOOST 発動", "啟動 BOOST", "启动 BOOST"),
    "gauge_note": (
        "Applies to the Boost gauge only. Damage is unchanged.",
        "ブーストゲージにのみ適用。ダメージ倍率には含めない。",
        "僅用於增幅槽，傷害倍率維持原值。",
        "仅用于增幅槽，伤害倍率维持原值。",
    ),
}


def boost_label(key: str, locale: str) -> str:
    index = {"ja": 1, "ja-jp": 1, "zh-hant": 2, "zh-hans": 3}.get(locale.casefold(), 0)
    return _LABELS[key][index]


def localized_boost_row(
    modifier: BoostModifier, locale: str, names: dict[str, str]
) -> dict:
    row = asdict(modifier)
    row["scope"] = (
        names.get(modifier.scope_guid)
        or modifier.scope
        or boost_label(key="all", locale=locale)
    )
    row["move"] = names.get(modifier.move_guid, "")
    row["subject"] = names.get(modifier.subject_guid) or (
        boost_label(key=modifier.subject, locale=locale)
        if modifier.subject in _LABELS
        else modifier.subject
    )
    for field in ("condition", "operation", "channel", "note"):
        if row[field]:
            row[field] = boost_label(key=row[field], locale=locale)
    return row
