"""决策树测试：结构完整、24 种组合全判定、红线优先、路径文本。"""
from __future__ import annotations

import itertools
import unittest

from tests.support import POLICY, lib

AXES = ("data_impact", "scope", "workaround")
VALUES = {axis: lib.axis_values(POLICY, axis) for axis in AXES}


def evaluate(data_impact: str, scope: str, workaround: str) -> str:
    result = lib.evaluate_tree(POLICY, {"data_impact": data_impact, "scope": scope, "workaround": workaround})
    return result["level"]


class DecisionTreeStructureTest(unittest.TestCase):
    def test_entry_and_unique_node_ids(self):
        nodes = POLICY["decision_tree"]["nodes"]
        ids = [node["id"] for node in nodes]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn(POLICY["decision_tree"]["entry"], ids)

    def test_question_branches_cover_axis_values(self):
        for node in POLICY["decision_tree"]["nodes"]:
            if node["kind"] != "question":
                continue
            with self.subTest(node=node["id"]):
                self.assertEqual({branch["when"] for branch in node["branches"]}, set(VALUES[node["axis"]]))

    def test_branch_targets_exist(self):
        ids = {node["id"] for node in POLICY["decision_tree"]["nodes"]}
        for node in POLICY["decision_tree"]["nodes"]:
            for branch in node.get("branches", []):
                self.assertIn(branch["next"], ids)

    def test_axis_values(self):
        self.assertEqual(VALUES["data_impact"], ["breach_or_money", "batch_or_ai", "single_record", "none"])
        self.assertEqual(VALUES["scope"], ["all", "partial", "single"])
        self.assertEqual(VALUES["workaround"], ["none", "available"])

    def test_all_24_combinations_are_decidable(self):
        levels = set()
        for combo in itertools.product(*(VALUES[axis] for axis in AXES)):
            result = lib.evaluate_tree(POLICY, dict(zip(AXES, combo)))
            self.assertIn(result["level"], lib.LEVEL_IDS)
            levels.add(result["level"])
        self.assertEqual(levels, set(lib.LEVEL_IDS))

    def test_red_line_branches_ignore_scope_and_workaround(self):
        expected = {"breach_or_money": "P0", "batch_or_ai": "P1", "single_record": "P2"}
        for data_impact, level in expected.items():
            for scope, workaround in itertools.product(VALUES["scope"], VALUES["workaround"]):
                with self.subTest(data_impact=data_impact, scope=scope, workaround=workaround):
                    self.assertEqual(evaluate(data_impact, scope, workaround), level)

    def test_non_red_line_matrix(self):
        cases = {
            ("all", "none"): "P0",
            ("all", "available"): "P1",
            ("partial", "none"): "P1",
            ("partial", "available"): "P2",
            ("single", "none"): "P2",
            ("single", "available"): "P3",
        }
        for (scope, workaround), level in cases.items():
            with self.subTest(scope=scope, workaround=workaround):
                self.assertEqual(evaluate("none", scope, workaround), level)

    def test_path_text_format(self):
        result = lib.evaluate_tree(POLICY, {"data_impact": "none", "scope": "all", "workaround": "none"})
        self.assertEqual(result["path"], "q_data=none → q_scope=all → q_wa_all=none → P0")
        result = lib.evaluate_tree(POLICY, {"data_impact": "breach_or_money", "scope": "single", "workaround": "available"})
        self.assertEqual(result["path"], "q_data=breach_or_money → P0")
        self.assertEqual([step["node"] for step in result["steps"]], ["q_data", "leaf_p0"])

    def test_missing_or_unknown_inputs_raise(self):
        with self.assertRaises(lib.PolicyError) as ctx:
            lib.walk_tree(POLICY, {"scope": "all", "workaround": "none"})
        self.assertEqual(ctx.exception.code, "tree.input")
        with self.assertRaises(lib.PolicyError) as ctx:
            lib.walk_tree(POLICY, {"data_impact": "unknown", "scope": "all", "workaround": "none"})
        self.assertEqual(ctx.exception.code, "tree.branch")


if __name__ == "__main__":
    unittest.main()