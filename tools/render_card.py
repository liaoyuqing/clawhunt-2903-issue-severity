#!/usr/bin/env python
"""从策略数据生成 A4 单页《问题分级速查卡》PDF。

用法：python tools/render_card.py [--out assets/quick-reference-a4.pdf]
字体：优先使用 Windows 的微软雅黑/黑体；其他平台可用环境变量
      SEVERITY_CARD_FONT 与 SEVERITY_CARD_FONT_BOLD 指定 TTF/TTC 字体文件。
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).resolve().parent))
import policy_lib as lib  # noqa: E402

PAGE_W, PAGE_H = A4
MARGIN = 34.0
CONTENT_W = PAGE_W - 2 * MARGIN

TABLE_FONT = 7.8
TABLE_LEADING = 10.6
TABLE_PAD = 5.2
BODY_FONT = 8.2
BODY_LEADING = 12.2

INK = HexColor("#101828")
MUTED = HexColor("#475467")
LINE = HexColor("#D0D5DD")
HEAD_BG = HexColor("#101828")
ZEBRA = HexColor("#F9FAFB")
LEVEL_COLORS = {
    "P0": HexColor("#B42318"),
    "P1": HexColor("#DC6803"),
    "P2": HexColor("#1570EF"),
    "P3": HexColor("#475467"),
}
LEVEL_TINTS = {
    "P0": HexColor("#FEF3F2"),
    "P1": HexColor("#FFFAEB"),
    "P2": HexColor("#EFF8FF"),
    "P3": HexColor("#F2F4F7"),
}

# 这些标点不放在行首：断行时把上一行末字一起带下来
NO_LINE_START = set("、，。；：！？）】」』%")

FONT_CANDIDATES = [
    ("MicrosoftYaHei", "C:/Windows/Fonts/msyh.ttc", 0),
    ("MicrosoftYaHei", "C:/Windows/Fonts/msyh.ttf", None),
    ("SimHei", "C:/Windows/Fonts/simhei.ttf", None),
    ("NotoSansCJK", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ("NotoSansCJK", "/System/Library/Fonts/PingFang.ttc", 0),
]
BOLD_CANDIDATES = [
    ("MicrosoftYaHei-Bold", "C:/Windows/Fonts/msyhbd.ttc", 0),
    ("MicrosoftYaHei-Bold", "C:/Windows/Fonts/msyhbd.ttf", None),
    ("SimHei", "C:/Windows/Fonts/simhei.ttf", None),
    ("NotoSansCJK-Bold", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
    ("NotoSansCJK-Bold", "/System/Library/Fonts/PingFang.ttc", 0),
]


def register_font(candidates, env_key: str) -> str:
    override = os.environ.get(env_key)
    if override:
        path = Path(override)
        if not path.exists():
            raise SystemExit("%s 指向的字体不存在：%s" % (env_key, path))
        name = "CardFont-" + env_key
        kwargs = {"subfontIndex": 0} if path.suffix.lower() == ".ttc" else {}
        pdfmetrics.registerFont(TTFont(name, str(path), **kwargs))
        return name
    for name, file_path, index in candidates:
        if not Path(file_path).exists():
            continue
        try:
            if index is None:
                pdfmetrics.registerFont(TTFont(name, file_path))
            else:
                pdfmetrics.registerFont(TTFont(name, file_path, subfontIndex=index))
        except Exception:
            continue
        return name
    raise SystemExit("找不到中文字体，请用 %s 指定 TTF/TTC 字体文件" % env_key)


def text_width(text: str, font: str, size: float) -> float:
    return pdfmetrics.stringWidth(text, font, size)


def wrap(text: str, font: str, size: float, width: float) -> list:
    """按可用宽度换行：ASCII 连续串（AI、10%、URL）不拆开，CJK 逐字可断。"""
    tokens = []
    buffer = ""
    for char in text:
        if char.isascii() and not char.isspace():
            buffer += char
            continue
        if buffer:
            tokens.append(buffer)
            buffer = ""
        tokens.append(char)
    if buffer:
        tokens.append(buffer)

    lines = []
    current = ""
    for token in tokens:
        if token == "\n":
            lines.append(current)
            current = ""
            continue
        if text_width(token, font, size) > width:
            # 超长 ASCII 串只能按字符硬断
            for char in token:
                trial = current + char
                if current and text_width(trial, font, size) > width:
                    lines.append(current)
                    current = char
                else:
                    current = trial
            continue
        trial = current + token
        if current and text_width(trial, font, size) > width:
            if token in NO_LINE_START and len(current) > 1:
                carry = current[-1]
                lines.append(current[:-1])
                current = carry + token
            else:
                lines.append(current)
                current = token
        else:
            current = trial
    if current:
        lines.append(current)
    return lines or [""]


def draw_paragraph(c, x: float, y_top: float, width: float, text: str, font: str,
                   size: float, leading: float, color=INK) -> float:
    for line in wrap(text, font, size, width):
        c.setFillColor(color)
        c.drawString(x, y_top - size, line)
        y_top -= leading
    return y_top


class Card:
    def __init__(self, output: Path, font: str, bold: str) -> None:
        self.c = canvas.Canvas(str(output), pagesize=A4)
        self.c.setTitle("会员空间平台问题分级速查卡（P0–P3）")
        self.c.setAuthor("会员空间平台运维组")
        self.c.setSubject("问题分级标准 A4 单页速查卡")
        self.c.setKeywords("P0 P1 P2 P3 问题分级 响应时限 升级矩阵")
        self.font = font
        self.bold = bold
        self.y = PAGE_H

    def band(self) -> None:
        c = self.c
        c.setFillColor(HEAD_BG)
        c.rect(0, PAGE_H - 66, PAGE_W, 66, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont(self.bold, 16.5)
        c.drawString(MARGIN, PAGE_H - 37, "会员空间平台问题分级速查卡（P0–P3）")
        c.setFont(self.font, 7.4)
        c.setFillColor(HexColor("#D0D5DD"))
        c.drawRightString(PAGE_W - MARGIN, PAGE_H - 36, "MSMP-OPS-SEV-001 ｜ v1.0.0 ｜ 生效 2026-12-15")
        c.drawString(MARGIN, PAGE_H - 54, "四级定义 · 响应与恢复时限 · 通知范围 · 复盘要求 · 自动升级规则，一页看完")

    def section(self, title: str, y: float) -> float:
        c = self.c
        c.setFillColor(INK)
        c.rect(MARGIN, y - 9.5, 3, 10.5, stroke=0, fill=1)
        c.setFont(self.bold, 10.5)
        c.drawString(MARGIN + 8, y - 8.5, title)
        c.setStrokeColor(LINE)
        c.setLineWidth(0.6)
        c.line(MARGIN, y - 15, PAGE_W - MARGIN, y - 15)
        return y - 27

    def table(self, x: float, y_top: float, widths: list, header: list, rows: list,
              font_size: float = TABLE_FONT, header_size: float = TABLE_FONT,
              leading: float = TABLE_LEADING, pad: float = TABLE_PAD,
              row_colors=None, first_col_color: bool = False) -> float:
        c = self.c
        c.setFillColor(HexColor("#EAECF0"))
        c.rect(x, y_top - header_size - 2 * pad, sum(widths), header_size + 2 * pad, stroke=0, fill=1)
        c.setFillColor(INK)
        c.setFont(self.bold, header_size)
        cx = x
        for width, label in zip(widths, header):
            c.drawString(cx + pad, y_top - header_size - pad + 1.5, label)
            cx += width
        y = y_top - header_size - 2 * pad
        for row_index, row in enumerate(rows):
            cell_lines = [wrap(str(cell), self.font, font_size, width - 2 * pad)
                          for cell, width in zip(row, widths)]
            height = max(len(lines) for lines in cell_lines) * leading + 2 * pad
            if row_colors:
                c.setFillColor(row_colors[row_index])
                c.rect(x, y - height, sum(widths), height, stroke=0, fill=1)
            elif row_index % 2 == 1:
                c.setFillColor(ZEBRA)
                c.rect(x, y - height, sum(widths), height, stroke=0, fill=1)
            if first_col_color:
                c.setFillColor(LEVEL_COLORS[rows[row_index][0].split(" ")[0]])
                c.rect(x, y - height, 2.8, height, stroke=0, fill=1)
            cx = x
            for cell_index, (lines, width) in enumerate(zip(cell_lines, widths)):
                c.setFillColor(INK)
                c.setFont(self.bold if cell_index == 0 else self.font, font_size)
                ty = y - pad
                for line in lines:
                    c.drawString(cx + pad, ty - font_size, line)
                    ty -= leading
                cx += width
            c.setStrokeColor(LINE)
            c.setLineWidth(0.4)
            c.line(x, y - height, x + sum(widths), y - height)
            y -= height
        c.setStrokeColor(LINE)
        c.setLineWidth(0.6)
        c.rect(x, y, sum(widths), y_top - y, stroke=1, fill=0)
        cx = x
        for width in widths[:-1]:
            cx += width
            c.line(cx, y, cx, y_top)
        return y

    def finish(self) -> None:
        c = self.c
        c.setStrokeColor(LINE)
        c.setLineWidth(0.6)
        c.line(MARGIN, 40, PAGE_W - MARGIN, 40)
        c.setFont(self.font, 6.6)
        c.setFillColor(MUTED)
        c.drawString(MARGIN, 30, "只写角色名，不写人名 ｜ 数据源 data/severity-policy.json ｜ 校验 python tools/validate.py ｜ 以标准文档为准")
        c.drawRightString(PAGE_W - MARGIN, 30, "第 1 / 1 页")
        c.showPage()
        c.save()
        if self.y < 46:
            raise SystemExit("速查卡内容溢出页面（剩余高度 %.1f pt）" % self.y)


def level_title(policy: dict, role_id: str) -> str:
    return {role["id"]: role["title"] for role in policy["roles"]}.get(role_id, role_id)


def channel_title(policy: dict, channel_id: str) -> str:
    return lib.channel_map(policy).get(channel_id, channel_id)


def build_card(policy: dict, scenarios: dict, output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    font = register_font(FONT_CANDIDATES, "SEVERITY_CARD_FONT")
    bold = register_font(BOLD_CANDIDATES, "SEVERITY_CARD_FONT_BOLD")
    card = Card(output, font, bold)
    card.band()
    y = PAGE_H - 88

    # 一、四级时限表
    y = card.section("一、四级时限表（响应 / 恢复 / 通知 / 复盘）", y)
    rows = []
    for level in policy["levels"]:
        rows.append([
            "%s %s" % (level["id"], level["name"]),
            level.get("summary", level["definition"]),
            lib.limit_label(level["response"]),
            lib.limit_label(level["restore"]),
            "、".join(level_title(policy, role) for role in level["notify"]["roles"]) + "；" +
            "、".join(channel_title(policy, ch) for ch in level["notify"]["channels"]),
            "3 个工作日内" if level["postmortem"]["required"]
            else ("按迭代汇总" if level["id"] == "P2" else "不要求"),
        ])
    y = card.table(MARGIN, y, [44, 153, 58, 78, 127, 67],
                   ["级别", "定义关键词", "响应", "恢复 / 绕行", "通知范围与渠道", "复盘"],
                   rows, row_colors=[LEVEL_TINTS[level["id"]] for level in policy["levels"]],
                   first_col_color=True)
    y -= 20

    # 二、三步定级
    y = card.section("二、三步定级（先红线，再范围，最后绕行）", y)
    steps = [
        "① 涉及数据与金额？泄露 / 不可逆丢失 / 金额错账 → P0；批量数据错误或 AI 越权输出 → P1；单条数据错误 → P2。",
        "② 影响范围？全部用户（或超过 10% 会员）/ 部分用户或单个业务域 / 单个用户或仅展示层。",
        "③ 有绕行方案？第 ① 步为「不涉及」时：无绕行升一级、有绕行降一级；红线问题不受绕行影响。",
    ]
    for line in steps:
        y = draw_paragraph(card.c, MARGIN, y, CONTENT_W, line, card.font, BODY_FONT, BODY_LEADING)
    y -= 10

    # 三、升级规则
    y = card.section("三、自动升级规则（阈值自工单创建起算，升级只换责任角色、不改级别）", y)
    escalation_rows = []
    for level in policy["levels"]:
        unack = [step for step in policy["escalation"]["steps"]
                 if step["level"] == level["id"] and step["trigger"] in ("unacknowledged", "unassessed")]
        unresolved = [step for step in policy["escalation"]["steps"]
                      if step["level"] == level["id"] and step["trigger"] in ("unresolved", "unscheduled")]
        fmt = lambda items: "；".join(
            "%s → %s" % (lib.limit_label(step["threshold"]), level_title(policy, step["to_role"]))
            for step in items)
        escalation_rows.append(["%s %s" % (level["id"], level["name"]), fmt(unack) or "—", fmt(unresolved) or "—"])
    y = card.table(MARGIN, y, [46, 250, 231],
                   ["级别", "超时未响应 → 升级对象", "超时未恢复 → 升级对象"],
                   escalation_rows, row_colors=[LEVEL_TINTS[level["id"]] for level in policy["levels"]],
                   first_col_color=True)
    y -= 20

    # 四、12 个典型场景
    y = card.section("四、12 个典型场景速判（编号对应标准文档第 5 章）", y)
    items = ["%s %s → %s" % (item["id"], item["title"], item["level"])
             for item in scenarios["scenarios"]]
    half = (len(items) + 1) // 2
    for row_index in range(half):
        for column, bucket in enumerate((items[:half], items[half:])):
            if row_index >= len(bucket):
                continue
            text = bucket[row_index]
            x = MARGIN + column * (CONTENT_W / 2 + 8)
            card.c.setFont(card.font, 7.9)
            card.c.setFillColor(INK)
            card.c.drawString(x + 7, y - 8, text)
            level_id = text.rsplit(" ", 1)[-1]
            card.c.setFillColor(LEVEL_COLORS.get(level_id, MUTED))
            card.c.circle(x + 2, y - 5.2, 1.8, stroke=0, fill=1)
        y -= 11.2
    y -= 8

    # 五、计时与复盘
    y = card.section("五、计时口径与复盘要求", y)
    timing = [
        "响应时限 7×24 实时计算；恢复与复盘时限按工作时段推进（工作日 09:00–12:00、13:00–18:00）。",
        "P0 / P1 恢复后 3 个工作日内由技术负责人主持复盘；P2 按迭代汇总；P3 不要求复盘。",
        "示例：周五 16:40 建立的 P1 工单，响应 17:10，恢复时限顺延至下周一 16:40。",
    ]
    for line in timing:
        y = draw_paragraph(card.c, MARGIN, y, CONTENT_W, line, card.font, BODY_FONT, BODY_LEADING)
    y -= 10

    # 六、判定边界
    y = card.section("六、最易误判的五处边界", y)
    edges = [
        "红线优先：泄露、金额错账、不可逆丢失一律 P0，即使存在绕行也不降级。",
        "批量门槛：同一原因单次影响 10 条及以上记录为 P1；仅单条记录错误为 P2。",
        "性能门槛：单页面加载超过 5 秒但操作仍可完成为 P2；完全不可用按 P0 / P1 判定。",
        "改级：定级争议由技术负责人裁决并记录原因，改级不追溯已发出的通知。",
        "样式与文案：影响操作按 P2，不影响操作与信息理解按 P3。",
    ]
    for line in edges:
        y = draw_paragraph(card.c, MARGIN, y, CONTENT_W, line, card.font, BODY_FONT, BODY_LEADING)
    card.y = y
    card.finish()
    return output


def shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="生成 A4 单页问题分级速查卡 PDF")
    parser.add_argument("--out", default=str(lib.REPO_ROOT / "assets" / "quick-reference-a4.pdf"))
    args = parser.parse_args(argv)
    policy = lib.load_policy()
    scenarios = lib.load_scenarios()
    path = build_card(policy, scenarios, Path(args.out))
    print("已生成：%s（%s）" % (path, date.today().isoformat()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
