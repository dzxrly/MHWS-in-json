from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
import json

from .action_relations import action_identity, get_action_name_hash
from .models import (
    ActionSeed,
    RequestSetIdentity,
    ShellEntryRecord,
    UnresolvedShellEntry,
)
from .pfb import PfbResourceCatalog
from .request_sets import RequestSetCatalog
from .scanners import AmmoItemMapCatalog
from .shells import ShellCatalog
from .collision_references import collision_evidence
from .shell_requests import (
    ResolvedShellRequest,
    ShellRequestResolution,
    _unresolved,
    reference_evidence,
    resolve_shell_requests,
)

_NATIVE = "native_shell_path"
_NAME_HASH = "shell_rcol_action_name_hash"


@dataclass(slots=True)
class ShellRelationResult:
    relations: list[dict[str, object]]
    entries_with_relations: int
    unresolved: list[UnresolvedShellEntry]
    entries: int


def shell_path_confidence(*, evidence: Iterable[dict]) -> str:
    # A separate proof of the target cannot validate an inferred path condition.
    return (
        "derived"
        if any(
            item["nativePath"]["confidence"] == "derived"
            for item in evidence
            if "nativePath" in item
        )
        else "proven"
    )


class _ShellRelationBuilder:
    def __init__(self, request_set: RequestSetIdentity, action: ActionSeed) -> None:
        self.request_set = request_set
        self.action = action
        self._evidence: dict[str, dict[str, object]] = {}

    def add_evidence(self, *, item: ResolvedShellRequest, path: dict | None) -> None:
        entry = item.entry
        evidence = {
            **reference_evidence(
                entry=entry,
                chain=item.prefab_chain,
                resource=item.rcol_resource_path,
            ),
            "shellNameHash": entry.shell_name_hash,
            "ammoTypeName": entry.ammo_type_name,
            "prefabArchivePath": item.prefab_chain[0].archive_path,
            "mainParamPath": entry.main_param_path,
            "collisionId": item.collision_id,
            "nameResolution": _NAME_HASH if path is None else _NATIVE,
            **collision_evidence(
                entry=entry,
                collision_id=item.collision_id,
            ),
        }
        if path is not None:
            # Several action classes can share a guide. Preserve the actual
            # producer and its own conditions on each evidence item.
            evidence["nativePath"] = {
                "actionClass": path["action"].class_name,
                "confidence": path["confidence"],
                "evidence": path["evidence"],
            }
            conditions = []
            for condition in path["conditions"]:
                if condition not in conditions:
                    conditions.append(condition)
            evidence["conditions"] = sorted(conditions, key=repr)
        key = json.dumps(
            obj=evidence,
            sort_keys=True,
        )
        self._evidence.setdefault(key, evidence)

    def build(self) -> dict[str, object]:
        sources = {"static_shell_prefab"}
        methods = {"shell_list_prefab_rcol"}
        conditions = []
        evidence = sorted(self._evidence.values(), key=repr)
        for item in evidence:
            if "nativePath" not in item:
                sources.add("static_action_name_hash")
                methods.add(_NAME_HASH)
                continue
            sources.add(_NATIVE)
            methods.add(_NATIVE)
            # Each shell_path is one alternative. Its fields must stay together.
            for condition in item["conditions"]:
                if condition not in conditions:
                    conditions.append(condition)
        relation: dict[str, object] = {
            "scope": self.request_set.scope,
            "actionIdentity": action_identity(self.action),
            "actionOrder": self.action.guide_order,
            "actionInternalName": self.action.internal_name,
            "actionNameGuid": self.action.name_guid,
            "actionJapaneseName": self.action.japanese_name,
            "fallbackName": self.action.internal_name or self.action.class_name,
            "source": "+".join(sorted(sources)),
            "resolutionMethods": sorted(methods),
            "confidence": shell_path_confidence(evidence=evidence),
            "conditions": conditions,
            "rcol": self.request_set.rcol,
            "requestSetId": self.request_set.request_set_id,
            "keyHash": self.request_set.key_hash,
            "sourceRequestSetOrdinal": self.request_set.source_request_set_ordinal,
            "evidence": [],
            "shellEvidence": evidence,
            "actionGuideId": self.action.guide_id,
        }
        action_hash = get_action_name_hash(self.action)
        if action_hash is not None:
            relation["actionNameHash"] = action_hash
        return relation


def _native_collision_id(*, entry: ShellEntryRecord, path: dict) -> int:
    # Emission proves the configured primary collision only. A sub-collision
    # or additional collider requires an explicit selection by the producer.
    if "collision_id" in path:
        collision_id = path["collision_id"]
        if type(collision_id) is int and collision_id in entry.collision_ids:
            return collision_id
        raise ValueError(
            f"{entry.shell_list_path}[{entry.entry_index}] 未配置碰撞 {collision_id!r}"
        )
    primary = {
        ref.collision_id for ref in entry.collision_references if ref.role == "primary"
    }
    if len(primary) == 1:
        return next(iter(primary))
    if not entry.collision_references and len(entry.collision_ids) == 1:
        return entry.collision_ids[0]
    raise ValueError(f"{entry.shell_list_path}[{entry.entry_index}] 没有唯一的主碰撞")


