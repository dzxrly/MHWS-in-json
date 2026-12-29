"""Localize player-facing weapon action values without changing workbook rows."""

import json
import os
from pathlib import Path

from config import ACTION_MAP_ENV_VAR, ENUMS_PATH
from src.database.action_values.build import SHEET_NAMES, build_action_value_workbook
from src.shared.action_values.action_map import parse_mapping_conditions
from src.shared.action_values.catalog import (
    load_action_value_catalog,
    mapping_representatives,
)
from src.shared.action_values.boost_labels import boost_label, localized_boost_row
from src.shared.action_values.motion_paths import (
    motion_path_conditions,
    motion_path_frames,
    motion_path_label,
    motion_path_stage,
)
from src.shared.action_values.shell_paths import DISCHARGES, PARENT_HIT_BY_TRIGGER
from src.shared.source.user3 import normalize
from src.shared.text.bowgun import compressed_ammo_names, compressed_ammo_pairs

from .hit_status import STATUS_MESSAGES, fixed_status, status_types
from .locales import SITE_LANGUAGES

OUTPUT_NAME = "weapon_actions/actions.json"
_COPY = json.loads(
    s=Path(__file__).with_name("weapon_action_labels.json").read_text(encoding="utf-8"),
)

ELEMENT_MESSAGES = {
    "NONE": "RefStatus_0003_001",
    "POISON": "EnemyReportWeaponAttributeText_NAME_6",
    "PARALYSE": "EnemyReportWeaponAttributeText_NAME_7",
    "SLEEP": "EnemyReportWeaponAttributeText_NAME_8",
    "BLAST": "EnemyReportWeaponAttributeText_NAME_9",
    "FIRE": "EnemyReportWeaponAttributeText_NAME_1",
    "WATER": "EnemyReportWeaponAttributeText_NAME_2",
    "ELEC": "EnemyReportWeaponAttributeText_NAME_3",
    "ICE": "EnemyReportWeaponAttributeText_NAME_4",
    "DRAGON": "EnemyReportWeaponAttributeText_NAME_5",
}
# The shell rules use WP05_MUSIC_SKILL_HIGH_FREQ_TYPE, the same 1-based order
# used by HighFreqDataText_Wp05.
HORN_MESSAGES = {
    "BLOW": 1,
    "SLASH": 2,
    "ELEM_FIRE": 3,
    "ELEM_WATER": 4,
    "ELEM_ELEC": 5,
    "ELEM_ICE": 6,
    "ELEM_DRAGON": 7,
    "ELEM_POISON": 8,
    "ELEM_PARALYZE": 9,
    "ELEM_SLEEP": 10,
    "ELEM_BLAST": 11,
}
PHIAL_MESSAGES = {
    "GRENADE": "RefStatus_0006_003_02_01",
    "ELEMENT": "RefStatus_0006_003_02_02",
}
BOW_GUIDE_MESSAGES = {
    "NORMAL": "m94638112",
    "QUICK_SHOT": "m1018903168",
    "GOSHA": "713120064",
    "GOSHA_RAPID": "m1871211648",
    "KYOKUSHA": "m1364116608",
    "SPECIAL": "m125532448",
    "SPECIAL_SHORT": "374745664",
    "TWIN": "m1657138304",
    "TSUGIYA": "m966116480",
    "JUMP": "m1212153600",
    "DASH_CLIMB": "1517435520",
    "MULTI_LOCKON": "169799632",
    "STEALTH_SHOT": "5360",
}
# These symbols expose separate hit resources under the same guide action.
BOW_VARIANTS = {
    "NORMAL_TSUGIYA": ("NORMAL", "TSUGIYA"),
    "KYOKUSHA_CHILD": ("KYOKUSHA", "child_projectile"),
    "SPECIAL_HOMING_SHORT": ("SPECIAL_SHORT", "bow_homing"),
    "TSUGIYA_BLAST": ("TSUGIYA", "blast"),
    "TSUGIYA_HOMING_BODY_HIT": ("TSUGIYA", "body_hit"),
    "MULTI_LOCKON_SCAR_HIT": ("MULTI_LOCKON", "scar_hit"),
    "MULTI_LOCKON_SCAR_BLAST": ("MULTI_LOCKON", "scar_blast"),
    "MULTI_LOCKON_SCAR_BLAST_SMALL": ("MULTI_LOCKON", "small_scar_blast"),
    "MULTI_LOCKON_DERIVATION": ("MULTI_LOCKON", "child_projectile"),
    "MULTI_LOCKON_BODY_HIT": ("MULTI_LOCKON", "body_hit"),
    "KYOKUSHA_TSUGIYA": ("KYOKUSHA", "TSUGIYA"),
    "KYOKUSHA_TSUGIYA_BLAST": ("KYOKUSHA", "TSUGIYA", "blast"),
    "EM_RIDE_TSUGIYA": ("TSUGIYA", "mounted"),
    "EM_RIDE_TSUGIYA_BLAST": ("TSUGIYA", "mounted", "blast"),
}


