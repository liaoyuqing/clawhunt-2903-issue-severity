# 分级标准对接说明（工单系统 / 通知网关 / 升级调度）

本文说明如何把 `data/severity-policy.json` 接入现有系统。仓库不包含真实后端，
下列请求与响应均为虚构示例，字段名即对接契约；接入方按契约实现即可，
未接入前可用 `tools/classify_issue.py` 以文件方式跑通全流程。

## 1. 契约总览

| 对接点 | 方向 | 触发时机 | 输入 | 输出 |
| --- | --- | --- | --- | --- |
| 定级 | 工单系统 → 分级服务 | 工单创建、影响面变更、改级申请 | 工单号、三个维度、上报时间 | 级别、判定路径、各时限截止时间、升级计划 |
| 通知 | 分级服务 → 通知网关 | 定级完成、级别变更、恢复 | 级别、通知角色、渠道、截止时间 | 各渠道受理回执 |
| 升级 | 调度器 → 工单系统/通知网关 | 每分钟扫描 | 未确认、未恢复的工单 | 升级事件（只改责任角色，不改级别） |
| 复盘 | 调度器 → 工单系统 | P0/P1 恢复后 | 恢复时间、主持角色 | 复盘工单（3 个工作日内到期） |

级别的唯一定义在 `data/severity-policy.json` 的 `levels`，通知角色在 `roles`，
渠道在 `channels`，升级规则在 `escalation.steps`。任何系统都不得复制一份阈值。

## 2. 定级对接点

请求（JSON，字段与 `classify_issue.py` 的参数一致）：

```json
{
  "ticket_id": "T-9001",
  "title": "会员中心优惠券列表空白",
  "scope": "all",
  "workaround": "none",
  "data_impact": "none",
  "reported_at": "2026-12-14T09:10:00+08:00"
}
```

响应（由 `policy_lib` 计算，时间均为 `+08:00`）：

```json
{
  "ticket_id": "T-9001",
  "level": "P0",
  "level_name": "致命",
  "decision_path": "q_data=none → q_scope=all → q_wa_all=none → P0",
  "basis": "restore_due_estimate",
  "limits": {
    "response_due": "2026-12-14T09:25:00+08:00",
    "notify_due": "2026-12-14T09:25:00+08:00",
    "restore_due": "2026-12-14T13:10:00+08:00",
    "postmortem_due": "2026-12-17T13:10:00+08:00"
  },
  "escalations": [
    {"step": "E-P0-1", "trigger": "15 分钟未确认", "due": "2026-12-14T09:25:00+08:00", "to_role": "运维经理", "channel": "电话"},
    {"step": "E-P0-2", "trigger": "30 分钟未确认", "due": "2026-12-14T09:40:00+08:00", "to_role": "技术负责人", "channel": "电话"},
    {"step": "E-P0-3", "trigger": "60 分钟未恢复", "due": "2026-12-14T10:10:00+08:00", "to_role": "客户项目负责人", "channel": "电话"}
  ]
}
```

实现方式二选一：

- 进程内调用：`sys.path.insert(0, "tools")` 后 `import policy_lib`，调用 `evaluate_tree(policy, scope, workaround, data_impact)` 与 `deadline_for(policy, level, reported_at)`；
- 子进程调用：`python tools/classify_issue.py --ticket <file> --id <ticket>`，解析 stdout JSON；退出码非 0 表示输入不合法。

输入不合法时返回 `code` 字段：`tree.input`（缺维度）、`tree.branch`（维度取值未知）、`time.unit`、`time.value`。

## 3. 通知对接点

通知范围由 `levels[].notify` 决定，渠道由 `channels[]` 定义（电话、短信、企业微信群、邮件、工单系统）。
每条通知至少携带：工单号、级别、一句话影响、响应/恢复截止时间、当前责任角色、判定路径。

```json
{
  "ticket_id": "T-9001",
  "level": "P0",
  "channels": ["phone", "sms", "im_group", "email"],
  "to_roles": ["一线值班工程师", "运维经理", "技术负责人", "客户项目负责人"],
  "deadline": "2026-12-14T09:25:00+08:00",
  "idempotency_key": "T-9001:P0:2026-12-14T09:25:00+08:00"
}
```

约定：

- 只写角色名，不写人名；值班表由人力资源系统维护，分级服务不感知具体人员；
- `idempotency_key` 用「工单号 + 级别 + 截止时间」，重复投递只发一次；
- 电话与短信用于 P0/P1，企业微信群用于 P0–P2，邮件与工单系统用于全部级别；
- 级别变更时补发新级别的通知，不撤回旧通知，并在工单时间线记录改级原因。

## 4. 升级对接点

调度器每分钟执行一次：

1. 取所有未关闭工单，按 `reported_at` 计算各升级步骤的 `due`；
2. `due` 已到且步骤尚未触发、且工单仍处于「未确认」或「未恢复」状态时，产生升级事件；
3. 升级事件只把责任角色换成步骤的 `to_role`，不改级别、不改响应与恢复截止时间；
4. 同一工单同一 `step` 只触发一次，用 `ticket_id + step` 去重；
5. 升级链路保证连续：上一步的目标角色是下一步的来源角色，且权限严格递增、无环。

staff 值班系统只需提供「当前值班人」查询接口，分级服务只认角色。

## 5. 复盘对接点

P0/P1 恢复后 3 个工作日内必须复盘：

- 工单恢复时自动创建复盘工单，到期时间由 `add_business_minutes(restored_at, 3 * 480)` 计算；
- 主持角色为 `tech_lead`（技术负责人）；
- 必填字段：时间线、影响面、根因、处置过程、改进项与责任人角色、改进项截止时间。

P2 按迭代汇总，P3 不要求复盘。

## 6. 数据契约与版本

- `policy.id` / `policy.version` 是契约版本；级别 ID（P0–P3）、维度取值、角色 ID、渠道 ID 属于稳定枚举；
- 修改时限或通知范围升次版本号，修改级别定义或新增级别升主版本号；
- 接入方启动时读取 `version`，与本地期望不一致时拒绝启动并告警；
- `tools/validate.py` 作为 CI 门禁：枚举完整、时限单调、升级路径连续无环、文档覆盖全部级别与场景。

## 7. 未接入前的 mock 跑法

```powershell
python tools\classify_issue.py --ticket tools\sample_tickets.json --id T-1001
python tools\validate.py --json build\validate-report.json
```

`sample_tickets.json` 中 6 张工单覆盖四个级别与红线路径，可直接作为联调用例；
所有数据均为虚构，不包含真实会员、企业或金额信息。
