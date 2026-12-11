"""Combat values in the quest JSON read by the website."""

import json
import unittest

from src.site_data import DEFAULT_DIR
from src.site_data.missions import quest_file_name


class MissionRateTests(unittest.TestCase):
    def quest(self, quest_id):
        path = DEFAULT_DIR / "zh-hans" / quest_file_name(quest_id=quest_id)
        return json.loads(s=path.read_bytes())

    def test_party_health_and_reward_ranks(self):
        for mission, rank, values in (
            ("001030", 1, [1600, 2560, 3200, 3841]),
            ("810000", 12, [44394, 82573, 104770, 126523]),
            ("810001", 15, [50721, 94342, 119702, 144555]),
        ):
            with self.subTest(mission=mission):
                quest = self.quest(quest_id="MISSION_" + mission)
                combat = quest["targets"][0]["combat"]
                self.assertEqual(combat["factors"]["rewardRank"], rank)
                self.assertFalse(combat["factors"]["hard"])
                self.assertEqual(
                    first=combat["speedBounds"],
                    second=[0.01, 2.0],
                )
                self.assertEqual(
                    [party["health"] for party in combat["parties"]],
                    [[{"hp": hp, "probability": 100}] for hp in values],
                )

    def test_master_state_parameters_parts_and_icons(self):
        for mission, icon, normal, angry, tired, parts, stage in (
            ("810000", 217, 4.7, 5.64, 0.9, 36.995, "云居遗迹群"),
            ("810001", 207, 6.25, 6.875, 1.0, 31.255, "涌油谷"),
        ):
            quest = self.quest(quest_id="MISSION_" + mission)
            target = quest["targets"][0]
            party = target["combat"]["parties"][3]
            self.assertEqual(target["icon"], icon)
            self.assertEqual(
                (quest["rankKey"], quest["rank"], quest["stage"]),
                ("master", "大师等级", stage),
            )
            self.assertEqual(party["states"]["normal"]["physical"], [normal])
            self.assertEqual(party["states"]["angry"]["element"], [angry])
            self.assertEqual(party["states"]["tired"]["speed"], tired)
            self.assertEqual(party["parts"], parts)
        self.assertEqual(
            self.quest(quest_id="MISSION_001030")["targets"][0]["icon"], 161
        )
