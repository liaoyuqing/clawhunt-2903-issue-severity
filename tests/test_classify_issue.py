"""定级命令行测试：级别、判定路径、工作时段到期时间与升级排期。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests.support import POLICY, REPO_ROOT, lib

import classify_issue  # noqa: E402

TICKETS = json.loads((REPO_ROOT / "tools" / "sample_tickets.json").read_text(encoding="utf-8"))["tickets"]
INDEX = {ticket["id"]: ticket for ticket in TICKETS}


def classify(ticket_id: str) -> dict:
    return classify_issue.classify(POLICY, INDEX[ticket_id])


class ClassifyTest(unittest.TestCase):
    def test_p0_response_and_restore_are_calendar_based(self):
        result = classify("T-1001")
        self.assertEqual(result["level"], "P0")
        self.assertEqual(result["decision_path"], "q_data=none → q_scope=all → q_wa_all=none → P0")
        self.assertEqual(result["response"]["due_at"], "2026-12-14T09:25+08:00")
        self.assertEqual(result["restore"]["due_at"], "2026-12-14T13:10+08:00")
        self.assertEqual(result["notify"]["due_at"], "2026-12-14T09:25+08:00")
        self.assertEqual(result["postmortem"]["due_at"], "2026-12-17T13:10+08:00")
        self.assertEqual(result["postmortem"]["basis"], "restore_due_estimate")

    def test_p0_escalation_schedule(self):
        result = classify("T-1001")
        self.assertEqual([step["threshold"] for step in result["escalation"]], ["15分钟", "30分钟", "60分钟"])
        self.assertEqual([step["to_role"] for step in result["escalation"]],
                         ["ops_manager", "tech_lead", "customer_project_lead"])
        self.assertEqual([step["due_at"] for step in result["escalation"]],
                         ["2026-12-14T09:25+08:00", "2026-12-14T09:40+08:00", "2026-12-14T10:10+08:00"])

    def test_p1_crosses_weekend(self):
        result = classify("T-1003")
        self.assertEqual(result["level"], "P1")
        self.assertEqual(result["response"]["due_at"], "2026-12-11T17:10+08:00")
        self.assertEqual(result["restore"]["due_at"], "2026-12-14T16:40+08:00")
        self.assertEqual(result["postmortem"]["due_at"], "2026-12-17T16:40+08:00")
        self.assertEqual(len(result["escalation"]), 2)

    def test_p2_business_hours_and_workdays(self):
        result = classify("T-1004")
        self.assertEqual(result["level"], "P2")
        self.assertEqual(result["response"]["due_at"], "2026-12-15T15:20+08:00")
        self.assertEqual(result["restore"]["due_at"], "2026-12-22T10:20+08:00")
        self.assertIsNone(result["postmortem"]["due_at"])
        self.assertFalse(result["postmortem"]["required"])

    def test_p3_long_windows(self):
        result = classify("T-1005")
        self.assertEqual(result["level"], "P3")
        self.assertEqual(result["response"]["due_at"], "2026-12-30T11:00+08:00")
        self.assertEqual(result["restore"]["due_at"], "2027-01-27T11:00+08:00")
        self.assertIsNone(result["postmortem"]["due_at"])

    def test_resolved_at_changes_postmortem_basis(self):
        ticket = dict(INDEX["T-1001"], resolved_at="2026-12-14T11:00:00+08:00")
        result = classify_issue.classify(POLICY, ticket)
        self.assertEqual(result["postmortem"]["basis"], "resolved_at")
        self.assertEqual(result["postmortem"]["due_at"], "2026-12-17T11:00+08:00")

    def test_notify_roles_and_channels_are_titles(self):
        result = classify("T-1001")
        self.assertIn("客户项目负责人", result["notify"]["roles"])
        self.assertIn("电话", result["notify"]["channels"])


class ClassifyCliTest(unittest.TestCase):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "classify_issue.py"), *args],
            cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
        )

    def test_ticket_json_output(self):
        result = self.run_cli("--ticket", "tools/sample_tickets.json", "--id", "T-1001")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["level"], "P0")
        self.assertEqual(payload["response"]["due_at"], "2026-12-14T09:25+08:00")
        self.assertEqual(len(payload["escalation"]), 3)

    def test_direct_arguments(self):
        result = self.run_cli("--scope", "partial", "--workaround", "available",
                              "--data-impact", "none", "--reported-at", "2026-12-15T10:20:00")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["level"], "P2")
        self.assertEqual(payload["ticket_id"], "CLI")

    def test_missing_arguments_fail(self):
        result = self.run_cli("--scope", "all")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("缺少参数", result.stderr)


if __name__ == "__main__":
    unittest.main()