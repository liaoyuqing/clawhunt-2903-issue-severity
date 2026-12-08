#!/usr/bin/env python
"""校验问题分级标准：枚举完整、时限单调、升级路径无环、场景一致、文档措辞。

用法（Windows PowerShell 5.1）：
    python tools\validate.py
    python tools\validate.py --json reports\validation.json
退出码 0 表示全部通过，1 表示存在问题，2 表示参数错误。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import policy_lib as lib  # noqa: E402


def collect_docs(docs_dir: Path) -> dict:
    docs = {}
    for path in sorted(docs_dir.glob("*.md")):
        docs[path.name] = path.read_text(encoding="utf-8")
    return docs


def coverage_findings(policy: dict, scenarios: dict, docs: dict) -> list:
    findings = []
    joined = "\n".join(docs.values())
    for level in policy["levels"]:
        if level["id"] not in joined:
            findings.append({"code": "docs.coverage.level", "message": "文档未覆盖级别 %s" % level["id"], "where": "docs"})
    for item in scenarios["scenarios"]:
        if item["id"] not in joined:
            findings.append({"code": "docs.coverage.scenario", "message": "文档未覆盖场景 %s" % item["id"], "where": "docs"})
    for level in policy["levels"]:
        if lib.limit_label(level["response"]) not in joined:
            findings.append({"code": "docs.coverage.response", "message": "文档缺少响应时限文案 %s" % lib.limit_label(level["response"]), "where": "docs"})
        if lib.limit_label(level["restore"]) not in joined:
            findings.append({"code": "docs.coverage.restore", "message": "文档缺少恢复时限文案 %s" % lib.limit_label(level["restore"]), "where": "docs"})
    return findings


def summarize(policy: dict, scenarios: dict) -> dict:
    return {
        "levels": len(policy["levels"]),
        "scenarios": len(scenarios["scenarios"]),
        "escalation_steps": len(policy["escalation"]["steps"]),
        "roles": len(policy["roles"]),
        "tree_nodes": len(policy["decision_tree"]["nodes"]),
        "tree_combinations": 4 * 3 * 2,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="校验问题分级标准数据与文档的一致性")
    parser.add_argument("--policy", default=str(lib.DEFAULT_POLICY_PATH))
    parser.add_argument("--scenarios", default=str(lib.DEFAULT_SCENARIOS_PATH))
    parser.add_argument("--docs-dir", default=str(lib.REPO_ROOT / "docs"))
    parser.add_argument("--no-docs", action="store_true", help="跳过文档校验")
    parser.add_argument("--json", dest="json_path", default=None, help="把校验报告写入 JSON 文件")
    args = parser.parse_args(argv)

    policy = lib.load_policy(args.policy)
    scenarios = lib.load_scenarios(args.scenarios)
    findings = lib.validate(policy, scenarios)
    if not args.no_docs:
        docs = collect_docs(Path(args.docs_dir))
        findings.extend(lib.check_docs(policy, docs))
        findings.extend(coverage_findings(policy, scenarios, docs))

    summary = summarize(policy, scenarios)
    print("问题分级标准校验 · policy %s v%s" % (policy["policy_id"], policy["policy_version"]))
    print("数据规模：%d 级 / %d 场景 / %d 升级步骤 / %d 维度组合" % (
        summary["levels"], summary["scenarios"], summary["escalation_steps"], summary["tree_combinations"]))
    if findings:
        print("发现 %d 个问题：" % len(findings))
        for item in findings:
            print("  [%s] %s (%s)" % (item["code"], item["message"], item["where"]))
    else:
        print("结果：通过（0 个问题）")

    if args.json_path:
        target = Path(args.json_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({
            "ok": not findings,
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "summary": summary,
            "findings": findings,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("报告已写入：%s" % target)
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
