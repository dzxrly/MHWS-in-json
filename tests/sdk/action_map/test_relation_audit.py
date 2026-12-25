import json
from pathlib import Path
import tempfile
import unittest

from sdk.action_map_exporter.models import ActionSeed, RequestSetIdentity
from sdk.action_map_exporter.relation_audit import audit_relations
from sdk.action_map_exporter.request_sets import RequestSetCatalog


class RelationAuditTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[3] / ".tmp"
        root.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "ActionMap.json"
        self.action = ActionSeed(
            scope="Wp01",
            class_name="app.Shot",
            guide_id=7,
            guide_order=1,
            internal_name="Shot",
            name_guid="",
            japanese_name="",
            source_files=(),
        )
        self.records = [
            RequestSetIdentity(
                scope="Wp01",
                rcol=rcol,
                request_set_id=2,
                key_hash=3,
                source_request_set_ordinal=4,
            )
            for rcol in ("a.rcol", "b.rcol")
        ]
        self.row = {
            "scope": "Wp01",
            "rcol": "a.rcol",
            "requestSetId": 2,
            "keyHash": 3,
            "sourceRequestSetOrdinal": 4,
            "actionIdentity": "guide:Wp01:7",
            "resolutionMethods": ["action_name_hash_candidate"],
            "conditions": [],
            "confidence": "derived",
        }
        self.document = {"actionRelations": [self.row], "resourceRelations": []}
        self.messages = []

    def audit(self):
        audit_relations(
            document=self.document,
            request_sets=RequestSetCatalog(records=self.records),
            actions=[self.action],
            output_path=self.path,
            report=self.messages.append,
        )

    def baseline(self):
        self.path.write_text(
            data=json.dumps(obj=self.document),
            encoding="utf-8",
        )

    def native(self):
        condition = {"kind": "shell_path", "chargeLevel": 1}
        path = {
            "sourceScope": "Wp01",
            "shellListPath": "Shots.user",
            "fixedName": "Normal",
            "entryIndex": 1,
            "collisionId": 2,
            "nameResolution": "native_shell_path",
            "nativePath": {
                "confidence": "proven",
                "actionClass": "app.Shot",
                "evidence": {"callAddress": 123},
            },
            "conditions": [condition],
        }
        self.row.update(
            resolutionMethods=["native_shell_path"],
            confidence="proven",
            conditions=[condition],
            shellEvidence=[path],
        )
        return path

    def test_exact_identity_allows_reuse_but_rejects_duplicates_and_missing_targets(
        self,
    ):
        rows = self.document["actionRelations"]
        rows.extend(
            [
                {**self.row, "actionIdentity": "guide:Wp01:8"},
                {**self.row, "rcol": "b.rcol"},
            ]
        )
        self.audit()
        self.assertFalse(self.path.exists())
        rows.append({**self.row, "rcol": "A.rcol"})
        with self.assertRaisesRegex(
            ValueError,
            "重复",
        ):
            self.audit()
        rows[-1]["sourceRequestSetOrdinal"] = 1
        with self.assertRaisesRegex(
            ValueError,
            "精确匹配",
        ):
            self.audit()

    def test_merged_sources_cannot_hide_weak_or_foreign_names(self):
        self.row["resolutionMethods"].append("action_handling_shell_family")
        with self.assertRaisesRegex(
            ValueError,
            "action_handling_shell_family",
        ):
            self.audit()
        self.document["actionRelations"] = []
        self.document["resourceRelations"] = [
            {
                **self.row,
                "resourceIdentity": "ammo:item:test",
                "resourceRole": "ammo",
                "resourceNameSource": "weapon_gun_static_item_table+shell_collider_rule",
                "resolutionMethods": ["bow_homing_body_hit_collider"],
            }
        ]
        with self.assertRaisesRegex(
            ValueError,
            "weapon_gun_static_item_table",
        ):
            self.audit()

    def test_native_evidence_is_required_for_each_path(self):
        path = self.native()
        self.row["conditions"].append({"kind": "shell_path", "chargeLevel": 2})
        with self.assertRaisesRegex(
            ValueError,
            "conditions",
        ):
            self.audit()
        self.row["conditions"].pop()
        self.row["shellEvidence"].append(
            {**path, "conditions": [{"kind": "shell_path", "chargeLevel": 2}]}
        )
        with self.assertRaisesRegex(
            ValueError,
            "conditions",
        ):
            self.audit()
        self.row["shellEvidence"] = [{**path, "nativePath": {}}]
        with self.assertRaisesRegex(
            ValueError,
            "nativePath",
        ):
            self.audit()

    def test_proven_branch_cannot_hide_behind_another_level(self):
        path = self.native()
        second = {"kind": "shell_path", "chargeLevel": 2}
        self.row["conditions"].append(second)
        self.row["shellEvidence"].append(
            {
                **path,
                "conditions": [second],
                "nativePath": {**path["nativePath"], "confidence": "derived"},
            }
        )
        with self.assertRaisesRegex(
            ValueError,
            "confidence",
        ):
            self.audit()
        self.row["confidence"] = "derived"
        self.audit()
        self.baseline()
        del path["nativePath"]["confidence"]
        with self.assertRaisesRegex(
            ValueError,
            "nativePath",
        ):
            self.audit()
        path["nativePath"]["confidence"] = "derived"
        with self.assertRaisesRegex(
            ValueError,
            "置信度降低",
        ):
            self.audit()
        self.row["conditions"].pop(0)
        self.row["shellEvidence"].pop(0)
        with self.assertRaisesRegex(
            ValueError,
            "原生证据丢失",
        ):
            self.audit()

    def test_same_selection_cannot_have_conflicting_effects(self):
        path = self.native()
        first = path["conditions"][0]
        first.update(
            requires=["riding_finish", "parent_hit_object"],
            rate=1,
            lifetimeSeconds=2,
        )
        self.baseline()
        first["rate"] = 2
        self.audit()
        self.assertIn(
            "条件变化",
            self.messages[-1],
        )
        second = {**first, "requires": list(reversed(first["requires"]))}
        self.row["conditions"].append(second)
        path["conditions"].append(second)
        for key in ("rate", "lifetimeSeconds"):
            second[key] += 1
            with self.assertRaisesRegex(
                ValueError,
                "选择重复",
            ):
                self.audit()
            second[key] -= 1
        second["requires"] = ["riding_finish", "parent_hit_terrain"]
        self.audit()
        second["requires"].append("parent_hit_object")
        with self.assertRaisesRegex(
            ValueError,
            "状态冲突",
        ):
            self.audit()

    def test_native_loss_matches_shell_even_after_reordering(self):
        path = self.native()
        resource = {
            **self.row,
            "resourceIdentity": "shell:Wp01:3",
            "resourceRole": "shell",
            "resourceNameSource": "shell_fixed_enum",
            "resolutionMethods": ["shell_list_prefab_rcol_request_set"],
            "evidence": [
                {
                    "sourceScope": "Wp01",
                    "shellListPath": "Shots.user",
                    "fixedName": "Normal",
                    "entryIndex": 9,
                }
            ],
        }
        self.document["resourceRelations"] = [resource]
        self.baseline()
        self.row["shellEvidence"] = [{**path, "fixedName": "Other"}]
        with self.assertRaisesRegex(
            ValueError,
            "原生证据丢失",
        ):
            self.audit()
        self.row.update(
            resolutionMethods=["track_owner_collider"],
            shellEvidence=[],
            conditions=[],
        )
        with self.assertRaisesRegex(
            ValueError,
            "原生证据丢失",
        ):
            self.audit()
        self.document["actionRelations"] = []
        with self.assertRaisesRegex(
            ValueError,
            "原生证据丢失",
        ):
            self.audit()
        self.document["resourceRelations"] = []
        self.document["unresolvedShellEntries"] = [
            {**path, "entryIndex": 9, "reason": "selector_missing"}
        ]
        with self.assertRaisesRegex(
            ValueError,
            "selector_missing",
        ):
            self.audit()
        self.document["unresolvedShellEntries"][0]["fixedName"] = "Other"
        self.audit()
        self.assertIn(
            "未解析项新增",
            self.messages[-1],
        )

    def test_playback_cannot_silently_revert_to_an_unverified_scan(self):
        self.row.update(
            resolutionMethods=["conditional_motion_set"],
            conditions=[{"kind": "motion_selection", "directions": ["L"]}],
            confidence="proven",
            evidence=[
                {
                    "actionClass": self.action.class_name,
                    "motionBranch": {"playAddress": "0x10", "setMotionTarget": "0x20"},
                }
            ],
        )
        self.baseline()
        self.row["evidence"][0].pop("motionBranch")
        self.row["resolutionMethods"] = ["track_owner_collider"]
        with self.assertRaisesRegex(
            ValueError,
            "motion_selection",
        ):
            self.audit()
        self.document["actionRelations"] = []
        with self.assertRaisesRegex(
            ValueError,
            "motion_selection",
        ):
            self.audit()
        self.records.pop(0)
        self.audit()

    def test_normal_moves_and_corrections_are_diagnostic(self):
        path = self.native()
        self.baseline()
        path["entryIndex"] += 1
        path["nativePath"]["evidence"]["callAddress"] += 1
        self.audit()
        self.assertFalse(self.messages)
        self.row["rcol"] = "b.rcol"
        self.row["confidence"] = "derived"
        path["nativePath"]["confidence"] = "derived"
        path["conditions"][0]["chargeLevel"] = 2
        self.audit()
        self.assertEqual(
            len(self.messages),
            3,
        )
        self.assertIn(
            "移位或迁移",
            self.messages[0],
        )
        self.row.update(
            resolutionMethods=["inherited_action_method"],
            confidence="proven",
            shellEvidence=[],
        )
        self.baseline()
        self.document["actionRelations"] = []
        self.audit()
        self.assertIn(
            "删除",
            self.messages[-1],
        )
