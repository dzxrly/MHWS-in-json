"""Localized presentation for the shared battle graph and original evidence."""

from functools import cache
import json
from pathlib import Path
import re

from src.shared.source.user3 import normalize

from .locales import SITE_LANGUAGES
from .missions import STAGE_TEXT

_COLUMNS = {"en": 0, "ja": 1, "zh-hant": 2}
_GROUPS = {
    "与玩家战斗": "player",
    "与其他怪物": "monster",
    "非战斗与生态": "ecology",
    "未分类行为表": "other",
    "接入位置待核查的局部分支": "unattached",
}
_CONTEXT_LABELS = {
    "enemy_command_work_valid": "怪物的行为表命令上下文有效",
    "self_target_context_valid": "怪物的目标模块有效",
    "selected_hunter_context_valid": "当前目标玩家的角色有效",
    "selected_hunter_lookup_found": "能查到当前目标玩家",
    "selected_hunter_character_valid": "当前目标玩家的角色有效",
    "self_extend_valid": "怪物自身的专用扩展对象有效",
    "selected_enemy_context_ready": "目标为怪物时，其 Context 已完成初始化",
    "ordinary_combat_snapshot": "仍是本次普通战斗选招",
    "ai_state_current": "当前 AI 状态",
    "ai_state_pending": "待切换 AI 状态",
    "btable_request_action_mask": "行为表动作请求屏蔽标志",
    "request_actor_net_info_exists": "actor 含有网络信息",
}
_COMPARISONS = {"eq": "=", "ne": "≠", "lt": "<", "le": "≤", "gt": ">", "ge": "≥"}
_OPPOSITE = {"eq": "ne", "ne": "eq", "lt": "ge", "le": "gt", "gt": "le", "ge": "lt"}
_HAN = re.compile(pattern=r"[\u3400-\u9fff]")
_SEPARATORS = {
    " · ": (" · ", " · ", " · "),
    "、": (", ", "、", "、"),
    "，并且": (" and ", "、かつ", "，且"),
    "，或者": (" or ", "、または", "，或"),
}


def composite_description(*, condition, phrase):
    # PlayerCompiler joins generated boolean expressions with these separators.
    return (
        condition["op"] in ("all", "any")
        and phrase
        and any(separator in phrase for separator in ("，并且", "，或者"))
    )


@cache
def _translation_rows(*, name):
    path = Path(__file__).with_name(name=name)
    result = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        source, *translations = line.split("\t")
        if (
            source in result
            or len(translations) != len(_COLUMNS)
            or not all(translations)
        ):
            raise ValueError(f"Invalid monster translation row in {name}: {source}")
        result[source] = tuple(translations)
    return result


@cache
def _authored_phrases():
    result = {}
    for name in (
        "enemy_action_text.tsv",
        "enemy_battle_text.tsv",
        "enemy_battle_extra.tsv",
        "enemy_battle_inputs.tsv",
        "enemy_flow_text.tsv",
    ):
        # The input and condition glossaries can contain a term used elsewhere.
        result.update(_translation_rows(name=name))
    return result


@cache
def _patterns():
    return tuple(
        (re.compile(pattern=source), translations)
        for source, translations in _translation_rows(
            name="enemy_battle_patterns.tsv"
        ).items()
    )


def official_monster_names(*, repository, text_source):
    """Read the player-visible name for each stable EnemyData identifier."""
    entries = repository.table(
        relative_path="STM/GameDesign/Common/Enemy/EnemyData.user.3.json"
    )
    name_guids = {}
    for row in entries:
        enemy_id, guid = row.get("enemyId"), row.get("EnemyName")
        if enemy_id and guid:
            if enemy_id in name_guids and name_guids[enemy_id] != guid:
                raise ValueError(f"Conflicting EnemyName GUID for {enemy_id}")
            name_guids[enemy_id] = guid
    return {
        locale: {
            enemy_id: text_source.text(
                key=guid,
                language_id=language,
            )
            or text_source.text(
                key=guid,
                language_id=1,
            )
            or enemy_id
            for enemy_id, guid in name_guids.items()
        }
        for locale, language in SITE_LANGUAGES.items()
    }