SHELLING_MESSAGES = {
    "NORMAL": "RefStatus_0006_001_01",
    "LONG": "RefStatus_0006_001_02",
    "WIDE": "RefStatus_0006_001_03",
}
SHELLING_MODES = {"BASIC_SHOOT", "CHARGE_SHOOT", "RS_SHOOT"}


def _shell_number(*, value):
    return str(int(value)) if int(value) == value else f"{value:.3f}"


class WeaponText:
    def __init__(self, *, locale, text, ammo_pairs):
        self.locale = locale
        self.text = text
        self.compressed_names = compressed_ammo_names(
            pairs=ammo_pairs,
            text=text,
        )

    def label(self, key, **values):
        return _COPY["labels"][key][self.locale].format(**values)

    def game_name(self, key):
        value = self.text.name_text.get(
            key,
            "",
        ).strip()
        if not value:
            raise ValueError(f"Missing game message {key!r} for {self.locale}")
        return value

    def bow_name(self, arrow):
        if arrow not in BOW_GUIDE_MESSAGES:
            return arrow
        return self.game_name(
            key=f"ActionGuideDataNameText_Wp11_{BOW_GUIDE_MESSAGES[arrow]}"
        )

    def group_name(self, binding):
        if binding is None:
            return self.label(key="unmapped")
        if name := self.compressed_names.get((binding.scope, binding.identity)):
            return name
        if binding.scope == "Wp11" and binding.kind == "Resource":
            bow_name = self.bow_resource_name(binding=binding)
            if bow_name:
                return bow_name
        official = (self.text.get(guid=binding.name_guid) or "").strip()
        if official:
            if official.endswith("<ICON BOOST>"):
                official = (
                    official.removeprefix('<COLOR preset="TXT_EXPBoost1">')
                    .removesuffix("</COLOR><ICON BOOST>")
                    .strip()
                )
                boost = self.label(key="boost_icon")
                if boost.casefold() not in official.casefold():
                    return f"{official} [{boost}]"
            return official
        guide_fallback = _COPY["guide_fallbacks"].get(
            binding.internal_name,
            {},
        )
        if self.locale in guide_fallback:
            return guide_fallback[self.locale]
        if binding.scope == "Wp05" and binding.kind == "Resource":
            match binding.fallback_name:
                case "HIGH_FREQ":
                    return self.label(key="horn_high_freq")
                case "HIBIKI_DAMAGE":
                    return self.label(key="horn_hibiki_damage")
                case "HIBIKI":
                    return self.game_name(key="RefStatus_0006_000_01")
        if binding.kind == "Resource" and binding.name_source == "shell_fixed_enum":
            symbol = binding.internal_name
            if binding.scope == "Wp08" and symbol in DISCHARGES:
                return self.label(key=f"shell_{symbol}")
            if binding.scope == "Ammo" and binding.identity.startswith("shell:Wp13:"):
                if symbol == "SET_BOMB":
                    return self.label(key="shell_SET_BOMB")
                if symbol == "CACTH":
                    return self.label(key="shell_CATCH")
                if symbol in {"BOOST", "PARRY"}:
                    return self.label(key=f"shell_WP13_{symbol}")
            if symbol == "RIDE_FINISH":
                if binding.scope == "Wp12":
                    return self.label(key="shell_EM_RIDE_FINISH")
                if binding.scope in {"Wp00", "Wp06"}:
                    return self.label(key="mounted_finisher")
        if binding.name_source == "insect_attack_type_enum":
            attack = binding.internal_name.removeprefix("INSECT_").lower()
            return (
                f"{self.label(key='kinsect')} · {self.label(key=f'kinsect_{attack}')}"
            )
        if binding.name_source == "rcol_filename":
            label = self.label(key="rcol")
        elif binding.kind == "Resource":
            label = self.label(key="unnamed_resource")
        else:
            label = self.label(key="unnamed_action")
        return f"{label} · {binding.internal_name}" if binding.internal_name else label

    def bow_resource_name(self, binding):
        symbol = binding.fallback_name
        if symbol == "NORMAL_ASKILL_005":
            return f"{self.label(key='additional_arrow')} (ASkill005)"
        if symbol == "EM_RIDE_FINISH":
            return self.label(key="mounted_finisher")
        stem, separator, level = symbol.rpartition("_LV")
        if not separator or not level.isdecimal():
            stem, level = symbol, ""
        if stem in BOW_VARIANTS:
            labels = [
                (
                    self.bow_name(arrow=part)
                    if part in BOW_GUIDE_MESSAGES
                    else self.label(key=part)
                )
                for part in BOW_VARIANTS[stem]
            ]
        elif stem.endswith("_HOMING"):
            labels = [
                self.bow_name(arrow=stem.removesuffix("_HOMING")),
                self.label(key="bow_homing"),
            ]
        elif stem in BOW_GUIDE_MESSAGES:
            labels = [self.bow_name(arrow=stem)]
        else:
            return None
        if level:
            labels.append(
                self.label(
                    key="charge_level",
                    level=level,
                )
            )
        return " · ".join(labels)

    def condition_labels(
        self, *, conditions, scope, group_name, confidence, porter_shot
    ):
        labels = []
        selections = []
        paths = []
        for condition in conditions:
            if condition["kind"] == "shell_path":
                paths.append(condition)
                continue
            label = self.condition(
                condition=condition,
                scope=scope,
                group_name=group_name,
            )
            if condition["kind"] == "motion_selection":
                if label not in selections:
                    selections.append(label)
                continue
            labels.append(label)
        if paths:
            if confidence == "derived":
                labels.append(self.label(key="shell_derived"))
            labels.append(
                self.shell_conditions(
                    paths=paths,
                    scope=scope,
                    porter_shot=porter_shot
                    and all(path.get("shellType") == "WEAK_POINT" for path in paths),
                )
            )
        if len(selections) == 1:
            labels.insert(
                0,
                selections[0],
            )
        elif selections:
            alternatives = self.label(key="motion_or").join(
                f"({choice})" for choice in selections
            )
            labels.insert(
                0,
                f"({alternatives})" if labels else alternatives,
            )
        return labels

    def shell_conditions(self, *, paths, scope, porter_shot):
        # An attribute switch can select the same shell for several elements.
        # Combine them within one phase only, preserving different follow-ups.
        attributes = {}
        grouped = []
        for path in paths:
            if path["trigger"] == "charge_shot" and "requires" in path:
                key = (path["shellType"], path["phase"])
                if key not in attributes:
                    attributes[key] = set()
                    grouped.append(
                        {**path, "requires": {"weaponAttribute": attributes[key]}}
                    )
                attributes[key].update(path["requires"]["weaponAttribute"])
            else:
                grouped.append(path)
        # Keep the trigger, charge level and rate paired. Only factor out
        # requirements which are identical across alternatives.
        groups = {}
        for path in grouped:
            parts = list(
                self.shell_requirements(
                    path=path,
                    scope=scope,
                    porter_shot=porter_shot,
                )
            )
            trigger = path["trigger"]
            if path.get("shellType") == "PILE_BLAST":
                parts.append(self.label(key="shell_pile_end"))
            elif trigger == "lifespan" and path.get("shellType") in (
                "TSUGIYA",
                "TSUGIYA_BLAST",
                "EM_RIDE_TSUGIYA",
            ):
                parts.append(self.label(key="shell_tracer_expiry"))
            elif "rate" not in path and not (
                trigger == "shoot"
                and (porter_shot or path.get("mode") in SHELLING_MODES)
            ):
                parts.append(self.label(key=f"shell_{trigger}"))
            if phase := path.get("phase"):
                role = self.label(
                    key=(
                        "shell_pile_attach"
                        if path.get("shellType") == "PILE_CONST"
                        else f"shell_phase_{phase}"
                    )
                )
                if phase != "blast" or not any(
                    role.casefold() in part.casefold() for part in parts
                ):
                    parts.append(role)
            levels = groups.setdefault(
                (
                    tuple(parts),
                    "chargeLevel" in path,
                    trigger if "rate" in path else None,
                ),
                [],
            )
            if "chargeLevel" in path:
                levels.append((path["chargeLevel"], path.get("rate")))
        # Only triggers with the same requirements and exact base rates share
        # a tier list. Expiry and forced removal remain separate alternatives.
        by_levels = {}
        for (parts, _, rate_trigger), levels in groups.items():
            triggers = by_levels.setdefault(
                (parts, tuple(sorted(levels))),
                [],
            )
            if rate_trigger:
                triggers.append(self.label(key=f"shell_{rate_trigger}"))
        alternatives = []
        for (parts, levels), triggers in by_levels.items():
            tiers = []
            for level, rate in levels:
                tier = self.label(
                    key="projectile_level" if porter_shot else "charge_level",
                    level=level,
                )
                if rate is not None:
                    tier += f" ×{_shell_number(value=rate)}"
                tiers.append(tier)
            if tiers:
                summary = " / ".join(tiers)
                if triggers:
                    either = self.label(key="motion_or").join(triggers)
                    parts = (*parts, f"({either})" if len(triggers) > 1 else either)
                    summary = self.label(
                        key="shell_base_rates",
                        tiers=summary,
                    )
                parts = (*parts, summary)
            alternatives.append(parts)
        if len(alternatives) == 1:
            return " · ".join(alternatives[0])
        shared = [
            part
            for part in alternatives[0]
            if all(part in option for option in alternatives)
        ]
        if any(all(part in shared for part in option) for option in alternatives):
            shared = []
        choices = []
        for option in alternatives:
            rest = [part for part in option if part not in shared]
            choice = " · ".join(rest)
            choices.append(f"({choice})" if len(rest) > 1 else choice)
        either = self.label(key="motion_or").join(choices)
        return " · ".join([*shared, f"({either})"]) if shared else either

    def shell_requirements(self, *, path, scope, porter_shot):
        shell = path.get("shellType")
        if shell and shell not in {"PILE_CONST", "PILE_BLAST"}:
            if porter_shot:
                yield self.label(key="shell_porter_focus_shot")
            elif scope == "Wp07":
                yield self.game_name(key=SHELLING_MESSAGES[shell])
            elif shell == "NORMAL":
                yield self.label(key="shell_normal_arrow")
            elif shell in BOW_GUIDE_MESSAGES:
                yield self.bow_name(arrow=shell)
            elif shell in BOW_VARIANTS:
                for part in BOW_VARIANTS[shell]:
                    yield (
                        self.bow_name(arrow=part)
                        if part in BOW_GUIDE_MESSAGES
                        else self.label(key=part)
                    )
            else:
                yield self.label(key=f"shell_{shell}")
        if mode := path.get("mode"):
            yield self.label(
                key=f"shell_{mode}" if mode in SHELLING_MODES else f"motion_mode_{mode}"
            )
        for field, prefix in (("requires", ""), ("excluded", "exclude_")):
            gates = path.get(field, [])
            if isinstance(gates, dict):
                if "weaponAttribute" in gates:
                    names = [
                        self.game_name(key=ELEMENT_MESSAGES[attr])
                        for attr in ELEMENT_MESSAGES
                        if attr in gates["weaponAttribute"]
                    ]
                    yield self.label(
                        key="shell_attribute",
                        items=self.label(key="motion_or").join(names),
                    )
                else:
                    yield self.label(key=f"shell_{prefix}parry")
            else:
                for gate in gates:
                    if gate == PARENT_HIT_BY_TRIGGER.get(path["trigger"]):
                        continue
                    yield self.label(key=f"shell_{prefix}{gate}")
        if "lifetimeSeconds" in path:
            yield self.label(
                key="shell_pile_limit" if shell == "PILE_BLAST" else "shell_lifetime",
                seconds=_shell_number(value=path["lifetimeSeconds"]),
            )

    def condition(self, *, condition, scope, group_name=""):
        kind = condition["kind"]
        if kind == "motion_selection":
            parts = []
            if directions := condition.get("directions"):
                inputs = self.label(key="motion_or").join(
                    self.label(key=f"motion_direction_{direction}")
                    for direction in directions
                )
                parts.append(
                    f"({inputs})"
                    if len(directions) > 1 and "step" in condition
                    else inputs
                )
            if mode := condition.get("weaponMode"):
                parts.append(self.label(key=f"motion_mode_{mode}"))
            if phase := condition.get("motionPhase"):
                key = "motion_phase_2" if phase == "PHASE_2" else "motion_other_phase"
                parts.append(self.label(key=key))
            if step := condition.get("step"):
                parts.append(self.label(key=f"motion_step_{step}"))
            return self.label(key="motion_and").join(parts)
        if kind == "motion_paths":
            return _localized_motion_paths(paths=condition["paths"], locale=self.locale)
        if kind == "collision_configuration":
            labels = [self.label(key=role) for role in condition["roles"]]
            if condition["ammoLevel"] is not None:
                level = self.label(
                    key="charge_level" if scope == "Wp11" else "ammo_level",
                    level=condition["ammoLevel"],
                )
                if scope != "Wp11" or not group_name.endswith(f" · {level}"):
                    labels.insert(
                        0,
                        level,
                    )
            return " · ".join(labels)
        if kind in {
            "resource_family_membership",
            "inherited_action_method",
            "external_attack_collision",
        }:
            return self.label(key=kind)
        if kind == "action_name_hash_candidates":
            return self.label(
                key=kind,
                count=len(condition["candidateGuideIds"]),
            )
        if kind == "horn_high_freq":
            effect = condition["highFreqType"].removeprefix("HIGH_FREQ_")
            message = self.game_name(
                key=f"HighFreqDataText_Wp05_{HORN_MESSAGES[effect]}"
            )
            level = self.label(key=f"level_{condition['musicLevel'].lower()}")
            return f"{message} · {level}"
        if kind == "horn_hibiki_damage":
            level = condition["damageType"].removeprefix("DAMAGE_").lower()
            return f"{self.label(key=kind)} · {self.label(key=f'level_{level}')}"
        if kind == "charge_blade_phial":
            labels = [self.game_name(key=PHIAL_MESSAGES[condition["binType"]])]
            if condition["overCharged"]:
                labels.append(self.label(key="overcharged"))
            if condition["comboDischarge"]:
                labels.append(self.label(key="combo_discharge"))
            return " · ".join(labels)
        if kind == "insect_attack_type":
            attack = self.label(key=f"kinsect_{condition['attackType'].lower()}")
            return f"{self.label(key='kinsect')} · {attack}"
        if kind == "bow_bottle":
            bottle = condition["bottleType"]
            if bottle == "PENETRATE":
                return self.game_name(key="Item_IT_678")
            return f"{self.label(key='bow_coating')} · {bottle}"
        if kind == "bow_tsugiya_homing":
            mode = self.label(
                key="piercing" if condition["penetrate"] else "single_hit"
            )
            homing = self.label(key="bow_homing")
            return mode if group_name.endswith(f" · {homing}") else f"{homing} · {mode}"
        if kind == "bow_normal_askill005":
            level = condition["parentArrowLevel"]
            mode = (
                self.label(key="bow_homing")
                if level == "HOMING"
                else self.label(
                    key="charge_level",
                    level=level.removeprefix("LV"),
                )
            )
            return f"{self.label(key='bow_original_arrow')} · {mode}"
        if kind in {"bow_homing_body_hit", "bow_arrow_type_override"}:
            arrow = condition.get("parentArrowType") or condition["arrowType"]
            return f"{self.label(key='bow_arrow_type')} · {self.bow_name(arrow=arrow)}"
        return self.label(
            key="unverified_condition",
            kind=kind,
        )


