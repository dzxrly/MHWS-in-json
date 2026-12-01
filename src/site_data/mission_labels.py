"""Site-authored quest conditions and descriptions for unnamed combat actions."""

# Order in each row is Simplified Chinese, English, Japanese, Traditional Chinese.
_LABELS = {
    "BOSSRUSH": ("连续狩猎", "Multi-monster hunt", "連続狩猟", "連續狩獵"),
    "ARENA": ("斗技", "Arena", "闘技", "鬥技"),
    "remainHp": (
        "将剩余体力削减至 {hp}%",
        "Reduce remaining health to {hp}%",
        "残り体力を{hp}%まで減らす",
        "將剩餘體力削減至 {hp}%",
    ),
    "BEGINNING": ("开场", "At quest start", "クエスト開始時", "開場"),
    "REMAIN_HP": (
        "第 {index} 个目标（{name}）剩余体力降至 {extra}%",
        "When target {index} ({name}) reaches {extra}% health",
        "第{index}目標（{name}）の残り体力が{extra}%に達した時",
        "第 {index} 個目標（{name}）剩餘體力降至 {extra}%",
    ),
    "HUNT_NUM": (
        "累计狩猎 {count} 只后",
        "When the hunt count reaches {count}",
        "狩猟数が{count}頭に達した時",
        "累計狩獵 {count} 隻後",
    ),
    "HUNT_NUM_OR_TIME": (
        "累计狩猎 {count} 只或达到计时条件（{extra}）",
        "When the hunt count reaches {count} or the timer condition ({extra}) is met",
        "狩猟数が{count}頭に達するか、時間条件（{extra}）を満たした時",
        "累計狩獵 {count} 隻或達到計時條件（{extra}）",
    ),
    "HUNT_NUM_AND_TIME": (
        "累计狩猎 {count} 只且达到计时条件（{extra}）",
        "When the hunt count reaches {count} and the timer condition ({extra}) is met",
        "狩猟数が{count}頭に達し、かつ時間条件（{extra}）を満たした時",
        "累計狩獵 {count} 隻且達到計時條件（{extra}）",
    ),
    "commonReward": ("基础报酬", "Base rewards", "基本報酬", "基礎報酬"),
    "targetReward": (
        "目标追加报酬",
        "Bonus target rewards",
        "ターゲット追加報酬",
        "目標追加報酬",
    ),
    "questReward": (
        "任务追加报酬",
        "Bonus quest rewards",
        "クエスト追加報酬",
        "任務追加報酬",
    ),
    "actionDefault": ("（默认）", " (default)", "（標準）", "（預設）"),
    "actionVariant": (
        "（变体 {index}）",
        " (variant {index})",
        "（派生{index}）",
        "（變體 {index}）",
    ),
    "arkveld.cHeadAttack": ("头部攻击", "Head attack", "頭部攻撃", "頭部攻擊"),
    "arkveld.cJabWhip": ("锁刃刺击", "Chainblade thrust", "鎖刃突き", "鎖刃刺擊"),
    "arkveld.cTailWhipSlam": ("甩尾下砸", "Tail slam", "尻尾叩きつけ", "甩尾下砸"),
    "arkveld.cTailWhipSpinAttackLeft": (
        "向左回旋甩尾",
        "Left spinning tail whip",
        "左回転尻尾振り",
        "向左迴旋甩尾",
    ),
    "arkveld.cTailWhipSpinAttackRight": (
        "向右回旋甩尾",
        "Right spinning tail whip",
        "右回転尻尾振り",
        "向右迴旋甩尾",
    ),
    "arkveld.cAllWhipCrossAttack": (
        "双锁刃交叉攻击",
        "Dual chainblade cross attack",
        "両鎖刃の交差攻撃",
        "雙鎖刃交叉攻擊",
    ),
    "fireInWater": (
        "水中点火弹体状态下的火属性攻击",
        "Fire-element attacks while the ignition projectile is in water",
        "点火弾が水中にある状態での火属性攻撃",
        "水中點火彈體狀態下的火屬性攻擊",
    ),
    "wingMidCharge": (
        "翼部攻击命中 · 翼部中度带电",
        "Wing hit · partially charged wing",
        "翼の攻撃が命中・翼の帯電が中段階",
        "翼部攻擊命中 · 翼部中度帶電",
    ),
    "wingMaxCharge": (
        "翼部攻击命中 · 翼部完全带电",
        "Wing hit · fully charged wing",
        "翼の攻撃が命中・翼の帯電が最大",
        "翼部攻擊命中 · 翼部完全帶電",
    ),
    "tailMidCharge": (
        "尾部攻击命中 · 尾部中度带电",
        "Tail hit · partially charged tail",
        "尻尾の攻撃が命中・尻尾の帯電が中段階",
        "尾部攻擊命中 · 尾部中度帶電",
    ),
    "tailMaxCharge": (
        "尾部攻击命中 · 尾部完全带电",
        "Tail hit · fully charged tail",
        "尻尾の攻撃が命中・尻尾の帯電が最大",
        "尾部攻擊命中 · 尾部完全帶電",
    ),
    "failedSpecialBoost": (
        "特殊攻击失败后的攻击强化期间",
        "While attack is boosted after a failed special attack",
        "特殊攻撃の失敗後、攻撃力が上昇している間",
        "特殊攻擊失敗後的攻擊強化期間",
    ),
    "scarredShell": (
        "击中留有旧伤的头部或翼部护壳",
        "Hit a head or wing shell with an old scar",
        "古傷のある頭部・翼の外殻に命中",
        "擊中留有舊傷的頭部或翼部護殼",
    ),
    "FacialTongueGas": (
        "面前舌部喷气",
        "Frontal tongue gas burst",
        "正面への舌ガス噴出",
        "面前舌部噴氣",
    ),
    "ApproachTongueGas": (
        "近身舌部喷气",
        "Close-range tongue gas burst",
        "近距離での舌ガス噴出",
        "近身舌部噴氣",
    ),
    "AllureDetonationSign": (
        "诱爆预兆",
        "Triggered detonation warning",
        "誘爆の予兆",
        "誘爆預兆",
    ),
    "TongueGasBreath_00": (
        "舌部喷气吐息（近段）",
        "Tongue gas breath (near segment)",
        "舌のガスブレス（手前）",
        "舌部噴氣吐息（近段）",
    ),
    "TongueGasBreath_01": (
        "舌部喷气吐息（中段）",
        "Tongue gas breath (middle segment)",
        "舌のガスブレス（中間）",
        "舌部噴氣吐息（中段）",
    ),
    "AutoGasEruptionSign_Event": (
        "自动喷气预兆（活动）",
        "Automatic gas eruption warning (event)",
        "自動ガス噴出の予兆（イベント）",
        "自動噴氣預兆（活動）",
    ),
    "PoisonGasDrift": ("毒气漂移", "Drifting poison gas", "漂う毒ガス", "毒氣飄移"),
    "earlyPhase": ("初期战斗", "Early combat", "戦闘序盤", "初期戰鬥"),
    "middlePhase": ("中期战斗", "Mid-fight", "戦闘中盤", "中期戰鬥"),
    "finalPhase": ("最终阶段战斗", "Final phase", "最終段階", "最終階段戰鬥"),
    "initialPhase": ("初始阶段战斗", "Initial phase", "初期段階", "初始階段戰鬥"),
    "phaseThree": ("第三阶段战斗", "Third phase", "第3段階", "第三階段戰鬥"),
    "phaseFour": ("第四阶段战斗", "Fourth phase", "第4段階", "第四階段戰鬥"),
}

MISSION_LABELS = {
    locale: {key: names[index] for key, names in _LABELS.items()}
    for index, locale in enumerate(iterable=("zh-hans", "en", "ja", "zh-hant"))
}
