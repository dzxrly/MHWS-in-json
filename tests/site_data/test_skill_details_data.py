"""The skill page data shows the same values as SkillDetails.xlsx."""

import json
import unittest
from unittest.mock import patch

from config import NATIVES_DIR
from src.processed_data.skill_details.exporter import build_sheets, load_links
from src.shared.source.repository import SourceRepository
from src.site_data import DEFAULT_DIR
from src.site_data.skill_details import OUTPUT_NAME, build_site_data, display
from tests.game_data import game_text


class SkillWebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repository = SourceRepository(natives_dir=NATIVES_DIR)
        cls.text_source = game_text()
        cls.links = load_links()
        cls.data = json.loads(s=(DEFAULT_DIR / "zh-hans" / OUTPUT_NAME).read_bytes())
        cls.sheets = build_sheets(
            repository=cls.repository,
            text_source=cls.text_source,
            links=cls.links,
        )
        cls.skills = {s["id"]: s for s in cls.data["skills"]}

    def test_values_match_the_workbook(self):
        site = {
            (skill["id"], effect["name"], level, value["text"])
            for skill in self.data["skills"]
            for effect in skill["effects"]
            for row in effect["rows"]
            for level, value in row["values"].items()
        }
        workbook = {
            (
                r["技能ID"],
                r["效果"],
                r["技能等级"].removeprefix("Lv."),
                display(r["数值"]),
            )
            for r in self.sheets["技能效果"]
        }
        self.assertEqual(site, workbook)

    def test_every_skill_is_listed_with_its_category(self):
        self.assertEqual(len(self.skills), 301)
        with_effects = {r["技能ID"] for r in self.sheets["技能效果"]}
        self.assertEqual(
            {s["id"] for s in self.data["skills"] if s["effects"]}, with_effects
        )
        self.assertEqual(self.skills["HunterSkill_000"]["name"], "攻击")
        self.assertEqual(self.skills["HunterSkill_000"]["category"], "武器技能")
        self.assertEqual(
            self.skills["HunterSkill_000"]["levelColumns"], [1, 2, 3, 4, 5]
        )

    def test_empty_internal_skills_link_to_the_code_mapping(self):
        skill = self.skills["HunterSkill_061"]
        self.assertEqual(
            first=skill["name"],
            second=skill["id"],
        )
        self.assertEqual(
            first=skill["ja"],
            second=skill["id"],
        )
        self.assertEqual(
            skill["mappedSkill"],
            {"id": "HunterSkill_171", "name": self.skills["HunterSkill_171"]["name"]},
        )
        self.assertIn(skill["name"], self.skills["HunterSkill_171"]["openSkills"])
        self.assertEqual(
            first=self.skills["HunterSkill_171"]["explain"],
            second="",
        )
        remap = {row["skill"]: row["group"] for row in self.links["remap"]}
        for internal in self.skills.values():
            self.assertFalse(internal["name"].startswith("SkillCommon_"))
            if "mappedSkill" in internal:
                self.assertIn(internal["mappedSkill"]["id"], self.skills)
                self.assertEqual(internal["mappedSkill"]["id"], remap[internal["id"]])

    def test_named_internal_skills_keep_their_own_content(self):
        # A future named internal skill must not be hidden by the remap alone.
        skill_id = "HunterSkill_061"
        overview = [dict(r) for r in self.sheets["技能"]]
        for row in overview:
            if row["技能ID"] == skill_id:
                row["简体中文名称"] = "已命名的启用技能"
                row["技能说明"] = "有实际说明"
        with patch(
            "src.site_data.skill_details.build_sheets", return_value={"技能": overview}
        ):
            data = build_site_data(
                repository=self.repository,
                text_source=self.text_source,
                links=self.links,
            )
        skill = next(s for s in data["skills"] if s["id"] == skill_id)
        self.assertEqual(skill["name"], "已命名的启用技能")
        self.assertEqual(skill["mappedSkill"]["id"], "HunterSkill_171")

    def test_resource_open_skill_is_not_a_confirmed_code_mapping(self):
        skill = self.skills["HunterSkill_093"]
        self.assertEqual(skill["name"], "HunterSkill_093")
        self.assertNotIn("mappedSkill", skill)
        self.assertEqual(
            skill["resourceOpenSkills"],
            [
                {
                    "id": "HunterSkill_219",
                    "name": self.skills["HunterSkill_219"]["name"],
                    "level": 3,
                }
            ],
        )
        self.assertNotIn("resourceOpenSkills", self.skills["HunterSkill_007"])
        for entry in self.skills.values():
            for reference in entry.get("resourceOpenSkills", []):
                self.assertNotEqual(reference["id"], entry["id"])

    def test_unlisted_probe_is_labeled_in_all_four_languages(self):
        for locale in ("zh-hans", "en", "ja", "zh-hant"):
            with self.subTest(locale=locale):
                data = json.loads(s=(DEFAULT_DIR / locale / OUTPUT_NAME).read_bytes())
                skill = next(s for s in data["skills"] if s["id"] == "HunterSkill_259")
                self.assertEqual(skill["name"], skill["id"])
                self.assertTrue(skill["probedLevels"])
                self.assertIn("1", skill["probeNote"])
                self.assertEqual(skill["levelColumns"], [1, 2, 3, 4, 5])
                effect = next(
                    e
                    for e in skill["effects"]
                    if e["name"] == "getSkillCounterAttackReinforce_ActiveTime"
                )
                self.assertEqual(
                    [
                        effect["rows"][0]["values"][str(lv)]["text"]
                        for lv in range(1, 6)
                    ],
                    ["0", "30", "0", "35", "0"],
                )

    def test_rows_read_across_levels(self):
        # 连击: one row per weapon group and hit count, Lv.1 to Lv.5 side by side.
        (effect,) = [
            e
            for e in self.skills["HunterSkill_114"]["effects"]
            if e["name"] == "基础攻击力加算"
        ]
        rows = {(r["applies"], r["situation"]): r["values"] for r in effect["rows"]}
        below = rows["", "连续命中不足 5 次"]
        self.assertEqual(
            first=[below[level]["text"] for level in ("1", "2", "3", "4", "5")],
            second=["5"] * 5,
        )
        self.assertEqual(effect["meaning"]["单位"], "点")

    def test_wound_recovery_has_every_break_count_for_both_set_bonuses(self):
        effect = next(
            effect
            for effect in self.skills["HunterSkill_184"]["effects"]
            if effect["name"] == "体力回复量"
        )
        self.assertEqual(
            first=[
                (
                    row["situation"],
                    row["values"]["2"]["text"],
                    row["values"]["4"]["text"],
                )
                for row in effect["rows"]
            ],
            second=[
                ("本次破坏 1 处伤口", "25", "50"),
                ("本次破坏 2 处伤口", "40", "65"),
                ("本次破坏 3 处伤口", "55", "80"),
                ("本次破坏 4 处伤口", "70", "95"),
                ("本次破坏 5 处及以上伤口", "85", "110"),
            ],
        )
