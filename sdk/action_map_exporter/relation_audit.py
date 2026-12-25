"""Audit current bindings and guard verified playback and shell paths against loss."""

from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
from typing import Callable

from .action_relations import action_identity
from .il2cpp_methods import _method_base_name
from .models import ActionSeed
from .request_sets import RequestSetCatalog
from .shell_relations import shell_path_confidence

_LEXICAL_METHODS = {
    "learned_shell_action_family",
    "action_class_shell_family",
    "action_handling_shell_family",
}
_AMMO_SOURCE = "weapon_gun_static_item_table"
_NATIVE = "native_shell_path"
_EXCLUSIVE = (
    {"motion_phase_first", "motion_phase_second"},
    {"discharge_max", "discharge_normal"},
    {"full_special", "short_special"},
    {
        "parent_hit_enemy",
        "parent_hit_ground",
        "parent_hit_wall",
        "parent_hit_ceiling",
        "parent_hit_object",
        "parent_hit_terrain",
    },
    {"raw_scar_only", "weak_point_only", "raw_scar_and_weak_point_limits"},
)
_Target = tuple[str, str, int, int, int]
_Key = tuple[str, _Target]


def _target(row: dict) -> _Target:
    scope, rcol = row.get("scope"), row.get("rcol")
    numbers = tuple(
        row.get(name) for name in ("requestSetId", "keyHash", "sourceRequestSetOrdinal")
    )
    if (
        not isinstance(scope, str)
        or not isinstance(rcol, str)
        or any(type(n) is not int for n in numbers)
    ):
        raise ValueError(f"无效的 requestSet 身份 {(scope, rcol, *numbers)}")
    return scope, rcol.casefold(), *numbers


def _native_path(item: dict) -> bool:
    if not isinstance(item, dict):
        return False
    native = item.get("nativePath")
    conditions = item.get("conditions")
    if not isinstance(conditions, list) or not all(
        isinstance(c, dict) for c in conditions
    ):
        return False
    return (
        isinstance(native, dict)
        and item.get("nameResolution") == _NATIVE
        and native.get("confidence") in ("proven", "derived")
        and isinstance(native.get("actionClass"), str)
        and bool(native["actionClass"].strip())
        and isinstance(native.get("evidence"), dict)
        and bool(native["evidence"])
        and bool(conditions)
        and all(c.get("kind") == "shell_path" and len(c) > 1 for c in conditions)
    )


def _selection(path: dict) -> str:
    selection = {k: v for k, v in path.items() if k not in ("rate", "lifetimeSeconds")}
    for gate in ("requires", "excluded"):
        if isinstance(selection.get(gate), list):
            selection[gate] = sorted(selection[gate])
    return json.dumps(
        obj=selection,
        sort_keys=True,
    )


def _has_playback(proof: object) -> bool:
    return isinstance(proof, dict) and all(
        proof.get(field) for field in ("playAddress", "setMotionTarget")
    )


