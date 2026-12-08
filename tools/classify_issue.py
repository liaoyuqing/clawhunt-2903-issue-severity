#!/usr/bin/env python
"""把工单按策略定级，并算出响应、通知、恢复、复盘与升级的到期时间。

用法（Windows PowerShell 5.1）：
    python tools\classify_issue.py --ticket tools\sample_tickets.json --id T-1001
    python tools\classify_issue.py --scope partial --workaround available --data-impact none --reported-at 2026-12-14T10:30:00+08:00
输出：UTF-8 JSON（含定级路径、各级到期时间、通知角色与渠道、升级排期）。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import policy_lib as lib  # noqa: E402


def _iso(moment) -> str:
    return moment.isoformat(timespec="minutes")


def _titles(policy: dict, ids) -> list:
    index = {role["id"]: role["title"] for role in policy["roles"]}
    return [index.get(role_id, role_id) for role_id in ids]


def _channel_titles(policy: dict, ids) -> list:
    index = lib.channel_map(policy)
    return [index.get(channel_id, channel_id) for channel_id in ids]


def classify(policy: dict, ticket: dict) -> dict:
    inputs = {key: ticket[key] for key in ("scope", "workaround", "data_impact")}
    result = lib.evaluate_tree(policy, inputs)
    level = lib.level_by_id(policy, result["level"])
    start = lib.parse_moment(ticket["reported_at"])
    calendar = policy["business_calendar"]

    response_due = lib.deadline_for(start, level["response"], calendar)
    restore_due = lib.deadline_for(start, level["restore"], calendar)
    notify_due = start + timedelta(minutes=level["notify"]["within_minutes"])

    postmortem = level["postmortem"]
    postmortem_due = None
    postmortem_basis = None
    if postmortem["required"]:
        if ticket.get("resolved_at"):
            base = lib.parse_moment(ticket["resolved_at"])
            postmortem_basis = "resolved_at"
        else:
            base = restore_due
            postmortem_basis = "restore_due_estimate"
        postmortem_due = lib.add_business_minutes(base, int(postmortem["due_business_days"]) * 480, calendar)

    steps = []
    for step in policy["escalation"]["steps"]:
        if step["level"] != level["id"]:
            continue
        due = lib.deadline_for(start, step["threshold"], calendar)
        steps.append({
            "step": step["step"],
            "trigger": step["trigger"],
            "threshold": lib.limit_label(step["threshold"]),
            "due_at": _iso(due),
            "from_role": step["from_role"],
            "to_role": step["to_role"],
            "to_role_title": _titles(policy, [step["to_role"]])[0],
            "action": step["action"],
        })

    return {
        "ticket_id": ticket.get("id"),
        "title": ticket.get("title"),
        "reported_at": _iso(start),
        "inputs": inputs,
        "level": level["id"],
        "level_name": level["name"],
        "definition": level["definition"],
        "decision_path": result["path"],
        "response": {"limit": lib.limit_label(level["response"]), "due_at": _iso(response_due)},
        "restore": {"limit": lib.limit_label(level["restore"]), "due_at": _iso(restore_due)},
        "notify": {
            "within": "%d 分钟" % level["notify"]["within_minutes"],
            "due_at": _iso(notify_due),
            "roles": _titles(policy, level["notify"]["roles"]),
            "channels": _channel_titles(policy, level["notify"]["channels"]),
        },
        "postmortem": {
            "required": postmortem["required"],
            "due_business_days": postmortem["due_business_days"],
            "due_at": _iso(postmortem_due) if postmortem_due else None,
            "basis": postmortem_basis,
        },
        "escalation": steps,
    }


def load_ticket(args) -> dict:
    if args.ticket:
        payload = json.loads(Path(args.ticket).read_text(encoding="utf-8"))
        tickets = payload.get("tickets", payload)
        for item in tickets:
            if item["id"] == args.id:
                return item
        raise SystemExit("未找到工单：%s" % args.id)
    required = ["scope", "workaround", "data_impact", "reported_at"]
    missing = [name for name in required if not getattr(args, name)]
    if missing:
        raise SystemExit("缺少参数：%s" % ", ".join("--" + name.replace("_", "-") for name in missing))
    return {
        "id": args.id or "CLI",
        "title": args.title or "(未提供标题)",
        "scope": args.scope,
        "workaround": args.workaround,
        "data_impact": args.data_impact,
        "reported_at": args.reported_at,
        "resolved_at": args.resolved_at,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="按问题分级标准给工单定级并计算时限")
    parser.add_argument("--ticket", help="工单 JSON 文件路径")
    parser.add_argument("--id", help="工单号")
    parser.add_argument("--title", help="工单标题")
    parser.add_argument("--scope", choices=["all", "partial", "single"])
    parser.add_argument("--workaround", choices=["none", "available"])
    parser.add_argument("--data-impact", dest="data_impact", choices=["breach_or_money", "batch_or_ai", "single_record", "none"])
    parser.add_argument("--reported-at", dest="reported_at", help="上报时间，ISO 8601")
    parser.add_argument("--resolved-at", dest="resolved_at", help="恢复时间，ISO 8601")
    parser.add_argument("--policy", default=str(lib.DEFAULT_POLICY_PATH))
    args = parser.parse_args(argv)

    policy = lib.load_policy(args.policy)
    ticket = load_ticket(args)
    print(json.dumps(classify(policy, ticket), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
