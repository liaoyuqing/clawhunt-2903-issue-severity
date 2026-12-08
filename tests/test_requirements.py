"""依赖清单测试：PDF/PNG 生成与 PDF 校验所需的三个包必须固定版本且可导入。"""
from __future__ import annotations

import importlib
import importlib.metadata
import re
import unittest

from tests.support import REPO_ROOT

REQUIRED = {
    "reportlab": "4.3.0",
    "matplotlib": "3.9.2",
    "pypdf": "6.1.1",
}


class RequirementsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lines = [
            line.strip()
            for line in (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]

    def test_pdf_and_render_dependencies_are_pinned(self):
        pins = {}
        for line in self.lines:
            self.assertRegex(line, r"^[A-Za-z0-9_.-]+==[0-9][^\s]*$", "依赖必须精确固定版本: %s" % line)
            name, version = line.split("==", 1)
            pins[name.lower()] = version
        for name, version in REQUIRED.items():
            self.assertIn(name, pins, "requirements.txt 缺少 %s" % name)
            self.assertEqual(pins[name], version)
            self.assertEqual(importlib.metadata.version(name), version, "%s 安装版本与清单不一致" % name)

    def test_render_dependencies_import(self):
        for module in REQUIRED:
            self.assertTrue(importlib.import_module(module))


if __name__ == "__main__":
    unittest.main()
