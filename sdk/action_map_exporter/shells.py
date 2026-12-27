from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from .models import AmmoNameRecord, ShellCollisionReference, ShellEntryRecord
from .collision_references import additional_collision_references
from .utils import murmur3_utf16, normalize_path

_ENUM_PATTERN = re.compile(r"^\[(-?\d+)\]\s*(.*)$")
_LEVEL_PATTERN = re.compile(r"(?:^|_)LV(\d+)(?:_|$)", re.IGNORECASE)
_PLAYER_MINI_PARAM_PREFIX = "app.cShellminiParamPl"
_TARGET_SCOPE = re.compile(r"/(Wp(?:0[0-9]|1[0-3]))/", re.IGNORECASE)
_INT_MAX = 2_147_483_647


class AmmoNameCatalog:
    def __init__(self, names: list[AmmoNameRecord]) -> None:
        self.names = names

    def match(self, key_hash: int, fixed_name: str) -> AmmoNameRecord | None:
        level_match = _LEVEL_PATTERN.search(fixed_name)
        level = level_match.group(1) if level_match else None
        matches = [
            name for name in self.names if key_hash in _candidate_hashes(name, level)
        ]
        return matches[0] if len(matches) == 1 else None


class ShellCatalog:
    def __init__(
        self,
        entries: list[ShellEntryRecord],
        ammo_names: AmmoNameCatalog,
        core_ammo_types: dict[int, str],
    ) -> None:
        self.entries = entries
        self.ammo_names = ammo_names
        self.core_ammo_types = core_ammo_types
        self.core_ammo_type_names = {
            name.casefold(): name for name in core_ammo_types.values()
        }

    @classmethod
    def load(cls, mhws_json_root: Path, natives_directory: Path) -> "ShellCatalog":
        enum_maps = _load_enum_maps(
            path=_resolve_enums_path(
                root=mhws_json_root,
                natives_directory=natives_directory,
            )
        )
        action_data = natives_directory / "STM" / "GameDesign" / "Player" / "ActionData"
        entries: list[ShellEntryRecord] = []
        for weapon_index in range(14):
            source_scope = f"Wp{weapon_index:02d}"
            path = (
                action_data
                / source_scope
                / "Shell"
                / f"{source_scope}ShellList.user.3.json"
            )
            if not path.is_file():
                continue
            (document,) = json.loads(s=path.read_text(encoding="utf-8"))
            rows = document["ace.user_data.ShellList"]["_DataList"]
            shell_list_path = path.relative_to(natives_directory).as_posix()
            for entry_index, item in enumerate(rows):
                row = item["ace.user_data.ShellList.cData"]
                package = row["_ShellPackage"]["ace.cShellPackage"]
                prefab_path = normalize_path(
                    value=package["_ShellPrefab"]["via.Prefab"]["Path"]
                )
                target_scope = (
                    _get_target_scope(prefab_path=prefab_path) or source_scope
                )
                main_param = package["_MainParam"]
                main_param_path = ""
                collision_ids: set[int] = set()
                collision_references: list[ShellCollisionReference] = []
                collision_id = package["_AttackCollisionID"]
                if collision_id >= 0:
                    collision_ids.add(collision_id)
                    collision_references.append(
                        ShellCollisionReference(
                            collision_id=collision_id,
                            role="primary",
                            source_field="_AttackCollisionID",
                            source_path=shell_list_path,
                        )
                    )
                ammo_type_name = ""
                mini_param_fields: tuple[tuple[str, str, object], ...] = ()
                if main_param is not None:
                    main_param_path = normalize_path(
                        value=main_param["ace.user_data.ShellMainParam"]["path"]
                    )
                    main_path = natives_directory / "STM" / f"{main_param_path}.3.json"
                    if not main_path.is_file():
                        raise FileNotFoundError(
                            f"{shell_list_path}[{entry_index}] _MainParam 缺少资源: {main_path}"
                        )
                    (main_document,) = json.loads(
                        s=main_path.read_text(encoding="utf-8")
                    )
                    mini_params = main_document["ace.user_data.ShellMainParam"][
                        "_ShellMiniParams"
                    ]
                    additional = additional_collision_references(
                        document=mini_params,
                        source_path=main_param_path,
                    )
                    collision_references.extend(additional)
                    collision_ids.update(ref.collision_id for ref in additional)
                    mini_param_fields = _player_mini_param_fields(
                        mini_params=mini_params
                    )
                    ammo_type_name = next(
                        (
                            enum_name(value=value)
                            for _, name, value in mini_param_fields
                            if name == "_ShellType"
                        ),
                        "",
                    )

                fixed_id = row["_FixedID"]
                fixed_name = _resolve_fixed_name(
                    maps=enum_maps,
                    source_scope=source_scope,
                    target_scope=target_scope,
                    fixed_id=fixed_id,
                )
                shell_name_hash = package["_ShellNameHash"]
                if shell_name_hash >= 0 and (
                    not fixed_name.strip()
                    or murmur3_utf16(value=fixed_name) != shell_name_hash
                ):
                    hashed_name = _resolve_name_hash(
                        maps=enum_maps,
                        source_scope=source_scope,
                        target_scope=target_scope,
                        name_hash=shell_name_hash,
                    )
                    if hashed_name.strip():
                        fixed_name = hashed_name
                level = _LEVEL_PATTERN.search(fixed_name)
                entries.append(
                    ShellEntryRecord(
                        source_scope=source_scope,
                        shell_list_path=shell_list_path,
                        entry_index=entry_index,
                        target_scope=target_scope,
                        fixed_id=fixed_id,
                        fixed_name=fixed_name,
                        shell_name_hash=shell_name_hash,
                        ammo_type_name=ammo_type_name,
                        prefab_path=prefab_path,
                        main_param_path=main_param_path,
                        collision_ids=tuple(sorted(collision_ids)),
                        collision_references=tuple(collision_references),
                        ammo_level=int(level.group(1)) if level else None,
                        mini_param_fields=mini_param_fields,
                    )
                )
        entries.sort(key=lambda entry: (entry.source_scope, entry.entry_index))
        return cls(
            entries=entries,
            ammo_names=_load_ammo_names(
                natives_directory=natives_directory,
                enum_maps=enum_maps,
            ),
            core_ammo_types=_load_core_ammo_types(maps=enum_maps),
        )

    def get_core_ammo_type_name(self, entry: ShellEntryRecord) -> str | None:
        # Other weapons reuse the same names and even the same fixed IDs.
        # Only gun prefabs carry the gun's typed shell parameter. Its type
        # may cover several items (e.g. ELEMENT), so retain the fixed enum.
        if entry.target_scope != "Ammo":
            return None
        shell_type = entry.mini_param(
            class_name="app.cShellminiParamPlGun",
            field_name="_ShellType",
        )
        if enum_name(value=shell_type) in {"", "NONE"}:
            return None
        folded = entry.fixed_name.casefold()
        matches = [
            original
            for key, original in self.core_ammo_type_names.items()
            if folded == key or folded.startswith(key + "_")
        ]
        return max(matches, key=len) if matches else None


