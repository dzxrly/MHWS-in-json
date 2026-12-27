"""Resolve bowgun labels and ammo names from the current game's message tables."""

import json
from pathlib import Path

from src.shared.text.bowgun import bowgun_message, compressed_ammo_template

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
    # The manual entry for WP13_EXP_BOOST_KICKUP_SHOOT omits the boost icon.
    "kick": "ActionGuideDataNameText_Wp13_MR_6419",
    "custom0": "RefStatus_0006_008_01",
    "custom1": "RefStatus_0006_008_02",
    "custom2": "RefStatus_0006_008_03",
    "compress": "ActionGuideDataNameText_Wp12_MR_28603",
}


def export_bowgun_text(*, output_dir, representatives, text_source, ammo):
    base_guids = {
        binding.internal_name: binding.name_guid
        for binding in representatives.values()
        if binding.scope == "Ammo"
        and binding.resource_role == "ammo"
        and not binding.internal_name.startswith("COMP_")
        and binding.name_source == "weapon_gun_static_item_table"
    }

    messages = LABEL_MESSAGES.copy()
    for row in ammo:
        for hit in row["hits"]:
            if "fixedStatus" in hit:
                symbol = hit["fixedStatus"]["type"]
                messages[f"status_{symbol}"] = STATUS_MESSAGES[symbol]

    localized = {}
    for locale, language_id in SITE_LANGUAGES.items():
        labels = {
            label: bowgun_message(
                text_source=text_source,
                language_id=language_id,
                key=key,
            )
            for label, key in messages.items()
        }
        template = compressed_ammo_template(
            text_source=text_source,
            language_id=language_id,
        )
        names = {
            internal: bowgun_message(
                text_source=text_source,
                language_id=language_id,
                key=guid,
                named=False,
            )
            for internal, guid in base_guids.items()
        }
        rows = []
        for row in ammo:
            internal = row["id"]
            if internal.startswith("COMP_"):
                name = template.format(names[row["paired"]])
            else:
                name = names[internal]
            rows.append({"id": internal, "name": name})
        localized[locale] = {"labels": labels, "ammo": rows}

    for locale, index in localized.items():
        path = Path(output_dir) / locale / OUTPUT_NAME
        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )
        path.write_text(
            data=json.dumps(
                obj=index,
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
