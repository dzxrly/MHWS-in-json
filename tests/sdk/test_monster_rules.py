import unittest

from sdk.enemy_logic_exporter.shared.logic.monster_rules import rule_kinds


class MonsterRuleTests(unittest.TestCase):
    """Monster-specific kinds live in their monster modules, not in shared."""

    def test_kinds_are_registered_by_their_monster_modules(self):
        owners = {
            kind: handler["compile"].__module__.rsplit(".", 1)[-1]
            for kind, handler in rule_kinds().items()
        }
        self.assertEqual(
            owners,
            {},
        )
