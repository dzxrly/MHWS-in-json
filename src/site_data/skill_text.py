"""Translations of the skill extractor's authored text and applicability labels."""

from functools import cache
import json
from pathlib import Path
import re

from config import ZH_HANS_LANGUAGE_ID
from src.processed_data.skill_details.labels import (
    AMMO_MESSAGES,
    WEAPONS,
    ballistic_names,
)
from src.shared.text.catalog import TextSource

LANGUAGE_COLUMNS = {"en": 0, "ja": 1, "zh-hant": 2}
LIST_SEPARATORS = {"en": ", ", "ja": "、", "zh-hant": "、"}
SEMANTIC_FIELDS = {
    "作用于": "targets",
    "计算": "calculations",
    "条件": "conditions",
}
OFFICIAL_NAMES = {
    **{
        weapon: f"RefEquipment_0001_{index:03}"
        for index, weapon in enumerate(iterable=WEAPONS.values())
    },
    **AMMO_MESSAGES,
    "攀登射击": "ActionGuideDataNameText_Wp11_1517435520",
    "刚射": "ActionGuideDataNameText_Wp11_713120064",
    "飞燕射击": "ActionGuideDataNameText_Wp11_m1212153600",
    "刚连射": "ActionGuideDataNameText_Wp11_m1871211648",
    "迅雷闪击": "ActionGuideDataNameText_Wp11_m1018903168",
    "龙之箭": "ActionGuideDataNameText_Wp11_m125532448",
    "龙之箭·刹那": "ActionGuideDataNameText_Wp11_374745664",
    "龙之千矢": "ActionGuideDataNameText_Wp11_m1657138304",
    "精准回避": "ActionGuideDataNameText_Wp02_m391958560",
    "鬼人回避": "ActionGuideDataNameText_Wp02_1262752256",
    "看破斩": "ActionGuideDataNameText_Wp03_456426976",
    "看破斩·旋": "ActionGuideDataNameText_Wp03_m2117234688",
    "蓄力垫步": "ActionGuideDataNameText_Wp11_1920365056",
    "空中回避": "ActionGuideDataNameText_Wp10_632633472",
    "抵消之曲": "ActionGuideDataNameText_Wp05_m1113914624",
    "滑步": "ActionGuideDataNameText_Wp13_906179136",
    "回避": "ActionGuideDataNameTextCommon_m1832269184",
    "垫步": "ActionGuideDataNameText_Wp07_m847729408",
    "泡沫状态【小】": "EnemyReportSpecialAttackTypeText_NAME_29",
    "半生肉": "Item_IT_10",
    "烤焦的肉": "Item_IT_11",
    "烤熟的肉": "Item_IT_9",
    "恨击Ⅰ": "Skill_419",
    "恨击Ⅱ": "Skill_420",
    "破坏冲动Ⅰ": "Skill_431",
    "破坏冲动Ⅱ": "Skill_432",
    "剥取名人": "Skill_510",
    "豪鬼": "NpcName_NN_19049",
    "绘灵魔法": "ActionGuideDataNameTextCommon_24467",
    "暗黑剑": "ActionGuideDataNameTextCommon_16176",
    "回避衣装": "ActionGuideDataNameText_Wp02_13442",
}
NOTE_NAMES = {
    "bad_blood_1": "恨击Ⅰ",
    "bad_blood_2": "恨击Ⅱ",
    "decimator_1": "破坏冲动Ⅰ",
    "decimator_2": "破坏冲动Ⅱ",
    "carving_master": "剥取名人",
    "akuma": "豪鬼",
    "pictomancy": "绘灵魔法",
    "dark_attack": "暗黑剑",
    "dual_blades": "双刀",
    "hunting_horn": "狩猎笛",
    "evasion_mantle": "回避衣装",
    "offset_melody": "抵消之曲",
    "power_shot": "刚射",
    "flying_swallow_shot": "飞燕射击",
    "dragon_piercer": "龙之箭",
    "instant_dragon_piercer": "龙之箭·刹那",
    "perfect_evade": "精准回避",
}
CHINESE_TEXT = re.compile(pattern=r"[\u3400-\u9fff]")
NOTE_VERSION = re.compile(pattern=r"\b\d+(?:\.\d+){3}\b")
HIT_COUNT = re.compile(pattern=r"计数 _HitCount 为 (\d+)")
WOUND_COUNT = re.compile(pattern=r"本次破坏 (\d+) 处伤口")
EVIDENCE_READ_SKILL = "（按技能等级）"
EVIDENCE_MANUAL = (
    "双刀 cJustDodgeBase.doEnter 在 _IsFromBuff 分支检查 "
    "isWearActiveMantle(A_SKILL_004)，衣装生效时由 cDodge.doEnter 传入类型 5。"
)


@cache
def catalog(*, name: str) -> dict[str, list[str]]:
    path = Path(__file__).with_name("skill_text") / f"{name}.json"
    return json.loads(s=path.read_text(encoding="utf-8"))


