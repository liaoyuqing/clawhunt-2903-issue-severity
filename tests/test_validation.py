"""校验器测试：干净数据零发现、坏数据能报错、命令行退出码与 JSON 报告。"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import POLICY, REPO_ROOT, SCENARIOS, lib, read_docs


def run_validate(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, str(REPO_ROOT / "tools" / "validate.py"), *args],
        cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
    )


class ValidateDataTest(unittest.TestCase):
    def test_clean_data_has_no_findings(self):
        self.assertEqual(lib.validate(POLICY, SCENARIOS), [])

    def test_docs_and_coverage_have_no_findings(self):
        docs = read_docs()
        self.assertEqual(lib.check_docs(POLICY, docs), [])
        from validate import coverage_findings
        self.assertEqual(coverage_findings(POLICY, SCENARIOS, docs), [])

    def test_scenario_level_mismatch_is_detected(self):
        broken = copy.deepcopy(SCENARIOS)
        broken["scenarios"][0]["level"] = "P3"
        findings = lib.validate(POLICY, broken)
        codes = {item["code"] for item in findings}
        self.assertIn("scenario.mismatch", codes)

    def test_time_reversal_is_detected(self):
        broken = copy.deepcopy(POLICY)
        broken["levels"][3]["response"] = {"value": 1, "unit": "minute", "label": "1 分钟"}
        findings = lib.validate(broken, SCENARIOS)
        codes = {item["code"] for item in findings}
        self.assertIn("time.response.monotonic", codes)

    def test_escalation_cycle_is_detected(self):
        broken = copy.deepcopy(POLICY)
        step = broken["escalation"]["steps"][-1]
        step["to_role"] = broken["escalation"]["steps"][0]["from_role"]
        broken["roles"].append({"id": "cycle_probe", "title": "环探针", "duty": "测试", "authority": 9})
        step["from_role"] = "cycle_probe"
        findings = lib.validate(broken, SCENARIOS)
        codes = {item["code"] for item in findings}
        self.assertTrue({"escalation.cycle", "escalation.authority"} & codes)

    def test_placeholder_and_person_name_are_detected(self):
        findings = lib.check_docs(POLICY, {"probe.md": "TODO 补充", "probe2.md": "李四工程师负责处理"})
        codes = {item["code"] for item in findings}
        self.assertIn("docs.placeholder", codes)
        self.assertIn("docs.person_name", codes)


class ValidateCliTest(unittest.TestCase):
    def test_cli_passes_and_exit_code_zero(self):
        result = run_validate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("结果：通过（0 个问题）", result.stdout)
        self.assertIn("4 级 / 12 场景 / 9 升级步骤", result.stdout)

    def test_cli_json_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "report.json"
            result = run_validate("--json", str(report))
            self.assertEqual(result.returncode, 0)
            payload = json.loads(report.read_text(encoding="utf-8"))
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["findings"], [])
            self.assertEqual(payload["summary"]["levels"], 4)
            self.assertEqual(payload["summary"]["tree_combinations"], 24)

    def test_cli_fails_on_broken_scenarios(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = copy.deepcopy(SCENARIOS)
            broken["scenarios"][0]["level"] = "P3"
            path = Path(tmp) / "scenarios.json"
            path.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
            result = run_validate("--scenarios", str(path), "--no-docs")
            self.assertEqual(result.returncode, 1)
            self.assertIn("scenario.mismatch", result.stdout)


if __name__ == "__main__":
    unittest.main()