"""Resolve bowgun labels and ammo names from the game's message tables."""

import json
from pathlib import Path

from src.shared.text.catalog import TextPolicy, content_at

from .hit_status import STATUS_MESSAGES
from .locales import SITE_LANGUAGES

OUTPUT_NAME = "bowgun_ammo/index.json"
LABEL_MESSAGES = {
    "heavy": "RefEquipment_0001_012",
    "light": "RefEquipment_0001_013",
    "ballistics": "SkillCommon_m420608864",
    "motion": "ActionGuideDataNameText_Wp13_m1628573952",
    "rapid": "RefStatus_0008_004_01",
    "variable": "ActionGuideDataNameText_Wp13_1238769920",
    "rapidLast": "ActionGuideDataNameText_Wp13_1309811840",
    "custom0": "RefStatus_0006_008_01",
    "custom1": "RefStatus_0006_008_02",
    "custom2": "RefStatus_0006_008_03",
}


def _message(*, entries, language_id, key):
    text = content_at(
        contents=entries.get(key),
        language_id=language_id,
        policy=TextPolicy.MISSION,
    ).strip()
    if not text:
        raise ValueError(
            f"Missing or rejected bowgun text for language {language_id}: {key}"
        )
    return text


def export_bowgun_text(*, output_dir, representatives, text_source, ammo):
    base_guids = {
        binding.internal_name: binding.name_guid
        for binding in representatives.values()
        if binding.scope == "Ammo"
        and binding.resource_role == "ammo"
        and binding.name_source == "weapon_gun_static_item_table"
    }

    messages = LABEL_MESSAGES.copy()
    for row in ammo:
        for hit in row["hits"]:
            if "fixedStatus" in hit:
                symbol = hit["fixedStatus"]["type"]
                messages[f"status_{symbol}"] = STATUS_MESSAGES[symbol]

    for locale, language_id in SITE_LANGUAGES.items():
        labels = {
            label: _message(
                entries=text_source.name_contents,
                language_id=language_id,
                key=key,
            )
            for label, key in messages.items()
        }
        rows = [
            {
                "id": row["id"],
                "name": _message(
                    entries=text_source.guid_contents,
                    language_id=language_id,
                    key=base_guids[row["id"]],
                ),
            }
            for row in ammo
        ]
        path = Path(output_dir) / locale / OUTPUT_NAME
        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )
        path.write_text(
            data=json.dumps(
                obj={"labels": labels, "ammo": rows},
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
