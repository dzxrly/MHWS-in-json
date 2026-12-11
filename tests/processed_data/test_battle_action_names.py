"""Check variant identity, raw names and explicit naming evidence boundaries."""

import unittest

from sdk.enemy_logic_exporter.shared.resources.reader import (
    typed,
    action_request_guid,
)
from tests.game_data import enemy_resources

TABLE = (
    "STM/GameDesign/Enemy/Em0027/00/BTable/Em0027_00_BTable_CommonAttack.user.3.json"
)


class ActionNameTests(unittest.TestCase):
    def test_obt_action_uses_instance_guid_when_base_is_empty(self):
        resources = enemy_resources()
        table = resources.read(relative=TABLE)
        action = resources.action(
            table=table,
            argument=typed(value=table["_CommandArgArray"][95])[1],
        )
        self.assertEqual(action["actionGuid"], "751b23ed-8038-4e5a-84d3-c398c0899a03")
        self.assertEqual(
            action["instanceActionGuid"], "751b23ed-8038-4e5a-84d3-c398c0899a03"
        )
        self.assertEqual(action["actionGuidBinding"], "instance_guid")
        self.assertEqual(action["actionClass"], "cDash")
        self.assertEqual(action["parameterInfo"]["_ActionGuid"], action["actionGuid"])

    def test_instance_guid_cannot_override_a_nonempty_base_guid(self):
        self.assertEqual(
            action_request_guid(
                {"_InstanceGuid": "instance", "_BaseActionGuid": "base"}
            ),
            "base",
        )
        self.assertEqual(
            action_request_guid(
                {
                    "_InstanceGuid": "instance",
                    "_BaseActionGuid": "00000000-0000-0000-0000-000000000000",
                }
            ),
            "instance",
        )

    def test_branched_parameter_is_resolved_in_declared_resource(self):
        resources = enemy_resources()
        table = resources.read(relative=TABLE)
        action = resources.action(
            table=table,
            argument=typed(value=table["_CommandArgArray"][95])[1],
        )
        self.assertEqual(
            action["parameterVariantGuid"], "1f081dfe-8f33-4487-bb17-f8d65845b039"
        )
        self.assertEqual(action["actionClass"], "cDash")
        self.assertIn("/Em0027/00/", action["parameterAsset"])
        self.assertIn("/Em0027/00/", action["declaredParameterAsset"])
        self.assertEqual(action["parameterSelection"], "branched")
