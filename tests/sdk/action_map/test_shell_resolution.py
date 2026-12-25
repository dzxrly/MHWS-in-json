from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import unittest
from unittest.mock import patch


from sdk.action_map_exporter.builder import _merge_action_relations
from sdk.action_map_exporter.models import (
    ActionSeed,
    PfbResourceDocument,
    RequestSetIdentity,
    ShellCollisionReference,
    ShellEntryRecord,
)
from sdk.action_map_exporter.pfb import PfbResourceCatalog
from sdk.action_map_exporter.request_sets import RequestSetCatalog
from sdk.action_map_exporter.resource_relations import build_resource_relations
from sdk.action_map_exporter.scanners import AmmoItemMapCatalog
from sdk.action_map_exporter.shell_relations import build_shell_relations
from sdk.action_map_exporter.shell_requests import resolve_shell_requests
from sdk.action_map_exporter.shells import AmmoNameCatalog, ShellCatalog
from sdk.action_map_exporter.utils import murmur3_utf16


class ShellResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.action = ActionSeed(
            "Wp02", "app.cHunterWp02Action.TEST", 1, 1, "TEST", "", "Action", ()
        )
        self.entry = ShellEntryRecord(
            "Wp02",
            "Wp02/Shell/Test.user.3.json",
            0,
            "Wp02",
            0,
            "TEST",
            1,
            "",
            "GameDesign/Player/ActionData/Wp02/Shell/Root.pfb",
            "",
            (0,),
        )
        self.target = RequestSetIdentity(
            "Wp02",
            "Wp02/Collision/Shell/Test.rcol.38.json",
            0,
            murmur3_utf16(self.action.japanese_name),
            0,
            "app.col_user_data.AttackParamPlShell",
        )
        self.shells = ShellCatalog([self.entry], AmmoNameCatalog([]), {})
        self.ammo = AmmoItemMapCatalog({}, [])
        self.resource = "GameDesign/Player/ActionData/Wp02/Collision/Shell/Test.rcol"
        self.prefabs = PfbResourceCatalog(
            [
                PfbResourceDocument(
                    self.entry.prefab_path,
                    self.entry.prefab_path + ".17",
                    (self.resource, "natives/STM/" + self.resource + ".38"),
                )
            ]
        )

    def test_aliases_share_one_exact_target_and_retain_all_evidence(self) -> None:
        requests = RequestSetCatalog(
            [self.target, replace(self.target, resource_paths=("metadata.user",))]
        )
        resolution = resolve_shell_requests(self.shells, self.prefabs, requests)
        self.assertEqual(resolution.unresolved, [])
        self.assertEqual(
            {item.request_set.target_key for item in resolution.resolved},
            {self.target.target_key},
        )
        with (
            patch(
                "sdk.action_map_exporter.shell_relations.resolve_shell_requests",
                side_effect=AssertionError("must reuse resolution"),
            ),
            patch(
                "sdk.action_map_exporter.resource_relations.resolve_shell_requests",
                side_effect=AssertionError("must reuse resolution"),
            ),
        ):
            actions = build_shell_relations(
                shells=self.shells,
                prefabs=self.prefabs,
                request_sets=requests,
                ammo_item_map=self.ammo,
                actions=[self.action],
                resolution=resolution,
            )
            resources = build_resource_relations(
                self.shells, self.prefabs, requests, self.ammo, resolution=resolution
            )
        self.assertEqual(len(actions.relations), 1)
        self.assertEqual(len(resources.relations), 1)
        for evidence in (
            actions.relations[0]["shellEvidence"],
            resources.relations[0]["evidence"],
        ):
            self.assertEqual(len(evidence), 2)
            self.assertEqual(
                {item["rcolResourcePath"] for item in evidence},
                {self.resource, "natives/STM/" + self.resource + ".38"},
            )
            self.assertTrue(
                all(
                    item["prefabTraversal"] == [self.entry.prefab_path]
                    for item in evidence
                )
            )

    def test_distinct_ordinals_are_ambiguous_but_one_named_target_is_resolvable(
        self,
    ) -> None:
        duplicate = replace(self.target, source_request_set_ordinal=1)
        result = resolve_shell_requests(
            self.shells, self.prefabs, RequestSetCatalog([self.target, duplicate])
        )
        self.assertEqual(result.resolved, [])
        self.assertEqual(result.unresolved[0].candidate_count, 2)
        self.assertEqual(result.unresolved[0].reason, "rcol_request_set_ambiguous")
        result = resolve_shell_requests(
            self.shells,
            self.prefabs,
            RequestSetCatalog([self.target, replace(duplicate, key_hash=0)]),
        )
        self.assertEqual(
            {item.request_set.target_key for item in result.resolved},
            {self.target.target_key},
        )

    def test_native_paths_keep_conditions_and_exact_collider_per_class(self) -> None:
        entry = replace(
            self.entry,
            collision_ids=(0, 1),
            collision_references=(
                ShellCollisionReference(
                    collision_id=0,
                    role="primary",
                    source_field="_AttackCollisionID",
                    source_path=self.entry.shell_list_path,
                ),
                ShellCollisionReference(
                    collision_id=1,
                    role="sub_collision",
                    source_field="_SubCollisionIDList",
                    source_path="param.user",
                ),
            ),
        )
        other = replace(
            self.action,
            class_name="app.Other",
        )
        unguided = replace(
            self.action,
            class_name="app.Child",
            guide_id=-1,
            guided=False,
            japanese_name="",
        )
        paths = [
            dict(
                action=action,
                entry=entry,
                evidence={"call": mode},
                conditions=[
                    {
                        "kind": "shell_path",
                        "trigger": "shoot",
                        "mode": mode,
                        "phase": phase,
                    }
                ],
            )
            for action, mode, phase in (
                (self.action, "BASIC_SHOOT", "initial"),
                (other, "CHARGE_SHOOT", "follow_up"),
            )
        ]
        paths[1]["confidence"] = "derived"
        direct = {
            **paths[0],
            "conditions": [{"kind": "shell_path", "trigger": "direct"}],
            "evidence": {"call": "createShell"},
        }
        pending = {"entry": entry, "reason": "emitter branch not resolved"}
        child_target = replace(
            self.target,
            request_set_id=1,
            key_hash=0,
        )
        result = build_shell_relations(
            shells=ShellCatalog(
                entries=[entry],
                ammo_names=self.shells.ammo_names,
                core_ammo_types={},
            ),
            prefabs=self.prefabs,
            request_sets=RequestSetCatalog(records=[self.target, child_target]),
            ammo_item_map=self.ammo,
            actions=[self.action, other, unguided],
            native_paths=[
                *paths,
                paths[0],
                direct,
                {**direct, "action": unguided, "collision_id": 1},
                pending,
                pending,
            ],
        )
        primary, child = result.relations
        self.assertEqual(
            first=primary["requestSetId"],
            second=0,
        )
        self.assertIn(
            member="shell_rcol_action_name_hash",
            container=primary["resolutionMethods"],
        )
        self.assertIn(
            member="native_shell_path",
            container=primary["resolutionMethods"],
        )
        self.assertCountEqual(
            first=primary["conditions"],
            second=[path["conditions"][0] for path in paths],
        )
        self.assertEqual(
            first=primary["confidence"],
            second="derived",
        )
        # Neither the exact hash nor a separate proof of this collision
        # establishes the inferred condition of the second action class.
        (exact,) = build_shell_relations(
            shells=self.shells,
            prefabs=self.prefabs,
            request_sets=RequestSetCatalog(records=[self.target]),
            ammo_item_map=self.ammo,
            actions=[self.action],
        ).relations
        for relations in ([primary, exact], [exact, primary]):
            (merged,) = _merge_action_relations(relations=relations)
            self.assertEqual(
                first=merged["confidence"],
                second="derived",
            )
        # Both prefab references are retained for each of the two paths.
        native = [item for item in primary["shellEvidence"] if "nativePath" in item]
        self.assertEqual(
            first=len(native),
            second=4,
        )
        expected = {path["action"].class_name: path for path in paths}
        for item in native:
            path = expected[item["nativePath"]["actionClass"]]
            self.assertEqual(
                first=item["nativePath"]["confidence"],
                second=path.get("confidence", "proven"),
            )
            self.assertEqual(
                first=item["conditions"],
                second=path["conditions"],
            )
            self.assertEqual(
                first=item["nativePath"]["evidence"],
                second=path["evidence"],
            )
        self.assertEqual(
            first=child["actionIdentity"],
            second="class:Wp02:app.Child",
        )
        self.assertEqual(
            first=child["conditions"],
            second=direct["conditions"],
        )
        self.assertEqual(
            first=child["requestSetId"],
            second=1,
        )
        self.assertEqual(
            first=child["shellEvidence"][0]["collisionReferences"][0]["role"],
            second="sub_collision",
        )
        self.assertEqual(
            first=[item.reason for item in result.unresolved],
            second=[pending["reason"]],
        )

    def test_native_paths_cannot_borrow_a_target_or_missing_proof(self) -> None:
        path = dict(
            action=self.action,
            entry=self.entry,
            conditions=[{"kind": "shell_path", "trigger": "direct"}],
            evidence={"call": "shoot"},
        )
        off_path = replace(
            self.target,
            rcol="Wp02/Other.rcol.38.json",
        )
        for target, change, error in (
            (off_path, {}, "requestSet"),
            (self.target, {"conditions": []}, "shell_path"),
            (
                self.target,
                {"conditions": [{"kind": "shell_path", "mode": "SWORD"}]},
                "shell_path",
            ),
            (self.target, {"evidence": {}}, "原生证据"),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(
                expected_exception=ValueError,
                expected_regex=error,
            ):
                build_shell_relations(
                    shells=self.shells,
                    prefabs=self.prefabs,
                    request_sets=RequestSetCatalog(records=[target]),
                    ammo_item_map=self.ammo,
                    actions=[self.action],
                    native_paths=[{**path, **change}],
                )

    def test_proven_shell_does_not_promote_a_name_candidate(self) -> None:
        (proven,) = build_shell_relations(
            shells=self.shells,
            prefabs=self.prefabs,
            request_sets=RequestSetCatalog(records=[self.target]),
            ammo_item_map=self.ammo,
            actions=[self.action],
        ).relations
        candidate = {
            **proven,
            "source": "static_action_name_hash",
            "confidence": "derived",
            "resolutionMethods": ["action_name_hash_candidate"],
            "conditions": [
                {"kind": "action_name_hash_candidates", "candidateGuideIds": [1, 2]}
            ],
            "shellEvidence": [],
        }
        for relations in ([candidate, proven], [proven, candidate]):
            self.assertEqual(
                first=_merge_action_relations(relations=relations),
                second=[proven],
            )

    def test_unmatched_shell_produces_resources_without_pseudo_actions(self) -> None:
        requests = RequestSetCatalog([self.target])
        actions = build_shell_relations(
            shells=self.shells,
            prefabs=self.prefabs,
            request_sets=requests,
            ammo_item_map=self.ammo,
            actions=[],
        )
        resources = build_resource_relations(
            self.shells, self.prefabs, requests, self.ammo
        )
        self.assertEqual(actions.relations, [])
        self.assertEqual(len(resources.relations), 1)


if __name__ == "__main__":
    unittest.main()
