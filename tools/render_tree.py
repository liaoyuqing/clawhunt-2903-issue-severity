#!/usr/bin/env python
"""根据 data/severity-policy.json 的决策树生成 PNG 示意图。

用法：python tools/render_tree.py [--out assets/decision-tree.png] [--dpi 200]
字体：默认使用 C:/Windows/Fonts/simhei.ttf；其他平台可用 SEVERITY_TREE_FONT 指定字体文件。
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import policy_lib as lib  # noqa: E402

INK = "#101828"
MUTED = "#475467"
LINE = "#98A2B3"
LEVEL_COLORS = {"P0": "#B42318", "P1": "#DC6803", "P2": "#1570EF", "P3": "#475467"}
LEVEL_TINTS = {"P0": "#FEF3F2", "P1": "#FFFAEB", "P2": "#EFF8FF", "P3": "#F2F4F7"}

FONT_CANDIDATES = [
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/msyh.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]


def setup_font() -> str:
    override = os.environ.get("SEVERITY_TREE_FONT")
    candidates = [override] if override else FONT_CANDIDATES
    for path in candidates:
        if path and Path(path).exists():
            try:
                font_manager.fontManager.addfont(path)
                name = font_manager.FontProperties(fname=path).get_name()
                plt.rcParams["font.sans-serif"] = [name]
                plt.rcParams["font.family"] = "sans-serif"
                plt.rcParams["axes.unicode_minus"] = False
                return name
            except Exception:
                continue
    raise SystemExit("找不到可用的中文字体，请用 SEVERITY_TREE_FONT 指定")


def box(ax, x: float, y: float, w: float, h: float, text: str, face: str, edge: str,
        size: float = 9.5, color: str = INK, align: str = "center") -> None:
    patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                           linewidth=1.1, facecolor=face, edgecolor=edge, zorder=2)
    ax.add_patch(patch)
    if text:
        ax.text(x + w / 2, y + h / 2, text, ha=align, va="center", fontsize=size,
                color=color, linespacing=1.5, zorder=3)


def chip(ax, x: float, y: float, level: str, size: float = 9.5) -> None:
    box(ax, x, y, 0.9, 0.55, level, LEVEL_COLORS[level], LEVEL_COLORS[level], size, "white")


def arrow(ax, start, end, label: str | None = None, label_offset=(0.12, 0.1),
          size: float = 7.2, color: str = MUTED, at: float = 0.5) -> None:
    ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=10,
                                 linewidth=0.9, color=LINE, shrinkA=0, shrinkB=1, zorder=1))
    if label:
        x = start[0] + (end[0] - start[0]) * at + label_offset[0]
        y = start[1] + (end[1] - start[1]) * at + label_offset[1]
        ax.text(x, y, label, fontsize=size, color=color, ha="left", va="center", zorder=4,
                bbox={"boxstyle": "round,pad=0.18", "facecolor": "white", "edgecolor": "none"})


def draw(policy: dict, output: Path, dpi: int) -> Path:
    setup_font()
    fig, ax = plt.subplots(figsize=(12.0, 7.4))
    ax.set_xlim(0, 15)
    ax.set_ylim(0, 9.0)
    ax.axis("off")

    ax.text(0.15, 8.65, "问题分级决策树：先红线，再范围，后绕行", fontsize=15, color=INK, va="center")
    ax.text(0.15, 8.25, "判定顺序固定；红线命中即定级，不受绕行影响；Q3 的「无绕行 / 有绕行」只决定升一级还是降一级。",
            fontsize=7.6, color=MUTED, va="center")

    # 入口与 Q1
    box(ax, 0.15, 4.05, 1.45, 0.8, "问题工单\n进入定级", "#F2F4F7", LINE, 9.0)
    box(ax, 2.3, 3.85, 2.55, 1.2, "Q1 是否涉及\n数据 / 金额？", "#FFFFFF", INK, 10.0)
    arrow(ax, (1.6, 4.45), (2.3, 4.45))

    # 红线直判面板
    box(ax, 5.95, 5.4, 3.0, 2.65, "", "#FCFCFD", INK, 9.0)
    ax.text(6.1, 7.9, "红线直判：命中即定级", fontsize=9.6, color=INK, va="center")
    ax.text(6.1, 7.52, "批量指同一原因单次 ≥ 10 条记录", fontsize=7.0, color=MUTED, va="center")
    rows = [
        ("泄露 / 丢失 / 金额错账", "P0", 6.95),
        ("批量数据错误 / AI 越权", "P1", 6.38),
        ("个别数据错误（单条）", "P2", 5.81),
    ]
    for text, level, y in rows:
        ax.text(6.12, y, text, fontsize=7.6, color=INK, va="center")
        ax.text(8.8, y, level, fontsize=9.6, color=LEVEL_COLORS[level], va="center", ha="right")
    arrow(ax, (4.85, 4.9), (6.1, 5.45), "命中红线", (0.12, 0.12))

    # Q2 影响范围
    box(ax, 4.55, 2.35, 2.45, 1.15, "Q2 影响范围？\n全部 / 部分 / 单个", "#FFFFFF", INK, 9.6)
    arrow(ax, (3.45, 3.85), (4.55, 2.95), "不涉及数据 / 金额", (0.1, 0.0))

    # 三个绕行判断
    q3 = [
        ("Q3a", "全部用户", 3.35),
        ("Q3b", "部分用户", 1.95),
        ("Q3c", "单个用户 / 展示层", 0.55),
    ]
    for name, scope, y in q3:
        box(ax, 7.45, y, 2.25, 1.15, "%s 有绕行方案？\n%s" % (name, scope), "#FFFFFF", INK, 9.0)
    arrow(ax, (7.0, 3.0), (7.45, 3.9), "全部用户", (0.02, 0.14))
    arrow(ax, (7.0, 2.95), (7.45, 2.52), "部分用户", (0.02, 0.14))
    arrow(ax, (7.0, 2.75), (7.45, 1.12), "单个用户", (0.02, -0.22))

    # 叶子：同一级别可由多条路径到达
    leaves = [("P0", 4.95), ("P1", 3.75), ("P2", 2.55), ("P3", 1.35)]
    for level, y in leaves:
        chip(ax, 11.4, y, level)
    arrow(ax, (9.7, 4.28), (11.4, 5.2), "无绕行", (0.02, 0.14), at=0.25)
    arrow(ax, (9.7, 3.55), (11.4, 4.02), "有绕行", (0.02, -0.12), at=0.25)
    arrow(ax, (9.7, 2.88), (11.4, 4.02), "无绕行", (0.02, 0.14), at=0.25)
    arrow(ax, (9.7, 2.15), (11.4, 2.82), "有绕行", (0.02, -0.12), at=0.25)
    arrow(ax, (9.7, 1.48), (11.4, 2.82), "无绕行", (0.02, 0.14), at=0.25)
    arrow(ax, (9.7, 0.75), (11.4, 1.62), "有绕行", (0.02, -0.12), at=0.25)

    ax.text(12.55, 6.3, "说明", fontsize=8.6, color=INK, va="center")
    ax.text(12.55, 5.85, "· 同一级别可由多条路径到达，\n  叶子只表示最终判定。\n· 红线命中不进入 Q2 / Q3。\n· 无绕行升一级，有绕行降一级，\n  但不超过 P0、不低于 P3。",
            fontsize=7.2, color=MUTED, va="top", linespacing=1.8)
    ax.text(0.15, 0.15, "P0 致命 · P1 严重 · P2 一般 · P3 轻微 ｜ 图由 tools/render_tree.py 自动生成，判定逻辑见 data/severity-policy.json",
            fontsize=7.0, color=MUTED, va="bottom")

    fig.tight_layout(pad=0.4)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=dpi, facecolor="white")
    plt.close(fig)
    return output


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="生成问题分级决策树 PNG")
    parser.add_argument("--out", default=str(lib.REPO_ROOT / "assets" / "decision-tree.png"))
    parser.add_argument("--dpi", type=int, default=200)
    args = parser.parse_args(argv)
    path = draw(lib.load_policy(), Path(args.out), args.dpi)
    print("已生成：%s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
