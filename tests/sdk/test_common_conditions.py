"""Check reviewed native condition cases, guards and missing runtime inputs."""

import unittest

from sdk.enemy_logic_exporter.shared.logic.common_conditions import recover_condition
from sdk.enemy_logic_exporter.shared.logic.expressions import evaluate_expression
from sdk.enemy_logic_exporter.shared.logic.predicates import RuleRegistry

PREFIX = "app.btable.EmCommonCommand."


class ResourcesFixture:

    def part_name(self, parts_type):
        return {"[1] LEFT_WING": "左翼"}[parts_type]

    def enemy_name(self, enemy_id):
        raise ValueError(enemy_id)

    def reference(self, wrapper):
        return next(iter(wrapper.values()))["path"]

    def read(self, relative):
        if relative == "shared-table":
            return {"_OrderBank": {"bank": {"path": "shared-bank"}}}
        if relative == "shared-bank":
            return {
                "_CommandArgumentSettingList": [
                    {
                        PREFIX
                        + "cPartsArgSetting": {
                            "_ParamParts": {"parts": {"path": "shared-parts"}}
                        }
                    }
                ]
            }
        if relative != "shared-parts":
            raise KeyError(relative)
        return {
            "_PartsBreakArray": {
                "parts": {
                    "_DataArray": [
                        {
                            "record": {
                                "_InstanceGuid": "wing-guid",
                                "_PartsType": "[1] LEFT_WING",
                            }
                        }
                    ]
                }
            }
        }


