"""升级矩阵测试：阈值递增、权限递增、链路连续、无环与 P0 客户升级。"""
from __future__ import annotations

import unittest

from tests.support import POLICY, lib


def steps() -> list:
    return POLICY["escalation"]["steps"]


def authority() -> dict:
    return {role["id"]: role["authority"] for role in POLICY["roles"]}


def role_ids() -> set:
    return set(authority())


class EscalationStructureTest(unittest.TestCase):
    def test_every_level_has_escalation_steps(self):
        levels = {step["level"] for step in steps()}
        self.assertEqual(levels, {"P0", "P1", "P2", "P3"})

    def test_step_numbers_are_contiguous(self):
        for level in ("P0", "P1", "P2", "P3"):
            numbers = [step["step"] for step in steps() if step["level"] == level]
            self.assertEqual(numbers, list(range(1, len(numbers) + 1)))

    def test_triggers_and_actions_are_declared(self):
        for step in steps():
            with self.subTest(step=step["id"]):
                self.assertIn(step["trigger"], ("unacknowledged", "unresolved", "unassessed", "unscheduled"))
                self.assertTrue(str(step["action"]).strip())
                self.assertIn(step["from_role"], role_ids())
                self.assertIn(step["to_role"], role_ids())
                self.assertGreater(lib.minutes_of(step["threshold"]), 0)
                self.assertTrue(set(step["notify"]) <= set(lib.channel_map(POLICY)))

    def test_each_level_has_unacknowledged_step(self):
        for level in ("P0", "P1", "P2", "P3"):
            triggers = [step["trigger"] for step in steps() if step["level"] == level]
            self.assertTrue({"unacknowledged", "unassessed"} & set(triggers), "%s 缺少超时未响应升级" % level)

    def test_thresholds_increase_within_level(self):
        for level in ("P0", "P1", "P2", "P3"):
            values = [lib.minutes_of(step["threshold"]) for step in steps() if step["level"] == level]
            self.assertEqual(values, sorted(values))
            self.assertEqual(len(values), len(set(values)))

    def test_authority_strictly_increases(self):
        ranks = authority()
        for step in steps():
            with self.subTest(step=step["id"]):
                self.assertGreater(ranks[step["to_role"]], ranks[step["from_role"]])

    def test_chain_is_continuous(self):
        for level in ("P0", "P1", "P2", "P3"):
            level_steps = [step for step in steps() if step["level"] == level]
            for previous, current in zip(level_steps, level_steps[1:]):
                self.assertEqual(previous["to_role"], current["from_role"])

    def test_escalation_graph_is_acyclic(self):
        graph = {}
        for step in steps():
            graph.setdefault(step["from_role"], set()).add(step["to_role"])
        visiting = set()
        visited = set()

        def visit(node):
            if node in visiting:
                return False
            if node in visited:
                return True
            visiting.add(node)
            for nxt in graph.get(node, ()):
                if not visit(nxt):
                    return False
            visiting.discard(node)
            visited.add(node)
            return True

        for node in list(graph):
            self.assertTrue(visit(node), "升级路径存在环：%s" % node)

    def test_p0_unresolved_escalates_to_customer_lead_within_one_hour(self):
        hits = [step for step in steps()
                if step["level"] == "P0" and step["trigger"] == "unresolved"
                and step["to_role"] == "customer_project_lead"
                and lib.minutes_of(step["threshold"]) == 60]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["threshold"]["unit"], "minute")

    def test_p0_unacknowledged_chain(self):
        p0 = [step for step in steps() if step["level"] == "P0" and step["trigger"] == "unacknowledged"]
        self.assertEqual([step["to_role"] for step in p0], ["ops_manager", "tech_lead"])
        self.assertEqual([lib.minutes_of(step["threshold"]) for step in p0], [15, 30])


if __name__ == "__main__":
    unittest.main()