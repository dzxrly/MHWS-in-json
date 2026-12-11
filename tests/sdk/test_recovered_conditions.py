"""Boundary regressions for reviewed count, terrain and state predicates."""

import unittest
from unittest.mock import patch

from sdk.enemy_logic_exporter.shared.logic.common_conditions import recover_condition
from sdk.enemy_logic_exporter.shared.logic.expressions import evaluate_expression
from sdk.enemy_logic_exporter.shared.logic.predicates import RuleRegistry
from sdk.enemy_logic_exporter.shared.logic.field_checks import (
    verify_recovered_conditions,
)


class RecoveredConditionTests(unittest.TestCase):
    def bind(self, command, argument=None, resources=None, enemy="EM0002_00_0"):
        return recover_condition(
            dict(commandType=command, argument=argument or {}), enemy, resources
        )

    def truth(self, node, **state):
        context = dict(
            enemy_command_work_valid=True,
            self_target_context_valid=True,
            self_extend_valid=True,
            **state,
        )
        return evaluate_expression(
            node["expression"], RuleRegistry.load(), context
        ).truth

    def test_reward_rank_is_separate_from_quest_and_legendary_rank(self):
        node = self.bind(
            "app.btable.EmCommonCommand.cCheckSelfType",
            {
                "_EditCategory": "[7] REWARD_RANK",
                "RewardRank": {"arg": {"_EditArg": "[10] REWARD_RANK_10"}},
            },
        )
        self.assertIsNone(
            self.truth(node, environment_current_rank=10, self_basic_legendary_id=10)
        )
        self.assertTrue(self.truth(node, self_effective_reward_rank=10))
        self.assertFalse(self.truth(node, self_effective_reward_rank=1))

    def test_depletion_readiness_is_not_active_or_tired(self):
        node = self.bind("app.btable.EmCommonCommand.cCheckDepletionReadyEnd")
        key = "context:Conditions.Depletion._IsReadyEndFrag"
        self.assertIsNone(self.truth(node, tired=True))
        self.assertTrue(self.truth(node, **{key: True, "tired": False}))
        self.assertFalse(self.truth(node, **{key: False, "tired": True}))
        state = dict(enemy_command_work_valid=False)
        self.assertFalse(
            evaluate_expression(node["expression"], RuleRegistry.load(), state).truth
        )

    def test_removed_monster_hooks_do_not_infer_retail_conditions(self):
        for command in (
            "app.btable.Em0022_00BTableCommand.cCheckEm1023Count",
            "app.btable.Em0022_00BTableCommand.cCheckServantCount",
            "app.btable.Em0162_00BTableCommand.cCheckDestWall",
            "app.btable.Em0162_00BTableCommand.cCheckDestShutterGimmick",
            "app.btable.Em0046_00BTableCommand.cCheckSwimHunterNum",
            "app.btable.Em0046_00BTableCommand.cCheckHunterInWater",
            "app.btable.Em0046_00BTableCommand.cIsStroyQuest",
            "app.btable.Em0150_00BTableCommand.cCheckModeChange",
            "app.Em0160_00BTableCommand.cCheckChangeMode",
            "app.Em0156_00BTableCommand.cCheckTransRailgunChargeMax",
            "app.btable.Em0159_00BTableCommand.cCheckEnterBlazingMode",
            "app.btable.Em0071_00BTableCommand.cCheckStateChange",
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.bind(command=command, enemy="EM0152_00_0"))

    def test_obt_enchant_checks_bind_left_right_and_both(self):
        keys = (
            "extend:app.cEm0152_00Extend.<EnchantTypeArmLeft>k__BackingField",
            "extend:app.cEm0152_00Extend.<EnchantTypeArmRight>k__BackingField",
        )
        for part, left, right, expected in [
            ("ARM_LEFT", 2, 0, True),
            ("ARM_RIGHT", 2, 0, False),
            ("ARM_BOTH", 2, 0, False),
            ("ARM_BOTH", 2, 2, True),
        ]:
            node = self.bind(
                command="app.btable.Em0152_00BTableCommand.cCheckEnchantType",
                enemy="EM0152_00_0",
                argument={"_EditEnchantPartType": part, "_EditEnchantType": "SOIL"},
            )
            self.assertEqual(set(node["inputEnums"]), set(keys))
            self.assertIs(self.truth(node, **dict(zip(keys, (left, right)))), expected)
            self.assertIsNone(self.truth(node))

    def test_native_verifier_rejects_method_relocation_changed_bytes_and_fields(self):
        document = dict(
            evidence={
                "sample": [
                    dict(type="T", method="execute", address="0x100", end="0x103")
                ]
            },
            nativeProofs={
                "sample": [dict(address="0x100", end="0x103", bytes="b001c3")]
            },
            fieldChecks=[
                dict(type="T", field="Flag", fieldType="System.Boolean", offset="0x10")
            ],
        )

        class Metadata:
            address = "100"
            offset = "0x10"

            def get(self, name):
                return dict(methods={"execute": dict(function=self.address)})

            def fields(self, name):
                return {
                    "Flag": dict(type="System.Boolean", offset_from_base=self.offset)
                }

        class Binary:
            body = bytes.fromhex("b001c3")

            def read(self, address, length):
                return self.body

        metadata, binary = Metadata(), Binary()
        with patch(
            "sdk.enemy_logic_exporter.shared.logic.field_checks._recovered_document",
            return_value=document,
        ):
            verify_recovered_conditions(binary, metadata)
            metadata.address = "200"
            with self.assertRaisesRegex(ValueError, "方法身份"):
                verify_recovered_conditions(binary, metadata)
            metadata.address = "100"
            binary.body = bytes.fromhex("b000c3")
            with self.assertRaisesRegex(ValueError, "原生字节"):
                verify_recovered_conditions(binary, metadata)
            binary.body = bytes.fromhex("b001c3")
            metadata.offset = "0x11"
            with self.assertRaisesRegex(ValueError, "字段布局"):
                verify_recovered_conditions(binary, metadata)


if __name__ == "__main__":
    unittest.main()