class SkillText:
    def __init__(self, *, locale: str, language_id: int, text_source: TextSource):
        self.locale = locale
        self.language_id = language_id
        self.text_source = text_source
        self.column = LANGUAGE_COLUMNS[locale]
        self.list_separator = LIST_SEPARATORS[locale]
        chinese = ballistic_names(
            text_source=text_source,
            language_id=ZH_HANS_LANGUAGE_ID,
        )
        localized = ballistic_names(
            text_source=text_source,
            language_id=language_id,
        )
        self.ballistics = {name: localized[key] for key, name in chinese.items()}

    def translation(self, *, text: str, file: str = "context") -> str:
        if not text or not CHINESE_TEXT.search(text):
            return text
        entry = catalog(name=file).get(text)
        if not entry or not entry[self.column]:
            raise ValueError(f"Missing {self.locale} skill {file} translation: {text}")
        return entry[self.column]

    def context(self, *, text: str, **args: str) -> str:
        if text in OFFICIAL_NAMES:
            return self.official(text=text)
        version = NOTE_VERSION.search(text)
        if version:
            text = NOTE_VERSION.sub(
                repl="{version}",
                string=text,
            )
        translated = self.translation(text=text)
        if "{" not in translated:
            return translated
        # Only authored templates use these placeholders, with their names from
        # the selected game's message catalog.
        for name, original in NOTE_NAMES.items():
            if f"{{{name}}}" in translated:
                args[name] = self.official(text=original)
        if version:
            args["version"] = version.group()
        return translated.format_map(args)

    def official(self, *, text: str) -> str:
        key = OFFICIAL_NAMES[text]
        localized = self.text_source.text(
            key=key,
            language_id=self.language_id,
            named=True,
        )
        if not localized:
            raise ValueError(f"Missing {self.locale} skill label message {key}: {text}")
        return localized

    def applies(self, *, text: str) -> str:
        if text.startswith("受到") and text.endswith("属性攻击时"):
            elements = text.removeprefix("受到").removesuffix("属性攻击时")
            labels = self.list_separator.join(
                self.context(text=element)
                for element in re.split(
                    pattern="[、或]",
                    string=elements,
                )
            )
            return self.context(
                text="受到{elements}属性攻击时",
                elements=labels,
            )
        group = ""
        if text.startswith("【"):
            group, _, text = text.removeprefix("【").partition("】")
            group = self.list_separator.join(
                self.ballistics.get(weapon) or self.official(text=weapon)
                for weapon in group.split("、")
            )
        labels = self.list_separator.join(
            self.ballistics.get(label) or self.context(text=label)
            for label in re.split(
                pattern=r"、(?![^（]*）)",
                string=text,
            )
            if label
        )
        if not group:
            return labels
        if self.locale == "en":
            return f"{group}: {labels}" if labels else group
        return f"【{group}】{labels}"

    def situation(self, *, text: str) -> str:
        if "；" in text:
            return self.list_separator.join(
                self.situation(text=part) for part in text.split("；")
            )
        if match := re.fullmatch(pattern=r"参数(\d+) 为 (true|false)", string=text):
            return self.context(
                text="参数{index} 为 {value}", index=match[1], value=match[2]
            )
        if text.startswith("使用数据 "):
            return self.context(
                text="使用数据 {field}", field=text.removeprefix("使用数据 ")
            )
        for pattern, template in (
            (HIT_COUNT, "计数 _HitCount 为 {count}"),
            (WOUND_COUNT, "本次破坏 {count} 处伤口"),
        ):
            if match := pattern.fullmatch(text):
                return self.context(
                    text=template,
                    count=match.group(1),
                )
        return self.context(text=text)

    def evidence(self, *, text: str) -> str:
        if not text:
            return ""
        if ("。" + EVIDENCE_MANUAL) in text:
            start, _, follow_up = text.partition("。")
            period = ". " if self.locale == "en" else "。"
            return (
                self.evidence(text=start)
                + period
                + self.context(text=EVIDENCE_MANUAL)
                + (" " if self.locale == "en" else "")
                + self.context(text=follow_up.removeprefix(EVIDENCE_MANUAL))
            )
        if text in catalog(name="context"):
            return self.context(text=text)
        if text.endswith(EVIDENCE_READ_SKILL):
            body = text.removesuffix(EVIDENCE_READ_SKILL)
            return self.evidence(text=body) + self.context(text=EVIDENCE_READ_SKILL)
        text = text.replace(
            "、",
            self.list_separator,
        )
        if self.locale == "en":
            text = text.replace(
                "（",
                " (",
            ).replace(
                "）",
                ")",
            )
        return self.translation(text=text)

    def effect(self, *, effect: dict) -> dict:
        meaning = effect["meaning"]
        return {
            **effect,
            "name": self.translation(
                text=effect["name"],
                file="names",
            ),
            "meaning": {
                **{
                    field: self.translation(
                        text=meaning[field],
                        file=file,
                    )
                    for field, file in SEMANTIC_FIELDS.items()
                },
                "单位": self.context(text=meaning["单位"]),
                "依据": self.evidence(text=meaning["依据"]),
            },
            "rows": [
                {
                    **row,
                    "applies": self.applies(text=row["applies"]),
                    "situation": self.situation(text=row["situation"]),
                    "values": {
                        level: {
                            **value,
                            "text": " / ".join(
                                self.context(text=part)
                                for part in value["text"].split(" / ")
                            ),
                        }
                        for level, value in row["values"].items()
                    },
                }
                for row in effect["rows"]
            ],
        }
