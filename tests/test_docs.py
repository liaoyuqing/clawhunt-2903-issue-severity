"""文档测试：覆盖率、措辞、无占位词、无人名、与数据一致。"""
from __future__ import annotations

import unittest

from tests.support import DOCS_DIR, POLICY, SCENARIOS, lib, read_docs

REQUIRED = ("severity-standard.md", "decision-tree.md", "quick-reference-card.md")


class DocsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = read_docs()
        cls.joined = "\n".join(cls.docs.values())

    def test_required_documents_exist(self):
        for name in REQUIRED:
            self.assertIn(name, self.docs)
            self.assertGreater(len(self.docs[name]), 500, "%s 内容过短" % name)

    def test_no_placeholders_or_person_names(self):
        findings = lib.check_docs(POLICY, self.docs)
        self.assertEqual(findings, [], findings)

    def test_no_machine_local_paths(self):
        for name, text in self.docs.items():
            lowered = text.lower()
            for token in ("localhost", "127.0.0.1", "e:\\", "c:\\", "http://"):
                self.assertNotIn(token, lowered, "%s 含本机路径或地址 %s" % (name, token))

    def test_levels_are_covered(self):
        for level in POLICY["levels"]:
            self.assertIn(level["id"], self.joined)
            self.assertIn(lib.limit_label(level["response"]), self.joined)
            self.assertIn(lib.limit_label(level["restore"]), self.joined)

    def test_scenarios_are_covered(self):
        for item in SCENARIOS["scenarios"]:
            self.assertIn(item["id"], self.joined)

    def test_roles_and_escalation_are_covered(self):
        for title in lib.role_titles(POLICY):
            self.assertIn(title, self.joined)
        self.assertIn("60 分钟", self.joined)
        self.assertIn("客户项目负责人", self.joined)

    def test_standard_contains_required_chapters(self):
        standard = self.docs["severity-standard.md"]
        for token in ("MSMP-OPS-SEV-001", "通知", "复盘", "升级", "决策树", "计时"):
            self.assertIn(token, standard, "标准文档缺少章节词 %s" % token)

    def test_assets_are_referenced(self):
        self.assertIn("quick-reference-a4.pdf", self.joined)
        self.assertIn("decision-tree.png", self.joined)

    def test_validate_covers_docs(self):
        from validate import coverage_findings
        self.assertEqual(coverage_findings(POLICY, SCENARIOS, self.docs), [])


if __name__ == "__main__":
    unittest.main()