def _localized_motion_paths(*, paths, locale):
    def label(key, **values):
        return motion_path_label(key=key, locale=locale, **values)

    choices = []
    for path in paths:
        parts = [
            label(key="animation_id", bank=path["bankId"], motion=path["motionId"])
        ]
        if stage := motion_path_stage(path=path, locale=locale):
            parts.append(stage)
        start, end, trigger = motion_path_frames(path=path)
        if start is not None:
            if end is None or start == end:
                parts.append(label(key="hit_frame", frame=_display_frame(frame=start)))
            else:
                parts.append(
                    label(
                        key="hit_range",
                        start=_display_frame(frame=start),
                        end=_display_frame(frame=end),
                    )
                )
        if trigger is not None:
            parts.append(label(key="trigger", frame=_display_frame(frame=trigger)))
        parts.extend(motion_path_conditions(path=path, locale=locale))
        choices.append(label(key="and").join(parts))
    choices = tuple(dict.fromkeys(choices))
    if len(choices) == 1:
        return choices[0]
    return label(key="or").join(f"({choice})" for choice in choices)


def _display_frame(*, frame):
    return str(int(frame)) if int(frame) == frame else f"{frame:.3f}"


def load_catalog(*, repository):
    map_path = (
        os.environ.get(ACTION_MAP_ENV_VAR) or repository.root.parent / "ActionMap.json"
    )
    return load_action_value_catalog(
        natives_dir=repository.root,
        action_map_path=Path(map_path),
    )