def _candidate_hashes(name: AmmoNameRecord, level: str | None) -> set[int]:
    candidates = {name.japanese_name}
    if level is not None:
        candidates.update(
            {
                f"{name.japanese_name}Lv{level}",
                f"{name.japanese_name}LV{level}",
                f"{name.japanese_name}Lv.{level}",
                f"{name.japanese_name} Lv{level}",
            }
        )
    return {murmur3_utf16(value) for value in candidates}


def _load_enum_maps(path: Path) -> dict[str, dict[int, str]]:
    document = json.loads(path.read_text(encoding="utf-8"))
    maps: dict[str, dict[int, str]] = {}
    for type_name, values in document.items():
        if not isinstance(values, dict) or not (
            type_name.endswith("Shell.FixedID")
            or type_name == "app.WeaponGunDef.SHELL_TYPE"
            or type_name == "app.ItemDef.ID"
        ):
            continue
        maps[type_name] = {
            value: name
            for name, value in values.items()
            if isinstance(value, int) and not isinstance(value, bool)
        }
    return maps


def _load_core_ammo_types(maps: dict[str, dict[int, str]]) -> dict[int, str]:
    values = maps.get("app.WeaponGunDef.SHELL_TYPE", {})
    maximum = next((key for key, value in values.items() if value == "MAX"), 0)
    return {key: value for key, value in values.items() if 0 <= key < maximum}


def _enum_types(source_scope: str, target_scope: str) -> tuple[str, ...]:
    base = (
        f"app.{source_scope}Shell.FixedID",
        f"ace.{source_scope}Shell.FixedID",
    )
    # Wp12 uses the gun enum even when its prefab has a weapon-specific RCOL.
    if source_scope == "Wp12" or target_scope == "Ammo":
        return (*base, "app.WpGunShell.FixedID")
    return base


def _resolve_fixed_name(
    maps: dict[str, dict[int, str]],
    source_scope: str,
    target_scope: str,
    fixed_id: int,
) -> str:
    for type_name in _enum_types(source_scope, target_scope):
        name = maps.get(type_name, {}).get(fixed_id)
        if name is not None:
            return name
    return ""