def part_types(*, tree, tables, repository):
    """Match reviewed part checks by node and by the game's part GUID or enum."""
    enemy_id = tree["enemyId"]
    base, variant, _ = enemy_id.split("_")
    base = "Em" + base[2:]
    path = (
        repository.root
        / f"STM/GameDesign/Enemy/{base}/{variant}/Data/{base}_{variant}_Param_Parts.user.3.json"
    )
    raw_parts = {}
    if path.is_file():
        body = json.loads(s=path.read_text(encoding="utf-8"))[0][
            "app.user_data.EmParamParts"
        ]
        array = next(iter(body["_PartsArray"].values()))["_DataArray"]
        for item in array:
            definition = next(iter(item.values()))
            raw_parts[definition["_InstanceGuid"]] = definition["_PartsType"]
    result = {}
    for table in tables:
        for node in table["nodes"]:
            ref = f"{table['tableGuid']}/{node['id']}"
            binding = node.get("partBinding")
            riding = node.get(
                "argument",
                {},
            ).get("_EditPartsGuid")
            if binding is not None:
                result[ref] = (
                    normalize(value=node["argument"]["_EditType"]),
                    binding["definition"]["_PartsType"],
                )
            elif riding and node.get("sceneInput") == "riding_part":
                guid = next(iter(riding.values()))
                result[ref] = (
                    node["sceneInput"],
                    raw_parts.get(
                        guid,
                        guid[:8],
                    ),
                )
    return result