def _action_sheets(*, catalog, types):
    names = mapping_representatives(catalog=catalog)
    workbook = build_action_value_workbook(
        catalog=catalog,
        resolve_text=lambda _guid: "",
    )
    sheets = {}
    for scope, sheet_name in SHEET_NAMES.items():
        groups = []
        for group in workbook.groups[sheet_name]:
            # Workbook group bounds include two header rows and an inclusive end.
            records = workbook.sheets[sheet_name][
                group.start_row - 3 : group.end_row - 2
            ]
            rows = []
            for row in records:
                fixed_element = normalize(value=row["_AttackAttrFixed._Value"])
                rows.append(
                    (
                        {
                            "request": row["requestSetID"],
                            **{
                                field: row[field]
                                for field in (
                                    "_IsBoostAttack",
                                    "_BoostAddDamageRate",
                                    "_BoostGaugeAddRate",
                                )
                            },
                            "attack": row["_Attack"],
                            "fixed": row["_FixAttack"],
                            "stun": row.get("_StunDamage"),
                            "breakRate": row.get("_PartsBreakRate"),
                            "elementRate": row.get("_StatusAttrRate"),
                            "statusRate": row.get("_StatusConditionRate"),
                        },
                        parse_mapping_conditions(cell=row["MappingCondition"]),
                        fixed_element,
                        row["_AttrValue"] if fixed_element != "NONE" else None,
                        fixed_status(
                            values=row,
                            types=types,
                        ),
                        row["MappingConfidence"],
                    )
                )
            binding = None if group.unmapped else names[(scope, group.identity)]
            groups.append((binding, rows))
        sheets[scope] = groups
    return sheets, catalog.boost_modifiers, compressed_ammo_pairs(representatives=names)


