"""策略数据结构测试：四级定义、示例、时限、通知、复盘与角色。"""
from __future__ import annotations

import unittest

from tests.support import POLICY, SCENARIOS, lib


class LevelStructureTest(unittest.TestCase):
    def test_level_ids_and_order(self):
        self.assertEqual([level["id"] for level in POLICY["levels"]], ["P0", "P1", "P2", "P3"])

    def test_each_level_has_definition_and_criteria(self):
        for level in POLICY["levels"]:
            with self.subTest(level=level["id"]):
                self.assertTrue(str(level["definition"]).strip(), "缺少定义")
                self.assertGreaterEqual(len(level["criteria"]), 3, "判定清单少于 3 条")
                for criterion in level["criteria"]:
                    self.assertTrue(str(criterion).strip())
                self.assertTrue(str(level["name"]).strip())
                self.assertTrue(str(level.get("summary", "")).strip())

    def test_each_level_has_three_consistent_examples(self):
        scenario_index = {item["id"]: item for item in SCENARIOS["scenarios"]}
        for level in POLICY["levels"]:
            with self.subTest(level=level["id"]):
                examples = level["examples"]
                self.assertEqual(len(examples), 3)
                for example in examples:
                    self.assertIn(example["scenario_id"], scenario_index)
                    self.assertEqual(scenario_index[example["scenario_id"]]["level"], level["id"])
                    self.assertTrue(str(example.get("summary", "")).strip())

    def test_limits_are_declared_with_labels(self):
        for level in POLICY["levels"]:
            for field in ("response", "restore"):
                with self.subTest(level=level["id"], field=field):
                    limit = level[field]
                    self.assertGreater(lib.minutes_of(limit), 0)
                    self.assertTrue(str(limit.get("label", "")).strip(), "缺少中文时限文案")

    def test_notify_scope_and_channels(self):
        role_ids = {role["id"] for role in POLICY["roles"]}
        channel_ids = set(lib.channel_map(POLICY))
        for level in POLICY["levels"]:
            with self.subTest(level=level["id"]):
                notify = level["notify"]
                self.assertTrue(notify["roles"])
                self.assertTrue(set(notify["roles"]) <= role_ids)
                self.assertTrue(set(notify["channels"]) <= channel_ids)
                self.assertGreater(notify["within_minutes"], 0)
                self.assertLessEqual(notify["within_minutes"], lib.minutes_of(level["response"]))
                self.assertTrue(str(notify.get("note", "")).strip())

    def test_postmortem_rules(self):
        role_ids = {role["id"] for role in POLICY["roles"]}
        for level in POLICY["levels"]:
            postmortem = level["postmortem"]
            with self.subTest(level=level["id"]):
                if level["id"] in ("P0", "P1"):
                    self.assertTrue(postmortem["required"])
                    self.assertEqual(postmortem["due_business_days"], 3)
                    self.assertGreaterEqual(len(postmortem["fields"]), 4)
                    self.assertIn(postmortem["review_role"], role_ids)
                else:
                    self.assertFalse(postmortem["required"])
                    self.assertIsNone(postmortem["due_business_days"])
                    self.assertEqual(postmortem["fields"], [])

    def test_roles_are_unique_and_ranked(self):
        roles = POLICY["roles"]
        ids = [role["id"] for role in roles]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(roles), 6)
        for role in roles:
            with self.subTest(role=role["id"]):
                self.assertRegex(role["id"], r"^[a-z][a-z0-9_]*$")
                self.assertGreaterEqual(role["authority"], 1)
                self.assertTrue(str(role["title"]).strip())
                self.assertTrue(str(role.get("responsibility", "")).strip())
        self.assertIn(POLICY["owner_role"], ids)

    def test_time_values_match_standard(self):
        expected_response = {"P0": 15, "P1": 30, "P2": 240, "P3": 4800}
        expected_restore = {"P0": 240, "P1": 480, "P2": 2400, "P3": 14400}
        for level in POLICY["levels"]:
            self.assertEqual(lib.minutes_of(level["response"]), expected_response[level["id"]])
            self.assertEqual(lib.minutes_of(level["restore"]), expected_restore[level["id"]])

    def test_business_calendar(self):
        calendar = POLICY["business_calendar"]
        self.assertEqual(calendar["workdays"], [1, 2, 3, 4, 5])
        self.assertEqual(calendar["business_minutes_per_day"], 480)
        self.assertEqual(calendar["windows"], [["09:00", "12:00"], ["13:00", "18:00"]])


if __name__ == "__main__":
    unittest.main()