class BattleText:
    def __init__(self, locale, monster_names, text_source):
        self.locale = locale
        self.column = _COLUMNS.get(locale)
        self.monster_names = monster_names
        self.text_source = text_source
        self.phrases = {}
        self.attempted = {}

    def translate(self, phrase):
        if self.column is None or not phrase or not _HAN.search(string=phrase):
            return phrase
        if phrase not in self.attempted:
            self.attempted[phrase] = self.translate_phrase(phrase=phrase)
        return self.attempted[phrase]

    def translate_phrase(self, phrase):
        row = _authored_phrases().get(phrase)
        if row:
            return row[self.column]
        if "。" in phrase.rstrip("。"):
            parts = [
                self.translate(phrase=part + "。") or self.translate(phrase=part)
                for part in phrase.rstrip("。").split("。")
            ]
            if all(parts):
                separator = (" ", "", "")[self.column]
                stop = (".", "。", "。")[self.column]
                return separator.join(
                    part if part.endswith(stop) else part + stop for part in parts
                )
        for separator, localized in _SEPARATORS.items():
            if separator in phrase:
                parts = [
                    self.translate(phrase=part) for part in phrase.split(separator)
                ]
                if all(parts):
                    return localized[self.column].join(parts)
        for pattern, translations in _patterns():
            match = pattern.fullmatch(string=phrase)
            if match:
                parts = [self.translate(phrase=part) for part in match.groups()]
                if all(part is not None for part in parts):
                    return translations[self.column].format(*parts)
        return None

    def part_label(self, description):
        kind, value = description
        number, separator, internal = value.partition("] ")
        name = value
        if separator:
            name = (
                self.text_source.text(
                    key="EnemyPartsTypeName_"
                    + number.lstrip("[").replace(
                        "-",
                        "m",
                        1,
                    ),
                    language_id=SITE_LANGUAGES[self.locale],
                    named=True,
                )
                or internal
            )
        if kind == "riding_part":
            templates = ("Rider mounted on {0}", "乗り手が{0}にいる", "騎乘者位於{0}")
        elif kind == "BREAK":
            templates = (
                "{0} break count > 0",
                "{0}の破壊回数 > 0",
                "{0}的破壞次數 > 0",
            )
        elif kind == "BREAK_ALL":
            templates = (
                "{0} break count > 0 and at its maximum",
                "{0}の破壊回数 > 0 かつ上限に到達",
                "{0}的破壞次數 > 0 且達到上限",
            )
        else:
            raise ValueError(f"Unknown part check: {kind}")
        return templates[self.column].format(name)

    def required(self, value):
        translated = self.translate(phrase=value)
        if value and translated is None:
            raise ValueError(
                f"Missing battle text translation ({self.locale}): {value}"
            )
        return translated

    def phrase(self, value, *, required=False):
        translated = (
            self.required(value=value) if required else self.translate(phrase=value)
        )
        if translated is not None and translated != value:
            self.phrases[value] = translated
        return translated

    def describe(self, condition, inputs):
        op = condition["op"]
        if op == "compare":
            key = condition["key"]
            field = inputs.get(
                key,
                {},
            )
            label = field.get("label") or self.translate(
                phrase=_CONTEXT_LABELS.get(
                    key,
                    key,
                )
            )
            if condition.get("otherKey"):
                right = (
                    inputs.get(
                        condition["otherKey"],
                        {},
                    ).get("label")
                    or condition["otherKey"]
                )
            else:
                value = condition["value"]
                if key in ("self_enemy_id", "selected_enemy_id"):
                    right = self.monster_names.get(
                        value,
                        value,
                    )
                    label = self.translate(
                        phrase="本怪物" if key == "self_enemy_id" else "当前目标怪物"
                    )
                else:
                    right = next(
                        (
                            option["label"]
                            for option in field.get(
                                "options",
                                [],
                            )
                            if type(option["value"]) is type(value)
                            and option["value"] == value
                        ),
                        (
                            self.translate(phrase="是" if value else "否")
                            if type(value) is bool
                            else str(value)
                        ),
                    )
            return f"{label} {_COMPARISONS[condition['operator']]} {right}"
        if op == "unknown":
            return self.translate(phrase=condition.get("reason")) or self.translate(
                phrase="此处仍有未核实的逻辑"
            )
        if op == "not":
            not_prefix = ("Not", "否定", "不符合")[self.column]
            return f"{not_prefix} ({self.describe(condition=condition['item'], inputs=inputs,)})"
        if op in ("all", "any"):
            if not condition["items"]:
                return self.translate(
                    phrase=(
                        "按此处的资源参数，条件恒成立"
                        if op == "all"
                        else "按此处的资源参数，条件恒不成立"
                    )
                )
            parts = dict.fromkeys(
                (
                    self.describe(
                        condition=item,
                        inputs=inputs,
                    )
                    if item["op"] not in ("all", "any")
                    else f"({self.describe(condition=item, inputs=inputs,)})"
                )
                for item in condition["items"]
            )
            joiners = (
                (" and ", "、かつ", "，且"),
                (" or ", "、または", "，或"),
            )
            return joiners[op == "any"][self.column].join(parts)
        if op == "table_history_interval":
            labels = (
                "Remapped random remainder",
                "変換後の乱数の余り",
                "重新對應後的隨機餘數",
            )
            return f"{labels[self.column]} ≤ {condition['threshold']}"
        raise ValueError(f"Unknown battle graph condition: {op}")

    def input(self, key, field, part_label):
        localized = part_label or self.required(value=field.get("label")) or key
        hint = self.required(value=field.get("hint"))
        options = []
        for option in field.get(
            "options",
            [],
        ):
            value = option["value"]
            label = (
                self.monster_names.get(value) if key == "selected_enemy_id" else None
            )
            label = label or self.translate(phrase=option.get("label"))
            if key == "self_current_stage_no" and label in STAGE_TEXT:
                name = self.text_source.text(
                    key=STAGE_TEXT[label],
                    language_id=SITE_LANGUAGES[self.locale],
                    named=True,
                )
                if name:
                    label = f"{label} · {name}"
            if label is None:
                if isinstance(
                    value,
                    dict,
                ):
                    lower = "≤" if value["minClosed"] else "<"
                    upper = "≤" if value["maxClosed"] else "<"
                    label = f"{value['min']} {lower} x"
                    if value["max"] is not None:
                        label += f" {upper} {value['max']}"
                else:
                    label = self.required(value=option.get("label")) or str(value)
            options.append({"label": label, "value": option["value"]})
        return {"label": localized, "hint": hint, "options": options}

    def entry(self, entry):
        raw_group = entry.get("group") or "未分类行为表"
        group_key = _GROUPS.get(
            raw_group,
            "other",
        )
        label = entry["label"].removeprefix("局部分支：").removesuffix("（接入待核查）")
        return {
            "groupKey": group_key,
            "group": self.required(value=raw_group),
            "label": self.required(value=label),
            **(
                {"note": self.required(value=entry["note"])}
                if entry.get("note")
                else {}
            ),
        }

    def node(self, node, inputs, part_label):
        title = node["title"]
        kind = node["kind"]
        if kind == "action":
            if node["nameStatus"] == "explanatory" and title not in _authored_phrases():
                raise ValueError(f"Missing explanatory action translation: {title}")
            self.phrase(
                value=title,
                required=True,
            )
            if technical := node.get("technicalName"):
                self.phrase(
                    value=technical,
                    required=True,
                )
            return
        override = {}
        if kind == "condition":
            condition = node["condition"]
            if part_label:
                true_text, false_text = (
                    ("{0}: true", "{0}: false"),
                    ("{0}：成立", "{0}：不成立"),
                    ("{0}成立", "{0}不成立"),
                )[self.column]
                return {
                    "title": part_label,
                    "presentationTitle": part_label,
                    "technicalTitle": part_label,
                    "trueLabel": true_text.format(part_label),
                    "falseLabel": false_text.format(part_label),
                }
            if condition["op"] == "compare" and condition["key"] in (
                "self_enemy_id",
                "selected_enemy_id",
            ):
                name = self.monster_names.get(
                    condition["value"],
                    condition["value"],
                )
                label = self.translate(
                    phrase=(
                        "当前目标怪物"
                        if condition["key"] == "selected_enemy_id"
                        else "本怪物"
                    )
                )
                direct = f"{label} {_COMPARISONS[condition['operator']]} {name}"
                inverse = "≠" if condition["operator"] == "eq" else "="
                return {
                    "title": direct,
                    "presentationTitle": label,
                    "technicalTitle": direct,
                    "trueLabel": direct,
                    "falseLabel": f"{label} {inverse} {name}",
                }
            if (
                composite_description(
                    condition=condition,
                    phrase=title,
                )
                or self.phrase(value=title) is None
            ):
                override["title"] = self.describe(
                    condition=condition,
                    inputs=inputs,
                )
        else:
            self.phrase(
                value=title,
                required=True,
            )
        if checks := node.get("checks"):
            self.phrase(
                value=checks,
                required=True,
            )
        presentation = node.get(
            "presentation",
            {},
        )
        if text := presentation.get("title"):
            if kind == "condition" and composite_description(
                condition=condition,
                phrase=text,
            ):
                if text != title:
                    override["presentationTitle"] = self.describe(
                        condition=condition,
                        inputs=inputs,
                    )
            elif self.phrase(value=text) is None:
                override["presentationTitle"] = override.get("title") or self.translate(
                    phrase=title
                )
        for branch in ("trueLabel", "falseLabel"):
            source = presentation.get(branch)
            if not source or self.phrase(value=source) is not None:
                continue
            assert kind == "condition"
            if branch == "trueLabel" or condition["op"] != "compare":
                expression = condition
            else:
                expression = dict(
                    condition,
                    operator=_OPPOSITE[condition["operator"]],
                )
            if branch == "falseLabel" and condition["op"] != "compare":
                expression = {"op": "not", "item": condition}
            override[branch] = self.describe(
                condition=expression,
                inputs=inputs,
            )
        return override


