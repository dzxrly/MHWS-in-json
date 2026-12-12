"""Interpret animation paths without changing the original hit values."""

from math import isfinite

STAGES = ("first", "second", "additional", "shell", "main")
BRANCHES = ("red", "horn_neutral", "horn_sliding", "horn_landing")

_REQUIRED_TYPES = {
    "bankId": (int,),
    "motionId": (int,),
    "startFrame": (int, float),
    "endFrame": (int, float, type(None)),
}
_OPTIONAL_TYPES = {
    "chargeLevel": (int,),
    "excludeChargeMask": (int,),
    "enhanced": (bool,),
    "mantle": (bool,),
    "stage": (str,),
    "skill": (str,),
    "minChargeLevel": (int,),
    "actionClass": (str,),
    "branch": (str,),
    "unknownFilters": (bool,),
    "triggerFrame": (int, float),
}


def validate_motion_paths(*, paths, where: str) -> None:
    if not isinstance(paths, list) or not paths:
        raise ValueError(f"{where} must be a non-empty array")
    for index, path in enumerate(iterable=paths):
        location = f"{where}[{index}]"
        if not isinstance(path, dict):
            raise ValueError(f"{location} must be an object")
        for field, types in {**_REQUIRED_TYPES, **_OPTIONAL_TYPES}.items():
            if field in _OPTIONAL_TYPES and field not in path:
                continue
            value = path.get(field)
            if field not in path or type(value) not in types:
                expected = " or ".join(t.__name__ for t in types)
                raise ValueError(f"{location}.{field} must be {expected}")
            if isinstance(value, float) and not isfinite(value):
                raise ValueError(f"{location}.{field} must be finite")
            if isinstance(value, str) and not value.strip():
                raise ValueError(f"{location}.{field} must be non-empty")
        for field, allowed in (("stage", STAGES), ("branch", BRANCHES)):
            if field in path and path[field] not in allowed:
                raise ValueError(f"{location}.{field} is unsupported: {path[field]!r}")
        if path.get("excludeChargeMask", 0) < 0:
            raise ValueError(f"{location}.excludeChargeMask must be non-negative")


def motion_path_frames(*, path):
    """Return the hit start, hit end and projectile trigger as separate values."""
    start = path["startFrame"]
    end = path["endFrame"]
    trigger = path.get("triggerFrame")
    if trigger is not None and (path.get("stage") == "shell" or end is None):
        return None, None, trigger
    return start, end, trigger


def motion_path_stage(*, path, locale: str) -> str | None:
    stage = path.get("stage")
    if stage == "shell" and path.get("skill") == "HunterSkill_240":
        stage = "dark_wave"
    return motion_path_label(key=stage, locale=locale) if stage else None


def motion_path_conditions(*, path, locale: str) -> tuple[str, ...]:
    labels = []
    if "chargeLevel" in path:
        labels.append(
            motion_path_label(
                key="charge",
                locale=locale,
                level=path["chargeLevel"],
            )
        )
    if mask := path.get("excludeChargeMask", 0):
        levels = ", ".join(
            f"Lv.{level}" for level in range(mask.bit_length()) if mask & (1 << level)
        )
        labels.append(
            motion_path_label(key="exclude_charge", locale=locale, levels=levels)
        )
        if path.get("enhanced") and (path["bankId"], path["motionId"]) == (20, 248):
            level = {0xE: 0, 0xD: 1, 0xB: 2, 0x7: 3}.get(mask)
            if level is not None:
                labels.append(
                    motion_path_label(
                        key="enhanced_charge_equivalent",
                        locale=locale,
                        level=level,
                    )
                )
    for field in ("enhanced", "mantle"):
        if field in path:
            key = field if path[field] else f"no_{field}"
            labels.append(motion_path_label(key=key, locale=locale))
    if "skill" in path:
        skill = path["skill"]
        if skill == "HunterSkill_240":
            skill = motion_path_label(key=skill, locale=locale)
        labels.append(motion_path_label(key="skill", locale=locale, skill=skill))
    if "minChargeLevel" in path:
        labels.append(
            motion_path_label(
                key="min_charge",
                locale=locale,
                level=path["minChargeLevel"],
            )
        )
    branch = path.get("branch")
    if branch:
        labels.append(motion_path_label(key=branch, locale=locale))
    if "actionClass" in path:
        variant = path["actionClass"].rsplit(".", 1)[-1]
        if variant == "cSpiritVerticalSlash2":
            labels.append(motion_path_label(key=variant, locale=locale))
        elif not (
            path.get("skill") == "HunterSkill_240" and variant in _DARK_WAVE_ACTIONS
        ) and (branch is None or _BRANCH_BY_CLASS.get(variant) != branch):
            labels.append(
                motion_path_label(key="action_class", locale=locale, name=variant)
            )
    if path.get("unknownFilters"):
        labels.append(motion_path_label(key="unknown_filters", locale=locale))
    return tuple(labels)


_DARK_WAVE_ACTIONS = {
    "cVerticalSlash",
    "cStrongVerticalSlash",
    "cSpiritVerticalSlashLv4",
}
_BRANCH_BY_CLASS = {
    "cMikiriSlash": "red",
    "cMStart1": "horn_neutral",
    "cWpSlidingSpOn": "horn_sliding",
    "cJumpM_StartLand": "horn_landing",
}

