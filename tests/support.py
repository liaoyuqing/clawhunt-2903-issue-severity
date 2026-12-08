"""测试共用：仓库路径、策略数据与文档读取。"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import policy_lib as lib  # noqa: E402

POLICY = lib.load_policy()
SCENARIOS = lib.load_scenarios()
DOCS_DIR = REPO_ROOT / "docs"
ASSETS_DIR = REPO_ROOT / "assets"


def read_docs() -> dict:
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(DOCS_DIR.glob("*.md"))}


def role_titles() -> list:
    return lib.role_titles(POLICY)