def _check_source(*, row: dict, key: _Key, action: bool) -> None:
    methods = row.get("resolutionMethods")
    if (
        not isinstance(methods, list)
        or not methods
        or not all(isinstance(m, str) and m for m in methods)
    ):
        raise ValueError(f"{key} 缺少有效的 resolutionMethods")
    if not action:
        sources = row.get("resourceNameSource", "").split("+")
        if _AMMO_SOURCE in sources or _AMMO_SOURCE in methods:
            if row["scope"] != "Ammo" or row.get("resourceRole") != "ammo":
                raise ValueError(f"{key} 非弩弹资源误用 {_AMMO_SOURCE}")
        return
    weak = _LEXICAL_METHODS.intersection(methods)
    if weak:
        raise ValueError(f"{key} 动作关联使用词法推断 {sorted(weak)}")
    if any(c.get("kind") == "motion_selection" for c in row["conditions"]):
        proofs = row.get("evidence")
        if not proofs:
            raise ValueError(f"{key} motion_selection 缺少播放证据")
        for index, proof in enumerate(proofs):
            if not _has_playback(proof=proof.get("motionBranch")):
                raise ValueError(
                    f"{key} motion_selection evidence[{index}] {proof.get('actionClass')} "
                    "缺少 motionBranch.playAddress 或 setMotionTarget"
                )
    top = [c for c in row["conditions"] if c.get("kind") == "shell_path"]
    evidence = row.get("shellEvidence", [])
    if _NATIVE not in methods:
        if top or any(
            "nativePath" in item or item.get("nameResolution") == _NATIVE
            for item in evidence
        ):
            raise ValueError(f"{key} shell_path 或 nativePath 缺少 {_NATIVE}")
    else:
        # A separately verified name hash may share this exact relation.
        if not isinstance(evidence, list) or not evidence:
            raise ValueError(f"{key} {_NATIVE} 缺少 shellEvidence")
        selections = set()
        for condition in top:
            selection = _selection(path=condition)
            if selection in selections:
                raise ValueError(
                    f"{key} shell_path 选择重复或倍率、时长冲突 {condition}"
                )
            selections.add(selection)
        paths = []
        for index, item in enumerate(evidence):
            if (
                isinstance(item, dict)
                and item.get("nameResolution") == "shell_rcol_action_name_hash"
                and "nativePath" not in item
                and "conditions" not in item
            ):
                continue
            if not _native_path(item=item):
                raise ValueError(
                    f"{key} {_NATIVE} 缺少 nativePath 或对应的 shell_path conditions"
                )
            # Alternatives can be mutually exclusive. Within one alternative
            # both the list form and the keyed gates name states by iteration.
            for position, path in enumerate(item["conditions"]):
                if path in item["conditions"][:position]:
                    raise ValueError(
                        f"{key} shellEvidence[{index}] shell_path 重复 {path}"
                    )
                required = set(path.get("requires", ()))
                conflicts = required.intersection(path.get("excluded", ()))
                for group in _EXCLUSIVE:
                    overlap = required & group
                    if len(overlap) > 1:
                        conflicts.update(overlap)
                if conflicts:
                    raise ValueError(
                        f"{key} {item['nativePath']['actionClass']} {_shell_source(item=item)} "
                        f"shellEvidence[{index}].conditions[{position}] "
                        f"shell_path 状态冲突 {sorted(conflicts)}"
                    )
                paths.append(path)
        if not paths:
            raise ValueError(f"{key} {_NATIVE} 缺少 nativePath")
        expected = shell_path_confidence(evidence=evidence)
        if row.get("confidence") != expected:
            raise ValueError(f"{key} {_NATIVE} 的 confidence 应为 {expected}")
        if any(c not in paths for c in top) or any(c not in top for c in paths):
            raise ValueError(f"{key} shell_path conditions 与各路径证据不一致")


def _shell_source(item: dict) -> tuple:
    return (
        item.get("sourceScope"),
        item.get("shellListPath"),
        item.get("fixedName") or item.get("fixedId"),
    )


def _native_sources(row: dict) -> set:
    return {
        (
            item["nativePath"]["actionClass"],
            _shell_source(item=item),
            tuple(
                sorted(
                    (
                        key,
                        (
                            _method_base_name(method_name=value)
                            if key in ("actionMethod", "method")
                            else value
                        ),
                    )
                    for key, value in item["nativePath"]["evidence"].items()
                    if key
                    in (
                        "handling",
                        "declaringType",
                        "actionMethod",
                        "method",
                        "selectorMethod",
                        "emitterMethod",
                        "parentFixedName",
                        "viaFixedName",
                        "childTrigger",
                        "customIndex",
                    )
                    and isinstance(value, str)
                )
            ),
        )
        for item in row.get("shellEvidence", ())
        if _native_path(item=item)
    }


def _native_paths(row: dict) -> set:
    return {
        (
            item["nativePath"]["actionClass"],
            _shell_source(item=item),
            _selection(path=condition),
            item["nativePath"]["confidence"],
        )
        for item in row.get("shellEvidence", ())
        if _native_path(item=item)
        for condition in item["conditions"]
    }


