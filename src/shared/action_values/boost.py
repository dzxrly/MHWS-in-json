"""OBT weapon conditions. RCOL values remain the unmodified source values."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from src.shared.source.repository import SourceRepository

from .action_map import ResourceMapRelation
from .rcol import RequestSetRecord


@dataclass(frozen=True, slots=True, kw_only=True)
class BoostModifier:
    scope: str
    condition: str
    channel: str
    operation: str
    value: float
    source: str
    field: str
    scope_guid: str = ""
    subject: str = ""
    subject_guid: str = ""
    move_guid: str = ""
    level: int | None = None
    ordinary: float | None = None
    duration: float | None = None
    note: str = ""


def _document(path: Path):
    with path.open(encoding="utf-8") as stream:
        return json.load(fp=stream)


def _payload(wrapper: dict):
    (payload,) = wrapper.values()
    return payload


def load_boost_modifiers(
    natives_dir: Path,
    records: dict[str, tuple[RequestSetRecord, ...]],
    resource_relations: tuple[ResourceMapRelation, ...],
) -> tuple[BoostModifier, ...]:
    """Read conditional values once for all locales, reusing the indexed RCOL records."""
    root = natives_dir / "STM/GameDesign"
    actions = root / "Player/ActionData"
    weapon_names = {
        entry["name"]: entry["guid"]
        for entry in _document(path=root / "Text/Reference/RefEquipment.msg.23.json")[
            "entries"
        ]
    }
    repository = SourceRepository(natives_dir=natives_dir)
    guides = {}
    for scope in ("Wp06", "Wp12", "Wp13"):
        path = f"STM/GameDesign/Common/Player/ActionGuide/ActionGuideData_{scope}Name.user.3.json"
        guides.update(
            {
                row["Action"]: row["ActionName"]
                for row in repository.table(relative_path=path)
            }
        )
    condition_moves = {
        "rush": guides["MANUAL_WP06_EXP_BOOST_RUSH"],
        "rail_charge": guides["WP12_EXP_RAILGUN_SHOT"],
        "rail_custom": guides["WP12_EXP_RAILGUN_SHOT"],
        "kick": guides["MANUAL_WP13_EXP_BOOST_KICKUP_SHOOT"],
        "perfect_bonus": guides["MANUAL_WP13_EXP_BOOST_KICKUP_SHOOT"],
        "perfect_total": guides["MANUAL_WP13_EXP_BOOST_KICKUP_SHOOT"],
    }
    rows = []

    def add(scope, condition, channel, operation, value, path, field, **extra):
        rows.append(
            BoostModifier(
                scope=scope,
                scope_guid=(
                    weapon_names[f"RefEquipment_0001_{int(scope[2:]):03d}"]
                    if scope
                    else ""
                ),
                condition=condition,
                move_guid=condition_moves.get(condition, ""),
                channel=channel,
                operation=operation,
                value=value,
                source=path.relative_to(natives_dir).as_posix(),
                field=field,
                **extra,
            )
        )

    def params(scope, suffix="02"):
        path = (
            actions
            / scope
            / "GlobalParam"
            / f"{scope}GlobalActionParam{suffix}.user.3.json"
        )
        return path, _payload(wrapper=_document(path=path)[0])

    item_names = {
        row["ItemId"]: row["RawName"]
        for row in repository.table(
            relative_path="STM/GameDesign/Common/Item/itemData.user.3.json"
        )
    }
    path, data = params(scope="Wp01")
    for key, wrapper in data.items():
        if not key.startswith("_ItemAttackEnchant_"):
            continue
        param = _payload(wrapper=wrapper)
        item = "ITEM_" + key.rsplit("_", 1)[1]
        if "_Critical" in param:
            condition, channel, operation, field = (
                "enchant",
                "affinity",
                "points",
                "_Critical",
            )
        elif "_HitHealRate" in param:
            condition, channel, operation, field = (
                "heal",
                "health",
                "coefficient",
                "_HitHealRate",
            )
        else:
            continue
        add(
            scope="Wp01",
            condition=condition,
            channel=channel,
            operation=operation,
            value=param[field],
            path=path,
            field=f"{key}.{field}",
            subject=item,
            subject_guid=item_names[item],
            duration=param["_ValidTime"],
        )

    path, data = params(scope="Wp06")
    for field, condition in (
        ("_BoostStingerBuffAttackRate", "stinger"),
        ("_BoostRushAttackRate", "rush"),
    ):
        add(
            scope="Wp06",
            condition=condition,
            channel="physical",
            operation="multiply",
            value=data[field],
            path=path,
            field=field,
        )

    for scope, condition, key in (
        ("Wp09", "phials", "_SwordEnhance_AttackRateByBinNum"),
        ("Wp12", "rail_charge", "_EnergyRailGunChargeData"),
        ("Wp12", "rail_custom", "_EnergyRailGunCustomAttackRate"),
    ):
        path, data = params(scope=scope)
        values = data[key]
        if condition == "rail_charge":
            values = _payload(wrapper=values)["_AttackRate"]
            key += "._AttackRate"
        for index, value in enumerate(values):
            add(
                scope=scope,
                condition=condition,
                channel="physical",
                operation="multiply",
                value=value,
                path=path,
                field=f"{key}[{index}]",
                level=index,
            )

    for suffix, condition, pattern, levels in (
        ("02", "charge", "Charge{}AttackRate", range(3)),
        ("", "step", "EnemyStepJumpAttackRate{}", (1, 2)),
        ("", "dive", "EnemyStepDiveAttackRate{}", (1, 2)),
    ):
        path, data = params(scope="Wp10", suffix=suffix)
        for level in levels:
            key = pattern.format(level)
            field = "_Boost" + key
            add(
                scope="Wp10",
                condition=condition,
                channel="physical",
                operation="multiply",
                value=data[field],
                ordinary=data["_" + key],
                path=path,
                field=field,
                level=level,
            )

    for scope, stem in (("Wp12", "WpGunShell_Boost"), ("Wp13", "WpGunShell_Wp13Boost")):
        rel = f"WpGunCommon/Collision/Collider/{stem}.rcol.38.json"
        (record,) = (
            r
            for r in records["Ammo"]
            if r.key.rcol == rel and r.key.request_set_id == 0
        )
        for field, channel in (
            ("_Attack", "physical"),
            ("_FixAttack", "fixed"),
            ("_AttrValue", "element"),
        ):
            add(
                scope=scope,
                condition="boost_shell",
                channel=channel,
                operation="base",
                value=record.properties[field],
                path=actions / rel,
                field=field,
                subject=stem,
            )

    global_path, global_data = params(scope="Wp13")
    just_key = "_BoostKickUpJustDamageRate"
    add(
        scope="Wp13",
        condition="perfect_bonus",
        channel="physical",
        operation="multiply",
        value=global_data[just_key],
        path=global_path,
        field=just_key,
        note="physical_only",
    )
    for field, condition in (
        ("_BoostVariableDamageRate", "variable_global"),
        ("_BoostRapidVariableDamageRate", "rapid_global"),
    ):
        add(
            scope="Wp13",
            condition=condition,
            channel="physical",
            operation="multiply",
            value=global_data[field],
            path=global_path,
            field=field,
        )
    for folder, stem in (("Wp13", "Wp13Boost"), ("WpGunCommon", "WpGunNormal")):
        path = actions / folder / "Shell/MainParam" / f"{stem}.user.3.json"
        mini = _payload(wrapper=_document(path=path)[0])["_ShellMiniParams"]
        (gun,) = (
            obj["app.cShellminiParamPlGun"]
            for obj in mini
            if "app.cShellminiParamPlGun" in obj
        )
        ammo_type = gun["_ShellType"].split()[-1]
        item_guids = {
            relation.resource_name_guid
            for relation in resource_relations
            if relation.scope == "Ammo"
            and relation.resource_name_source == "weapon_gun_static_item_table"
            and relation.resource_internal_name == f"{ammo_type}_LV1"
        }
        ammo_guid = ""
        if item_guids:
            (ammo_guid,) = item_guids
        for condition, fields in (
            (
                "kick",
                (
                    "_MotionRateKickUpLight",
                    "_AttrRateKickUpLight",
                    "_CondRateKickUpLight",
                ),
            ),
            (
                "variable",
                (
                    "_Motion_Rate_Variabe_Light",
                    "_Attr_Rate_Variabe_Light",
                    "_Cond_Rate_Variabe_Light",
                ),
            ),
            (
                "rapid_last",
                (
                    "_MotionRateRapidVariableLastShootLight",
                    "_MotionAttrRateRapidVariableLastShootLight",
                    "_MotionCondRateRapidVariableLastShootLight",
                ),
            ),
        ):
            for channel, field in zip(
                ("physical", "element", "status"), fields, strict=True
            ):
                add(
                    scope="Wp13",
                    condition=condition,
                    channel=channel,
                    operation="multiply",
                    value=gun[field],
                    path=path,
                    field=field,
                    subject=ammo_type,
                    subject_guid=ammo_guid,
                )
                if condition == "kick" and stem == "Wp13Boost":
                    multiplier = global_data[just_key] if channel == "physical" else 1
                    add(
                        scope="Wp13",
                        condition="perfect_total",
                        channel=channel,
                        operation="total",
                        value=gun[field] * multiplier,
                        path=path,
                        field=(
                            f"{field} × Wp13GlobalActionParam02.{just_key}"
                            if channel == "physical"
                            else field
                        ),
                        subject=ammo_type,
                        subject_guid=ammo_guid,
                        note="physical_only",
                    )

    for value in sorted(
        {
            r.properties["_BoostAddDamageRate"]
            for group in records.values()
            for r in group
            if r.properties["_IsBoostAttack"]
        }
    ):
        rows.append(
            BoostModifier(
                scope="",
                condition="old_wound",
                channel="skill_add",
                operation="pending",
                value=value,
                source="cEnemyStockDamage.addBoostDamageToSkillDamage",
                field="_Attack × _BoostAddDamageRate",
                note="old_note",
            )
        )

    path = actions / "Common/GlobalParam/Part/BoostAbilityParam.user.3.json"
    data = _payload(wrapper=_document(path=path)[0])
    for field, condition in (
        ("_BaseDamageRate", "base_gauge"),
        ("_BoostingDamageRate", "active_gauge"),
        ("_WeakHitDamageRate_Parts", "weak"),
        ("_WeakHitDamageRate_Scar", "weak_scar"),
        ("_BossEnemyGaugeRate", "large"),
        ("_ZakoEnemyGaugeRate", "small"),
    ):
        add(
            scope="",
            condition=condition,
            channel="gauge",
            operation="coefficient",
            value=data[field],
            path=path,
            field=field,
            note="gauge_note",
        )
    for key, wrapper in _payload(wrapper=data["_WeaponCategoryStockParams"]).items():
        scope = key.removeprefix("Param_")
        add(
            scope=scope,
            condition="weapon_gauge",
            channel="gauge",
            operation="coefficient",
            value=_payload(wrapper=wrapper)["GaugeRateByAttack"],
            path=path,
            field=f"_WeaponCategoryStockParams.{key}.GaugeRateByAttack",
            note="gauge_note",
        )
    (usage,) = (
        p
        for wrapper in data["_UsageParamArray"]
        if (p := _payload(wrapper=wrapper))["_UsageType"].split()[-1] == "BOOST"
    )
    add(
        scope="",
        condition="activate",
        channel="gauge",
        operation="spend",
        value=usage["_ConsumptionAmount"],
        path=path,
        field="_UsageParamArray[BOOST]._ConsumptionAmount",
        duration=usage["_BoostTime"],
        note="gauge_note",
    )
    return tuple(rows)
