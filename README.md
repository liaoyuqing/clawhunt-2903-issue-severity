# 会员空间平台问题分级标准（MSMP-OPS-SEV-001）

面向会员空间平台（会员中台、CRM、工作台、小程序、官网、AI 工具）的问题分级与响应规范。
标准把问题分为 P0–P3 四级，给出定义、判定清单、响应/恢复时限、通知范围、复盘要求与自动升级规则，
并附带可机器读取的策略数据、校验脚本、定级 CLI 与单元测试，保证「文档、数据、图纸」三者一致。

## 交付内容

| 路径 | 说明 |
| --- | --- |
| `docs/severity-standard.md` | 标准正文：四级定义、决策树、升级矩阵、通知矩阵、复盘、计时口径 |
| `docs/decision-tree.md` | 决策树说明与 12 个典型场景的完整判定路径 |
| `docs/quick-reference-card.md` | 速查卡文本底稿与生成说明 |
| `assets/quick-reference-a4.pdf` | 单页 A4 速查卡（四级时限表 + 升级规则） |
| `assets/decision-tree.png` | 决策树图（可直接贴到工单系统帮助页） |
| `data/severity-policy.json` | 唯一事实源：级别、时限、角色、渠道、升级矩阵、决策树 |
| `data/scenarios.json` | 12 个虚构场景及标注级别、判定路径 |
| `tools/policy_lib.py` | 策略加载、决策树遍历、工作时段计时、一致性校验 |
| `tools/validate.py` | 一致性校验 CLI（枚举、时限单调、升级链无环、文档覆盖） |
| `tools/classify_issue.py` | 按工单定级并计算响应/恢复/复盘/升级截止时间 |
| `tools/render_card.py` / `tools/render_tree.py` | 从 JSON 重新生成 PDF 速查卡 / PNG 决策树 |
| `tools/sample_tickets.json` | 6 张虚构工单，供 CLI 演示与联调 |
| `docs/integration.md` | 与工单系统、通知网关、升级调度的对接点与 mock 数据格式 |
| `tests/` | 89 项单元测试，覆盖结构、时限、升级、决策树、场景、文档与资产 |
| `scripts/check.ps1` | 一键校验 + 全量测试（Windows PowerShell 5.1） |

## 快速开始

```powershell
# 1. 校验数据与文档一致性（无需第三方依赖）
python tools\validate.py

# 2. 给工单定级（使用仓库内虚构工单）
python tools\classify_issue.py --ticket tools\sample_tickets.json --id T-1001

# 3. 全量测试
python -m unittest discover -s tests

# 4. 一键校验 + 测试
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```

`validate.py` 通过时输出 `结果：通过（0 个问题）` 并以 0 退出；任何不一致都会列出问题编码与位置并以 1 退出。

## 重新生成图纸与速查卡

```powershell
pip install -r requirements.txt
python tools\render_card.py --out assets\quick-reference-a4.pdf
python tools\render_tree.py  --out assets\decision-tree.png --dpi 200
```

速查卡默认使用 Windows 自带的微软雅黑（`C:/Windows/Fonts/msyh.ttc`、`msyhbd.ttc`），
决策树默认使用黑体（`C:/Windows/Fonts/simhei.ttf`）。其他环境可用环境变量
`SEVERITY_CARD_FONT`、`SEVERITY_CARD_FONT_BOLD`、`SEVERITY_TREE_FONT` 指向可用的中文字体文件。

## 修改策略的正确顺序

1. 只改 `data/severity-policy.json`（时限、角色、升级矩阵、决策树）或 `data/scenarios.json`；
2. 运行 `python tools\validate.py`，直到 0 个问题；
3. 重新生成 PDF 与 PNG；
4. 运行 `python -m unittest discover -s tests`；
5. 更新 `docs/` 中受影响的文字（校验会检查文档是否覆盖所有级别、场景与时限文案）。

不要只手改文档或图纸：`validate.py` 会以 JSON 为准比对文档，缺级别、缺场景、时限文案不符都会报错。

## 时限口径

- 响应时限 7×24 实时计算；
- 恢复、复盘与 P2/P3 的评估时限按工作时段推进：工作日 09:00–12:00、13:00–18:00，每日 480 分钟；
- 升级阈值自工单创建起算，同级递增、跨级权限严格递增，链路无环；
- P0 60 分钟未恢复升级到客户项目负责人，属于对外沟通的最高一级。

## 环境

- Python 3.9+（校验、定级 CLI、测试用标准库；PDF/PNG 生成需要 `requirements.txt` 中的依赖）；
- 时间计算固定使用 `+08:00`，不依赖系统时区数据库；
- 仓库内所有会员、企业、工单、金额、域名均为虚构示例，不含真实数据。

## 许可

MIT，见 `LICENSE`。