class CommonConditionTests(unittest.TestCase):
    def bind(self, command, argument):
        return recover_condition(
            node=dict(
                commandType=PREFIX + command,
                argument=argument,
                sourceResource="shared-table",
            ),
            enemy_id="EM0002_00_0",
            resources=ResourcesFixture(),
        )

    def evaluate(self, recovered, context):
        return evaluate_expression(
            recovered["expression"], RuleRegistry.load(), context
        ).truth

    def test_rank_guard_and_missing_input(self):
        node = self.bind(
            "cCheckSelfType",
            {
                "_EditCategory": "[2] QUEST_RANK",
                "QuestRank": {"rank": {"_EditArg": {"value": 2}}},
            },
        )
        context = dict(enemy_command_work_valid=True, self_target_context_valid=True)
        self.assertIsNone(self.evaluate(node, context))
        self.assertTrue(self.evaluate(node, dict(context, environment_current_rank=2)))
        self.assertFalse(self.evaluate(node, dict(context, environment_current_rank=1)))
        self.assertFalse(self.evaluate(node, dict(enemy_command_work_valid=False)))
        self.assertIsNone(
            self.bind(
                "cCheckSelfType",
                {
                    "_EditCategory": "[2] QUEST_RANK",
                    "QuestRank": {"rank": {"_EditArg": 3}},
                },
            )
        )

    def test_enemy_enum_mapping_preserves_native_wildcard(self):
        node = self.bind(
            "cCheckSelfType",
            {
                "_EditCategory": "[1] ENEMY",
                "Enemy": {"enemy": {"_EditArg": "[123] EM0002_50_0"}},
            },
        )
        context = dict(enemy_command_work_valid=True, self_target_context_valid=True)
        self.assertIsNone(self.evaluate(node, context))
        context["enemy_enum_index:123"] = -1
        self.assertTrue(self.evaluate(node, context))
        context["enemy_enum_index:123"] = 5
        self.assertFalse(self.evaluate(node, dict(context, self_basic_enemy_id=3)))
        self.assertTrue(self.evaluate(node, dict(context, self_basic_enemy_id=5)))

    def test_stun_uses_distinct_player_and_enemy_fields(self):
        node = self.bind(
            "cCheckTargetStatus",
            {
                "_EditCategory": "[2] BAD_CONDITION",
                "BadConditions": {"condition": {"_EditArg": "[4] STUN"}},
            },
        )
        player = dict(
            enemy_command_work_valid=True,
            selected_target_key_type=0,
            selected_hunter_context_valid=True,
            selected_hunter_stun_active=True,
        )
        self.assertTrue(self.evaluate(node, player))
        self.assertFalse(
            self.evaluate(node, dict(player, selected_hunter_stun_active=False))
        )
        enemy = dict(
            enemy_command_work_valid=True,
            selected_target_key_type=1,
            selected_enemy_context_enabled=True,
        )
        enemy.update(
            {
                "selected_enemy_condition_state:15": 0,
                "selected_enemy_condition_state:16": 1,
            }
        )
        self.assertTrue(self.evaluate(node, enemy))
        self.assertFalse(
            self.evaluate(node, dict(enemy, selected_enemy_context_enabled=False))
        )
        self.assertFalse(
            self.evaluate(
                node, dict(enemy_command_work_valid=True, selected_target_key_type=-1)
            )
        )
        self.assertIsNone(
            self.evaluate(
                node, dict(enemy_command_work_valid=True, selected_target_key_type=0)
            )
        )

    def test_parts_query_bounds_record_presence_and_count(self):
        node = self.bind(
            "cCheckBreakParts",
            {"_EditType": "[0] BREAK", "_EditBreakPartsGuid": {"guid": "wing-guid"}},
        )
        self.assertEqual(node["summary"], "左翼的破坏次数 > 0")
        self.assertEqual(
            first=node["partBinding"]["source"],
            second="shared-parts",
        )
        lookup = "parts_lookup:wing-guid:"
        context = dict(enemy_command_work_valid=True, self_parts_break_index_count=3)
        context.update(
            {
                lookup + "has_value": True,
                lookup + "index": 2,
                lookup + "record_found": True,
                lookup + "break_count": 1,
            }
        )
        # Runtime lookup index is deliberately different from the label resource's index 0.
        self.assertTrue(self.evaluate(node, context))
        complete = self.bind(
            command="cCheckBreakParts",
            argument={
                "_EditType": "[1] BREAK_ALL",
                "_EditBreakPartsGuid": {"guid": "wing-guid"},
            },
        )
        self.assertIsNone(
            self.evaluate(
                recovered=complete,
                context=context,
            )
        )
        for count, maximum, expected in (
            (0, 0, False),
            (1, 2, False),
            (2, 2, True),
            (3, 2, True),
        ):
            state = context | {
                lookup + "break_count": count,
                lookup + "max_break_count": maximum,
            }
            self.assertIs(
                expr1=self.evaluate(
                    recovered=complete,
                    context=state,
                ),
                expr2=expected,
            )
        for field, value in [
            ("index", 3),
            ("has_value", False),
            ("record_found", False),
            ("break_count", 0),
        ]:
            with self.subTest(field=field):
                modified = dict(context)
                modified[lookup + field] = value
                self.assertFalse(self.evaluate(node, modified))
        del context[lookup + "break_count"]
        self.assertIsNone(self.evaluate(node, context))

    def test_player_ailment_and_down_status_read_the_hunter_fields(self):
        sleep = self.bind(
            "cCheckTargetStatus",
            {
                "_EditCategory": "[2] BAD_CONDITION",
                "BadConditions": {"condition": {"_EditArg": "[2] SLEEP"}},
            },
        )
        player = dict(
            enemy_command_work_valid=True,
            selected_target_key_type=0,
            selected_hunter_context_valid=True,
        )
        self.assertIsNone(self.evaluate(sleep, player))
        key = "selected_hunter_bad_condition:SLEEP"
        self.assertTrue(self.evaluate(sleep, dict(player, **{key: True})))
        self.assertFalse(self.evaluate(sleep, dict(player, **{key: False})))
        enemy = dict(
            enemy_command_work_valid=True,
            selected_target_key_type=1,
            selected_enemy_context_ready=True,
        )
        for condition, first in (
            ("[1] PARALYSE", 5),
            ("[2] SLEEP", 7),
            ("[18] FROZEN", None),
            ("[19] SPIDER_WEB", None),
        ):
            node = self.bind(
                command="cCheckTargetStatus",
                argument={
                    "_EditCategory": "[2] BAD_CONDITION",
                    "BadConditions": {"condition": {"_EditArg": condition}},
                },
            )
            with self.subTest(condition=condition):
                if first is None:
                    self.assertFalse(
                        expr=self.evaluate(
                            recovered=node,
                            context=enemy,
                        )
                    )
                    continue
                context = enemy.copy()
                context[f"selected_enemy_condition_state:{first}"] = 2
                self.assertIsNone(
                    obj=self.evaluate(
                        recovered=node,
                        context=context,
                    )
                )
                context[f"selected_enemy_condition_state:{first + 1}"] = 0
                self.assertFalse(
                    expr=self.evaluate(
                        recovered=node,
                        context=context,
                    )
                )
                context[f"selected_enemy_condition_state:{first + 1}"] = 1
                self.assertTrue(
                    expr=self.evaluate(
                        recovered=node,
                        context=context,
                    )
                )
                context["selected_enemy_context_ready"] = False
                self.assertFalse(
                    expr=self.evaluate(
                        recovered=node,
                        context=context,
                    )
                )
        down = self.bind(
            "cCheckTargetStatus",
            {
                "_EditCategory": "[3] STATUS",
                "Status": {"status": {"_EditArg": "[52] DOWN_PL"}},
            },
        )
        key = "selected_hunter_status:DOWN_PL"
        self.assertTrue(self.evaluate(down, dict(player, **{key: True})))

    def test_state_sign_compares_the_mapped_sign_name(self):
        node = self.bind("cCheckStateSignTyoe", {"_EditArg": "[353142784] ANGRY_BEGIN"})
        context = dict(enemy_command_work_valid=True)
        self.assertIsNone(self.evaluate(node, context))
        self.assertTrue(
            self.evaluate(node, dict(context, self_state_sign="ANGRY_BEGIN"))
        )
        self.assertFalse(
            self.evaluate(node, dict(context, self_state_sign="COMBAT_BEGIN"))
        )

    def test_unreviewed_cases_and_changed_profile_are_rejected(self):
        self.assertIsNone(self.bind("cCheckSelfType", {"_EditCategory": "[0] NONE"}))
        self.assertIsNone(
            self.bind(
                "cCheckTargetStatus",
                {
                    "_EditCategory": "[2] BAD_CONDITION",
                    "BadConditions": {"condition": {"_EditArg": "[15] SCAR_DOWN"}},
                },
            )
        )
        self.assertIsNone(
            self.bind("cCheckTargetStatus", {"_EditCategory": "[7] DANGER_LEVEL"})
        )
