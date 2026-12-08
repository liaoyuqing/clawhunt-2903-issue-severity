"""12 个示例场景测试：数量分布、输入枚举、判定与路径一致、依据可追溯。"""
from __future__ import annotations

import unittest

from tests.support import POLICY, SCENARIOS, lib


def scenarios() -> list:
    return SCENARIOS["scenarios"]


class ScenarioTest(unittest.TestCase):
    def test_dataset_is_fictional(self):
        self.assertEqual(SCENARIOS["dataset"], "fictional")
        self.assertIn("虚构", SCENARIOS["note"])

    def test_count_and_unique_ids(self):
        items = scenarios()
        self.assertEqual(len(items), 12)
        ids = [item["id"] for item in items]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, ["S%02d" % index for index in range(1, 13)])

    def test_three_per_level(self):
        counts = {level: 0 for level in lib.LEVEL_IDS}
        for item in scenarios():
            counts[item["level"]] += 1
        self.assertEqual(counts, {"P0": 3, "P1": 3, "P2": 3, "P3": 3})

    def test_inputs_are_valid_axis_values(self):
        for axis in ("data_impact", "scope", "workaround"):
            allowed = set(lib.axis_values(POLICY, axis))
            for item in scenarios():
                self.assertIn(item["inputs"][axis], allowed, "%s 的 %s 非法" % (item["id"], axis))

    def test_tree_verdict_matches_declared_level(self):
        for item in scenarios():
            with self.subTest(scenario=item["id"]):
                result = lib.evaluate_tree(POLICY, item["inputs"])
                self.assertEqual(result["level"], item["level"])

    def test_documented_path_matches_tree(self):
        for item in scenarios():
            with self.subTest(scenario=item["id"]):
                result = lib.evaluate_tree(POLICY, item["inputs"])
                self.assertEqual(item["decision_path"], result["path"])

    def test_anchor_criterion_belongs_to_level(self):
        for item in scenarios():
            level = lib.level_by_id(POLICY, item["level"])
            with self.subTest(scenario=item["id"]):
                self.assertIn(item["anchor_criterion"], level["criteria"])

    def test_titles_and_descriptions_are_present(self):
        for item in scenarios():
            self.assertTrue(str(item["title"]).strip())
            self.assertTrue(str(item["description"]).strip())
            self.assertTrue(str(item["module"]).strip())

    def test_every_scenario_is_used_as_an_example(self):
        referenced = set()
        for level in POLICY["levels"]:
            referenced.update(example["scenario_id"] for example in level["examples"])
        self.assertEqual(referenced, {item["id"] for item in scenarios()})


if __name__ == "__main__":
    unittest.main()