def _playback_classes(row: dict) -> set:
    # A guide can combine a directional action and an unrestricted action.
    # The latter suppresses the global selection, not the former's proof.
    return {
        item["actionClass"]
        for item in row.get("evidence", ())
        if any(
            _has_playback(proof=item.get(kind))
            for kind in ("motionBranch", "fieldWrite")
        )
    }


def _sources(row: dict) -> tuple:
    return (
        set(row["resolutionMethods"]),
        row.get("resourceRole"),
        set(row.get("resourceNameSource", "").split("+")),
        _native_sources(row=row),
        _playback_classes(row=row),
        {
            item["actionClass"]
            for item in row.get("evidence", ())
            if "actionClass" in item
        },
        {
            _shell_source(item=item)
            for item in row.get("evidence", ())
            if "sourceScope" in item
        },
    )


def _conditions(row: dict) -> set[str]:
    # Compare path-local conditions as well as their union. Native addresses,
    # instruction offsets and indices in evidence do not identify a condition.
    conditions = []
    for condition in row["conditions"]:
        if condition["kind"] == "external_attack_collision":
            condition = {
                **condition,
                "caller": sorted(
                    _method_base_name(method_name=name) for name in condition["caller"]
                ),
            }
        conditions.append(condition)
    for item in row.get("evidence", ()):
        branch = item.get("motionBranch")
        if _has_playback(proof=branch):
            choice = {
                field: branch[field]
                for field in ("moveDirection", "step", "motionPhase", "weaponMode")
                if field in branch
            }
            if choice:
                conditions.append((item["actionClass"], choice))
    for item in row.get("shellEvidence", []):
        if _native_path(item=item):
            conditions.extend(
                (item["nativePath"]["actionClass"], item.get("fixedName"), condition)
                for condition in item["conditions"]
            )
    return {
        json.dumps(
            obj=c,
            sort_keys=True,
        )
        for c in conditions
    }


def _changes(
    *, old: dict, new: dict, report: Callable[[str], None], label: str
) -> None:
    removed = old.keys() - new.keys()
    added = new.keys() - old.keys()
    pairs = {key: key for key in old.keys() & new.keys()}

    # Never merge equal numbers from different resources. Only pair one-to-one
    # moves after removing exact matches, and only for the same owner and role.
    def by_origin(keys, rows):
        groups = defaultdict(list)
        for owner, target in keys:
            scope, _, number, name_hash, _ = target
            role = rows[owner, target].get("resourceRole")
            groups[owner, role, scope, number, name_hash].append((owner, target))
        return groups

    before = by_origin(
        keys=removed,
        rows=old,
    )
    after = by_origin(
        keys=added,
        rows=new,
    )
    moved = []
    for origin in before.keys() & after.keys():
        if len(before[origin]) == len(after[origin]) == 1:
            a, b = before[origin][0], after[origin][0]
            pairs[a] = b
            removed.remove(a)
            added.remove(b)
            moved.append(b)

    conditions = []
    confidence = []
    sources = []
    for a, b in pairs.items():
        if _sources(row=old[a]) != _sources(row=new[b]):
            sources.append(b)
        if _conditions(row=old[a]) != _conditions(row=new[b]):
            conditions.append(b)
        before_paths = _native_paths(row=old[a])
        after_paths = _native_paths(row=new[b])
        if old[a]["confidence"] != new[b]["confidence"] or any(
            (name, source, selection, "derived" if confidence == "proven" else "proven")
            in after_paths
            for name, source, selection, confidence in before_paths - after_paths
        ):
            confidence.append(b)
    for kind, keys in (
        ("新增", added),
        ("删除", removed),
        ("移位或迁移", moved),
        ("证据来源或角色变化", sources),
        ("条件变化", conditions),
        ("置信度变化", confidence),
    ):
        if keys:
            report(f"{label} {kind} {len(keys)}，例 {min(keys)}")


