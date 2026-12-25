from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .action_relations import action_identity, get_action_name_hash
from .models import (
    ActionSeed,
    RequestSetIdentity,
    UnresolvedShellEntry,
)
from .pfb import PfbResourceCatalog
from .request_sets import RequestSetCatalog
from .scanners import AmmoItemMapCatalog
from .shells import ShellCatalog
from .collision_references import collision_evidence
from .shell_requests import (
    ShellRequestResolution,
    reference_evidence,
    resolve_shell_requests,
)


@dataclass(slots=True)
class ShellRelationResult:
    relations: list[dict[str, object]]
    entries_with_relations: int
    unresolved: list[UnresolvedShellEntry]
    entries: int


class _ShellRelationBuilder:
    def __init__(self, request_set: RequestSetIdentity, action: ActionSeed) -> None:
        self.request_set = request_set
        self.action = action
        self._evidence: dict[str, dict[str, object]] = {}

    def add_evidence(self, item: dict[str, object]) -> None:
        self._evidence.setdefault(repr(item), item)

    def build(self) -> dict[str, object]:
        relation: dict[str, object] = {
            "scope": self.request_set.scope,
            "actionIdentity": action_identity(self.action),
            "actionOrder": self.action.guide_order,
            "actionInternalName": self.action.internal_name,
            "actionNameGuid": self.action.name_guid,
            "actionJapaneseName": self.action.japanese_name,
            "fallbackName": self.action.internal_name,
            "source": "static_action_name_hash+static_shell_prefab",
            "resolutionMethods": [
                "shell_list_prefab_rcol",
                "shell_rcol_action_name_hash",
            ],
            "confidence": "proven",
            "conditions": [],
            "rcol": self.request_set.rcol,
            "requestSetId": self.request_set.request_set_id,
            "keyHash": self.request_set.key_hash,
            "sourceRequestSetOrdinal": self.request_set.source_request_set_ordinal,
            "evidence": [],
            "shellEvidence": sorted(self._evidence.values(), key=repr),
            "actionGuideId": self.action.guide_id,
        }
        action_hash = get_action_name_hash(self.action)
        if action_hash is not None:
            relation["actionNameHash"] = action_hash
        return relation


def build_shell_relations(
    shells: ShellCatalog,
    prefabs: PfbResourceCatalog,
    request_sets: RequestSetCatalog,
    ammo_item_map: AmmoItemMapCatalog,
    actions: list[ActionSeed],
    *,
    resolution: ShellRequestResolution | None = None,
) -> ShellRelationResult:
    resolution = resolution or resolve_shell_requests(
        shells=shells,
        prefabs=prefabs,
        request_sets=request_sets,
    )
    actions_by_hash: dict[tuple[str, int], dict[str, ActionSeed]] = defaultdict(dict)
    for action in actions:
        action_hash = get_action_name_hash(action)
        if action_hash is not None:
            actions_by_hash[action.scope, action_hash].setdefault(
                action_identity(action), action
            )

    builders: dict[tuple[object, ...], _ShellRelationBuilder] = {}
    matched_entries: set[tuple[str, int]] = set()
    for item in resolution.resolved:
        entry = item.entry
        core_type = shells.get_core_ammo_type_name(entry=entry)
        if core_type and ammo_item_map.find(shell_type_name=core_type) is not None:
            continue
        # A name hash binds only this request set. Other collisions of the
        # same shell and similarly named shells need their own evidence.
        matches = actions_by_hash.get((entry.source_scope, item.request_set.key_hash))
        if not matches or len(matches) != 1:
            continue
        (action,) = matches.values()
        matched_entries.add((entry.source_scope, entry.entry_index))
        relation_key = (action_identity(action), *item.request_set.target_key)
        if relation_key not in builders:
            builders[relation_key] = _ShellRelationBuilder(
                request_set=item.request_set,
                action=action,
            )
        builder = builders[relation_key]
        builder.add_evidence(
            {
                **reference_evidence(
                    item.entry, item.prefab_chain, item.rcol_resource_path
                ),
                "shellNameHash": item.entry.shell_name_hash,
                "ammoTypeName": item.entry.ammo_type_name,
                "prefabPath": item.entry.prefab_path,
                "prefabArchivePath": item.prefab_chain[0].archive_path,
                "mainParamPath": item.entry.main_param_path,
                "collisionId": item.collision_id,
                "rcolResourcePath": item.rcol_resource_path,
                "nameResolution": "shell_rcol_action_name_hash",
                **collision_evidence(item.entry, item.collision_id),
            }
        )

    return ShellRelationResult(
        relations=[builder.build() for builder in builders.values()],
        entries_with_relations=len(matched_entries),
        unresolved=sorted(
            resolution.unresolved,
            key=lambda item: (
                item.source_scope,
                item.entry_index,
                item.collision_id,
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
