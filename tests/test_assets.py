"""交付物测试：速查卡 PDF 单页 A4、内容完整、可重建；决策树 PNG 合法可重建。"""
from __future__ import annotations

import re
import struct
import tempfile
import unittest
from pathlib import Path

from tests.support import ASSETS_DIR, POLICY, SCENARIOS, lib

PDF_PATH = ASSETS_DIR / "quick-reference-a4.pdf"
PNG_PATH = ASSETS_DIR / "decision-tree.png"

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover - 交付环境已装 pypdf
    PdfReader = None


def pdf_pages(path: Path):
    return PdfReader(str(path)).pages


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


class QuickReferencePdfTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PdfReader is None:
            raise unittest.SkipTest("未安装 pypdf")
        if not PDF_PATH.exists():
            raise unittest.SkipTest("尚未生成速查卡 PDF")
        cls.reader = PdfReader(str(PDF_PATH))
        cls.text = normalize(cls.reader.pages[0].extract_text())

    def test_single_a4_page(self):
        self.assertEqual(len(self.reader.pages), 1)
        box = self.reader.pages[0].mediabox
        self.assertAlmostEqual(float(box.width), 595.28, delta=1.0)
        self.assertAlmostEqual(float(box.height), 841.89, delta=1.0)

    def test_contains_four_levels_and_limits(self):
        for token in ("P0", "P1", "P2", "P3", "15分钟", "30分钟", "4个工作小时", "10个工作日",
                      "4小时内恢复服务", "1个工作日", "5个工作日", "排期处理"):
            self.assertIn(token, self.text, "速查卡缺少 %s" % token)

    def test_contains_escalation_rules(self):
        for token in ("升级", "60分钟", "客户项目负责人", "运维经理", "技术负责人", "迭代负责人"):
            self.assertIn(token, self.text, "速查卡缺少 %s" % token)

    def test_contains_scenarios_and_postmortem(self):
        for scenario in ("S01", "S06", "S12"):
            self.assertIn(scenario, self.text)
        self.assertIn("复盘", self.text)

    def test_no_machine_local_paths_or_tokens(self):
        for token in ("localhost", "127.0.0.1", "E:\\", "token"):
            self.assertNotIn(token.lower(), self.text.lower())

    def test_no_person_names(self):
        self.assertEqual(lib.person_name_candidates(self.text, lib.role_titles(POLICY)), [])

    def test_can_regenerate_to_temp(self):
        try:
            import render_card
        except ImportError as exc:
            self.skipTest("无法加载 render_card：%s" % exc)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "card.pdf"
            render_card.build_card(POLICY, SCENARIOS, target)
            self.assertTrue(target.exists())
            pages = pdf_pages(target)
            self.assertEqual(len(pages), 1)
            box = pages[0].mediabox
            self.assertAlmostEqual(float(box.width), 595.28, delta=1.0)
            text = normalize(pages[0].extract_text())
            for level in ("P0", "P1", "P2", "P3"):
                self.assertIn(level, text)


class DecisionTreePngTest(unittest.TestCase):
    def test_png_header_and_size(self):
        self.assertTrue(PNG_PATH.exists(), "尚未生成决策树 PNG")
        data = PNG_PATH.read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        self.assertGreaterEqual(width, 1800)
        self.assertGreaterEqual(height, 1200)
        self.assertGreater(len(data), 15000)

    def test_can_regenerate_to_temp(self):
        try:
            import render_tree
        except ImportError as exc:
            self.skipTest("无法加载 render_tree：%s" % exc)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "tree.png"
            render_tree.draw(POLICY, target, 150)
            data = target.read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            width, height = struct.unpack(">II", data[16:24])
            self.assertGreaterEqual(width, 1200)


if __name__ == "__main__":
    unittest.main()