def _localized_sheets(*, sheets, modifiers, text):
    result = []
    for scope, groups in sheets.items():
        weapon_message = (
            "RefItem_0023_03"
            if scope == "Ammo"
            else f"RefEquipment_0001_{int(scope[2:]):03d}"
        )
        localized_groups = []
        for binding, rows in groups:
            localized_rows = []
            group_name = text.group_name(binding=binding)
            # The mounted shot and the regular Focus Blast share hit records.
            # Identify the firing action once for its initial and subsequent hits.
            porter_shot = (
                scope == "Ammo"
                and binding is not None
                and binding.kind == "Action"
                and binding.internal_name == "WP13_PORTER_RIDE_AIM_IDLE"
                and any(
                    condition["kind"] == "shell_path"
                    and condition["trigger"] == "shoot"
                    and condition.get("shellType") == "WEAK_POINT"
                    for _, conditions, *_ in rows
                    for condition in conditions
                )
            )
            for numbers, conditions, element, attr, status, confidence in rows:
                labels = text.condition_labels(
                    conditions=conditions,
                    scope=scope,
                    group_name=group_name,
                    confidence=confidence,
                    porter_shot=porter_shot,
                )
                localized = {
                    **numbers,
                    "condition": text.label(key="named_separator").join(labels) or None,
                    "fixedElement": (
                        {
                            "type": element,
                            "name": text.game_name(key=ELEMENT_MESSAGES[element]),
                            "value": attr,
                        }
                        if element != "NONE"
                        else None
                    ),
                }
                if status is not None:
                    localized["fixedStatus"] = {
                        **status,
                        "name": text.game_name(key=STATUS_MESSAGES[status["type"]]),
                    }
                localized_rows.append(localized)
            localized_groups.append(
                {
                    "name": group_name,
                    "internal": binding.internal_name if binding else None,
                    "rows": localized_rows,
                }
            )
        result.append(
            {
                "id": scope,
                "name": text.game_name(key=weapon_message),
                "groups": localized_groups,
                "boostLabels": {
                    key: boost_label(
                        key=key,
                        locale=text.locale,
                    )
                    for key in (
                        "title",
                        "condition",
                        "subject",
                        "move",
                        "level",
                        "channel",
                        "operation",
                        "value",
                        "ordinary",
                        "duration",
                        "note",
                    )
                },
                "boostModifiers": [
                    {
                        **localized_boost_row(
                            modifier=row,
                            locale=text.locale,
                            names=text.text.guid_text,
                        ),
                        "conditionKey": row.condition,
                        "channelKey": row.channel,
                    }
                    for row in modifiers
                    if row.scope == scope or (not row.scope and scope != "Ammo")
                ],
            }
        )
    return result


def _write_locale(*, path, locale, sheets, modifiers, text_source, ammo_pairs):
    text = WeaponText(
        locale=locale,
        text=text_source.build(lang_id=SITE_LANGUAGES[locale]),
        ammo_pairs=ammo_pairs,
    )
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    path.write_text(
        data=json.dumps(
            obj=_localized_sheets(
                sheets=sheets,
                modifiers=modifiers,
                text=text,
            ),
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )


def export_weapon_locales(*, output_dir, repository, text_source, catalog=None):
    if catalog is None:
        catalog = load_catalog(repository=repository)
    enums = json.loads(
        s=(repository.root.parent / ENUMS_PATH.name).read_text(encoding="utf-8")
    )
    sheets, modifiers, ammo_pairs = _action_sheets(
        catalog=catalog,
        types=status_types(enums=enums),
    )
    for locale in SITE_LANGUAGES:
        _write_locale(
            path=output_dir / locale / OUTPUT_NAME,
            locale=locale,
            sheets=sheets,
            modifiers=modifiers,
            text_source=text_source,
            ammo_pairs=ammo_pairs,
        )