def build_shell_relations(
    shells: ShellCatalog,
    prefabs: PfbResourceCatalog,
    request_sets: RequestSetCatalog,
    ammo_item_map: AmmoItemMapCatalog,
    actions: list[ActionSeed],
    *,
    resolution: ShellRequestResolution | None = None,
    native_paths: Iterable[dict] = (),
) -> ShellRelationResult:
    resolution = resolution or resolve_shell_requests(
        shells=shells,
        prefabs=prefabs,
        request_sets=request_sets,
    )
    actions_by_hash: dict[tuple[str, int], dict[str, ActionSeed]] = defaultdict(dict)
    for action in actions:
        action_hash = get_action_name_hash(action=action)
        if action_hash is not None:
            actions_by_hash[action.scope, action_hash].setdefault(
                action_identity(action=action), action
            )

    builders: dict[tuple[object, ...], _ShellRelationBuilder] = {}
    matched_entries: set[tuple[str, int]] = set()
    targets: dict[tuple[ShellEntryRecord, int], list[ResolvedShellRequest]] = (
        defaultdict(list)
    )
    unresolved = set(resolution.unresolved)

    def bind(
        *, item: ResolvedShellRequest, action: ActionSeed, path: dict | None = None
    ) -> None:
        matched_entries.add((item.entry.source_scope, item.entry.entry_index))
        relation_key = (action_identity(action), *item.request_set.target_key)
        if relation_key not in builders:
            builders[relation_key] = _ShellRelationBuilder(
                request_set=item.request_set,
                action=action,
            )
        builders[relation_key].add_evidence(
            item=item,
            path=path,
        )

    for item in resolution.resolved:
        entry = item.entry
        targets[entry, item.collision_id].append(item)
        core_type = shells.get_core_ammo_type_name(entry=entry)
        if core_type and ammo_item_map.find(shell_type_name=core_type) is not None:
            continue
        # A name hash binds only this request set. Other collisions of the
        # same shell and similarly named shells need their own evidence.
        matches = actions_by_hash.get((entry.source_scope, item.request_set.key_hash))
        if not matches or len(matches) != 1:
            continue
        (action,) = matches.values()
        bind(
            item=item,
            action=action,
        )

    emissions: dict[tuple[str, ShellEntryRecord, int], list[dict]] = defaultdict(list)
    known_actions = set(actions)
    entries = set(shells.entries)
    for path in native_paths:
        entry = path.get("entry")
        if not isinstance(entry, ShellEntryRecord) or entry not in entries:
            raise ValueError(f"{_NATIVE} 引用了当前弹体表中不存在的条目 {entry!r}")
        label = f"{entry.shell_list_path}[{entry.entry_index}] {entry.fixed_name}"
        if "reason" in path:
            reason = path["reason"]
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError(f"{label} 缺少未解析原因")
            unresolved.add(
                _unresolved(
                    entry=entry,
                    collision_id=path.get("collision_id", -1),
                    reason=reason.strip(),
                )
            )
            continue

        action = path.get("action")
        if (
            not isinstance(action, ActionSeed)
            or not action.class_name.strip()
            or action not in known_actions
            or action.scope != entry.source_scope
        ):
            raise ValueError(f"{label} 缺少对应的原生动作来源 {action!r}")
        confidence = path.get("confidence", "proven")
        if confidence not in ("proven", "derived"):
            raise ValueError(
                f"{label} {action.class_name} 非法原生路径证据等级 {confidence!r}"
            )
        evidence = path.get("evidence")
        conditions = path.get("conditions")
        if not isinstance(evidence, dict) or not evidence:
            raise ValueError(f"{label} {action.class_name} 缺少原生证据")
        if (
            not isinstance(conditions, list)
            or not conditions
            or not all(
                isinstance(condition, dict)
                and condition.get("kind") == "shell_path"
                and isinstance(condition.get("trigger"), str)
                and condition["trigger"].strip()
                for condition in conditions
            )
        ):
            raise ValueError(f"{label} {action.class_name} 缺少明确的 shell_path 条件")
        collision_id = _native_collision_id(
            entry=entry,
            path=path,
        )
        emissions[action.class_name, entry, collision_id].append(
            {**path, "confidence": confidence}
        )

    for (class_name, entry, collision_id), paths in emissions.items():
        resolved = targets.get((entry, collision_id), [])
        # Prefab aliases can yield several traces to one exact target.
        if len({item.request_set.target_key for item in resolved}) != 1:
            raise ValueError(
                f"{entry.shell_list_path}[{entry.entry_index}] {entry.fixed_name} "
                f"{class_name} 碰撞 {collision_id} 在 {entry.prefab_path} 没有唯一的 requestSet"
            )
        # A literal call establishes reachability. Keep a more specific
        # trigger for this producer and collision without adding a broad OR.
        specific = [
            path
            for path in paths
            if path["conditions"] != [{"kind": "shell_path", "trigger": "direct"}]
        ]
        for path in specific or paths:
            for item in resolved:
                bind(
                    item=item,
                    action=path["action"],
                    path=path,
                )

    return ShellRelationResult(
        relations=[builder.build() for builder in builders.values()],
        entries_with_relations=len(matched_entries),
        unresolved=sorted(
            unresolved,
            key=lambda item: (
                item.source_scope,
                item.entry_index,
                item.collision_id,
                item.reason,
            ),
        ),
        entries=len(shells.entries),
    )


def unresolved_shell_to_dict(item: UnresolvedShellEntry) -> dict[str, object]:
    return {
        "sourceScope": item.source_scope,
        "entryIndex": item.entry_index,
        "fixedName": item.fixed_name,
        "prefabPath": item.prefab_path,
        "collisionId": item.collision_id,
        "reason": item.reason,
        "candidateCount": item.candidate_count,
        "rcolResources": list(item.rcol_resources),
    }