def _resolve_name_hash(
    maps: dict[str, dict[int, str]],
    source_scope: str,
    target_scope: str,
    name_hash: int,
) -> str:
    seen: set[str] = set()
    for type_name in _enum_types(source_scope, target_scope):
        for name in maps.get(type_name, {}).values():
            if name in seen:
                continue
            seen.add(name)
            if murmur3_utf16(name) == name_hash:
                return name
    return ""


def _load_ammo_names(
    natives_directory: Path,
    enum_maps: dict[str, dict[int, str]],
) -> AmmoNameCatalog:
    messages = _load_japanese_message_names(
        natives_directory
        / "STM"
        / "GameDesign"
        / "Text"
        / "Excel_Data"
        / "Item.msg.23.json"
    )
    item_path = (
        natives_directory
        / "STM"
        / "GameDesign"
        / "Common"
        / "Item"
        / "itemData.user.3.json"
    )
    if not item_path.is_file():
        return AmmoNameCatalog([])
    item_values = {
        name: value for value, name in enum_maps.get("app.ItemDef.ID", {}).items()
    }
    (document,) = json.loads(s=item_path.read_text(encoding="utf-8"))
    names: list[AmmoNameRecord] = []
    for item in document["app.user_data.ItemData"]["_Values"]:
        row = item["app.user_data.ItemData.cData"]
        if enum_name(value=row["_Type"]) != "SHELL":
            continue
        item_id = enum_name(value=row["_ItemId"])
        name_guid = row.get("_RawName", "")
        japanese_name = messages.get(str(name_guid).casefold(), "")
        if (
            not item_id.strip()
            or not isinstance(name_guid, str)
            or not name_guid.strip()
            or item_id not in item_values
            or not japanese_name.strip()
        ):
            continue
        names.append(
            AmmoNameRecord(
                item_id=item_id,
                item_value=item_values[item_id],
                order=_get_int(row, "_SortId", _INT_MAX),
                name_guid=name_guid,
                japanese_name=japanese_name,
                japanese_name_hash=murmur3_utf16(japanese_name),
            )
        )
    distinct: dict[str, AmmoNameRecord] = {}
    for name in names:
        distinct.setdefault(name.name_guid.casefold(), name)
    return AmmoNameCatalog(
        sorted(distinct.values(), key=lambda item: (item.order, item.item_id))
    )


def _load_japanese_message_names(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    root = json.loads(path.read_text(encoding="utf-8"))
    entries = root.get("entries") if isinstance(root, dict) else None
    if not isinstance(entries, list):
        return {}
    language_index = 0
    languages = root.get("languages")
    if isinstance(languages, list):
        try:
            language_index = languages.index(0)
        except ValueError:
            return {}
    names: dict[str, str] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        guid = entry.get("guid")
        content = entry.get("content")
        if (
            isinstance(guid, str)
            and guid.strip()
            and isinstance(content, list)
            and len(content) > language_index
            and isinstance(content[language_index], str)
        ):
            names[guid.casefold()] = content[language_index]
    return names


def _player_mini_param_fields(
    mini_params: list[dict[str, Any]],
) -> tuple[tuple[str, str, object], ...]:
    return tuple(
        (owner, name, value)
        for item in mini_params
        for owner, fields in item.items()
        if owner.startswith(_PLAYER_MINI_PARAM_PREFIX)
        for name, value in fields.items()
        if isinstance(value, (str, int, float, bool))
    )


def enum_name(value: object) -> str:
    """'[24] DASH_CLIMB' -> 'DASH_CLIMB'; other values -> ''."""
    if not isinstance(value, str):
        return ""
    match = _ENUM_PATTERN.match(value)
    return match.group(2).strip() if match else value


def _get_target_scope(prefab_path: str) -> str | None:
    if "/wpguncommon/" in prefab_path.casefold():
        return "Ammo"
    match = _TARGET_SCOPE.search(prefab_path)
    return f"Wp{int(match.group(1)[2:]):02d}" if match else None


def _resolve_enums_path(root: Path, natives_directory: Path) -> Path:
    candidates = [
        root.expanduser().resolve() / "Enums_Internal.json",
        natives_directory.parent / "Enums_Internal.json",
    ]
    path = next((candidate for candidate in candidates if candidate.is_file()), None)
    if path is None:
        raise FileNotFoundError("在输出根目录下未找到 Enums_Internal.json")
    return path


def _get_int(element: dict[str, Any], name: str, fallback: int) -> int:
    value = element.get(name)
    return value if isinstance(value, int) and not isinstance(value, bool) else fallback