def _unresolved(document: dict) -> Counter:
    counts = Counter()
    for section, fields in (
        ("unresolvedActions", ("scope", "actionClass", "actionGuideId")),
        ("unresolvedCoordinates", ("scope", "requestSetId")),
        ("unresolvedNames", ("scope", "keyHash")),
        ("unresolvedShellEntries", ("sourceScope", "fixedName", "collisionId")),
    ):
        for item in document.get(section, []):
            counts[section, *(item.get(field) for field in fields), item["reason"]] += 1
    counts.update(
        ("missingShellPrefabs", path)
        for path in document.get("missingShellPrefabs", [])
    )
    return counts


def _guard_native_paths(*, old, new, actions, targets, document) -> None:
    owners = {(action_identity(action=action), action.class_name) for action in actions}
    # Resource bindings survive independently of action attribution. Confirm
    # the exact target is still configured for the same shell, not a sibling.
    live = {
        (_target(row=row), _shell_source(item=item))
        for row in document["resourceRelations"]
        for item in row.get("evidence", ())
        if "sourceScope" in item
    }
    live.update(
        (target, _shell_source(item=item))
        for (_, target), row in new.items()
        for item in row.get("shellEvidence", ())
    )
    for key, row in old.items():
        identity, target = key
        if target not in targets:
            continue
        current = new.get(key, {})
        for name in _playback_classes(row=row) - _playback_classes(row=current):
            if (identity, name) in owners:
                raise ValueError(
                    f"{key} {name} motion_selection 或 fieldWrite 播放证据丢失"
                )
        paths = _native_paths(row=current)
        for name, source, selection, confidence in _native_paths(row=row) - paths:
            if confidence != "proven" or (identity, name) not in owners:
                continue
            scope, path, fixed = source
            lost = next(
                (
                    item["reason"]
                    for item in document.get("unresolvedShellEntries", ())
                    if item["sourceScope"] == scope
                    and item.get("shellListPath", path) == path
                    and (item["fixedName"] or item.get("fixedId")) == fixed
                    and item["collisionId"] in (-1, target[2])
                ),
                None,
            )
            if (target, source) in live or lost:
                reason = (
                    "原生路径置信度降低"
                    if (name, source, selection, "derived") in paths
                    else lost or "原生证据丢失"
                )
                raise ValueError(
                    f"{key} {name} {source} {_NATIVE} {selection} {reason}"
                )


def audit_relations(
    *,
    document: dict,
    request_sets: RequestSetCatalog,
    actions: list[ActionSeed],
    output_path: Path,
    report: Callable[[str], None],
) -> None:
    """Validate new relations without modifying either document or writing files."""
    targets = Counter(record.target_key for record in request_sets.records)
    previous = (
        json.loads(s=output_path.read_text(encoding="utf-8"))
        if output_path.exists()
        else None
    )
    for section, field in (
        ("actionRelations", "actionIdentity"),
        ("resourceRelations", "resourceIdentity"),
    ):
        new = {}
        for row in document[section]:
            owner = row.get(field)
            if not isinstance(owner, str) or not owner.strip():
                raise ValueError(f"{section} 缺少 {field}，目标 {_target(row=row)}")
            target = _target(row=row)
            key = owner, target
            if targets[target] != 1:
                raise ValueError(f"{key} 精确匹配到 {targets[target]} 条 requestSet")
            if key in new:
                raise ValueError(f"{key} 重复的 {section} 关系")
            _check_source(
                row=row,
                key=key,
                action=section == "actionRelations",
            )
            new[key] = row
        if previous is None:
            continue
        old = {(row[field], _target(row=row)): row for row in previous[section]}
        _changes(
            old=old,
            new=new,
            report=report,
            label=section,
        )
        if section == "actionRelations":
            _guard_native_paths(
                old=old,
                new=new,
                targets=targets,
                actions=actions,
                document=document,
            )
    if previous is None:
        report("ActionMap 首次生成，已校验当前关系，无旧表可比较")
        return
    before, after = _unresolved(document=previous), _unresolved(document=document)
    for kind, counts in (("新增", after - before), ("减少", before - after)):
        if counts:
            report(
                f"ActionMap 未解析项{kind} {sum(counts.values())}，例 {next(iter(counts))}"
            )