def localized_battle_text(
    *, tree, flow, locale, enemy_name, monster_names, parts, text_source
):
    text = BattleText(
        locale=locale,
        monster_names=monster_names,
        text_source=text_source,
    )
    view = tree.get("playerView") or {}
    entries = {
        entry["id"]: text.entry(entry=entry)
        for entry in view.get(
            "entries",
            [],
        )
    }
    inputs, names, node_text, node_phrases = {}, {}, {}, {}
    if locale != "zh-hans":
        part_labels = {
            ref: text.part_label(description=part) for ref, part in parts.items()
        }
        parts_by_input = {}
        for node in view.get(
            "nodes",
            {},
        ).values():
            condition = node.get(
                "condition",
                {},
            )
            if condition.get("op") == "compare" and node["sourceRef"] in part_labels:
                parts_by_input[condition["key"]] = part_labels[node["sourceRef"]]
        for key, field in view.get(
            "inputs",
            {},
        ).items():
            inputs[key] = text.input(
                key=key,
                field=field,
                part_label=parts_by_input.get(key),
            )
        for ref, node in view.get(
            "nodes",
            {},
        ).items():
            override = text.node(
                node=node,
                inputs=inputs,
                part_label=part_labels.get(node["sourceRef"]),
            )
            if override:
                node_text[ref] = {
                    field: node_phrases.setdefault(
                        value,
                        len(node_phrases),
                    )
                    for field, value in override.items()
                    if value is not None
                }
    elif stage := view.get(
        "inputs",
        {},
    ).get("self_current_stage_no"):
        inputs["self_current_stage_no"] = text.input(
            key="self_current_stage_no",
            field=stage,
            part_label=None,
        )
    # Names are the only slice prerendered for details, so no tree needs to be loaded for SEO.
    for node in view.get(
        "nodes",
        {},
    ).values():
        if node["kind"] == "action":
            title = node["title"]
            names.setdefault(
                text.phrases.get(
                    title,
                    title,
                ),
                None,
            )
    for group in flow["layout"]["children"]:
        text.phrase(
            value=group["title"],
            required=True,
        )
        for node in group["children"]:
            if "technicalTitle" not in node_text.get(
                node["id"],
                {},
            ):
                text.phrase(
                    value=node["title"],
                    required=True,
                )
            text.phrase(
                value=node["subtitle"],
                required=True,
            )
    for point in flow["entryPoints"]:
        text.phrase(
            value=point["label"],
            required=True,
        )
    text.phrase(
        value=tree.get(
            "actionNameCatalog",
            {},
        ).get("boundary"),
        required=True,
    )
    return {
        "enemyId": tree["enemyId"],
        "enemyName": enemy_name,
        "actions": list(names),
        "entries": entries,
        "nodes": node_text,
        "nodePhrases": list(node_phrases),
        "inputs": {
            key: {
                "label": field["label"],
                **({"hint": field["hint"]} if field["hint"] else {}),
                "options": [option["label"] for option in field["options"]],
            }
            for key, field in inputs.items()
        },
        "phrases": text.phrases,
    }