# English, Japanese, Traditional Chinese, Simplified Chinese.
_LABELS = {
    "sheet": (
        "Animation Hit Paths",
        "アニメーション判定",
        "動畫判定路徑",
        "动画判定路径",
    ),
    "source_row": ("Source row", "参照行", "來源列", "来源行"),
    "move": ("Action", "アクション", "招式", "招式"),
    "animation": (
        "Animation (bank/ID)",
        "アニメーション（バンク/ID）",
        "動畫（庫／編號）",
        "动画（库／编号）",
    ),
    "stage": ("Stage", "段階", "階段", "阶段"),
    "hit_start": ("Hit start frame", "判定開始フレーム", "命中起始影格", "命中起始帧"),
    "hit_end": ("Hit end frame", "判定終了フレーム", "命中結束影格", "命中结束帧"),
    "trigger_header": (
        "Projectile trigger frame",
        "弾の発生フレーム",
        "投射物觸發影格",
        "投射物触发帧",
    ),
    "conditions": ("Conditions", "条件", "條件", "条件"),
    "first": ("First hit", "初段", "首段", "首段"),
    "second": ("Second hit", "二段目", "第二段", "第二段"),
    "additional": ("Additional hit", "追加判定", "追加判定", "追加判定"),
    "shell": ("Projectile", "弾", "投射物", "投射物"),
    "main": ("Main hit", "メイン判定", "主要判定", "主判定"),
    "charge": (
        "Internal charge Lv.{level}",
        "内部溜め Lv.{level}",
        "內部蓄力 Lv.{level}",
        "内部蓄力 Lv.{level}",
    ),
    "exclude_charge": (
        "Excludes internal charge {levels}",
        "内部溜め {levels} を除く",
        "排除內部蓄力 {levels}",
        "排除内部蓄力 {levels}",
    ),
    "min_charge": (
        "Internal charge Lv.{level} or higher",
        "内部溜め Lv.{level} 以上",
        "內部蓄力 Lv.{level} 以上",
        "内部蓄力 Lv.{level} 及以上",
    ),
    "enhanced_charge_equivalent": (
        "Matches Lv.{level} within internal charge Lv.0–3",
        "内部溜め Lv.0～3 の範囲では Lv.{level} に相当",
        "在內部蓄力 Lv.0–3 中對應 Lv.{level}",
        "在内部蓄力 Lv.0–3 中对应 Lv.{level}",
    ),
    "enhanced": (
        "Enhanced True Charged Slash",
        "真・溜め斬りの強化あり",
        "真蓄力斬已強化",
        "真蓄力斩已强化",
    ),
    "no_enhanced": (
        "True Charged Slash without the enhancement",
        "真・溜め斬りの強化なし",
        "真蓄力斬未強化",
        "真蓄力斩未强化",
    ),
    "mantle": (
        "Corrupted Mantle active",
        "蝕攻の装衣の効果中",
        "蝕攻衣裝生效中",
        "蚀攻衣装生效中",
    ),
    "no_mantle": (
        "Corrupted Mantle inactive",
        "蝕攻の装衣の効果なし",
        "蝕攻衣裝未生效",
        "蚀攻衣装未生效",
    ),
    "HunterSkill_240": ("Dark Arts", "ダークアーツ", "暗技", "暗技"),
    "dark_wave": ("Dark Wave projectile", "暗波の弾", "暗波投射物", "暗波投射物"),
    "skill": ("{skill} active", "{skill} 発動中", "{skill} 生效中", "{skill} 生效中"),
    "red": ("Red Spirit Gauge", "練気ゲージが赤", "練氣計量表為紅色", "练气槽为红色"),
    "horn_neutral": (
        "First performance strike, neutral direction, no preceding backward attack",
        "演奏の初段、方向入力なし、直前の後方攻撃なし",
        "演奏首段、無方向輸入、前一招未向後攻擊",
        "演奏首段、无方向输入、前一招未向后攻击",
    ),
    "horn_sliding": (
        "First neutral performance strike from a slide, no preceding backward attack",
        "スライディングからの演奏初段、方向入力なし、直前の後方攻撃なし",
        "由滑行接無方向輸入的演奏首段，前一招未向後攻擊",
        "由滑行接无方向输入的演奏首段，前一招未向后攻击",
    ),
    "horn_landing": (
        "Landing performance strike",
        "着地時の演奏攻撃",
        "落地演奏攻擊",
        "落地演奏攻击",
    ),
    "cSpiritVerticalSlash2": (
        "Enhanced True Charged Slash variant",
        "真・溜め斬りの強化動作",
        "真蓄力斬強化動作分支",
        "真蓄力斩强化动作分支",
    ),
    "action_class": (
        "Action variant ({name})",
        "動作の派生（{name}）",
        "招式分支（{name}）",
        "招式分支（{name}）",
    ),
    "unknown_filters": (
        "Some hit conditions are unresolved",
        "未解析の判定条件あり",
        "部分判定條件尚未解析",
        "部分判定条件尚未解析",
    ),
    "animation_id": (
        "Animation {bank}/{motion}",
        "アニメーション {bank}/{motion}",
        "動畫 {bank}/{motion}",
        "动画 {bank}/{motion}",
    ),
    "hit_frame": (
        "Hit frame {frame}",
        "判定フレーム {frame}",
        "命中影格 {frame}",
        "命中第 {frame} 帧",
    ),
    "hit_range": (
        "Hit frames {start}–{end}",
        "判定フレーム {start}～{end}",
        "命中影格 {start}–{end}",
        "命中第 {start}–{end} 帧",
    ),
    "trigger": (
        "Projectile triggers at frame {frame}",
        "弾の発生フレーム {frame}",
        "投射物於影格 {frame} 觸發",
        "投射物在第 {frame} 帧触发",
    ),
    "and": (" · ", "・", "、", "、"),
    "or": (" or ", " または ", " 或 ", " 或 "),
}


def motion_path_label(*, key: str, locale: str, **values) -> str:
    index = {"ja": 1, "ja-jp": 1, "zh-hant": 2, "zh-hans": 3}.get(locale.casefold(), 0)
    return _LABELS[key][index].format(**values)
