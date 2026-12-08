"""会员空间平台问题分级标准：数据加载、决策树求值、时限换算与一致性校验。

仅依赖 Python 标准库，供 tools/validate.py、tools/classify_issue.py 与 tests 复用。
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_POLICY_PATH = REPO_ROOT / "data" / "severity-policy.json"
DEFAULT_SCENARIOS_PATH = REPO_ROOT / "data" / "scenarios.json"

LEVEL_IDS: Tuple[str, ...] = ("P0", "P1", "P2", "P3")
UNIT_MINUTES = {"minute": 1, "hour": 60, "business_hour": 60, "business_day": 480}
BUSINESS_UNITS = frozenset({"business_hour", "business_day"})
TRIGGERS = ("unacknowledged", "unresolved", "unassessed", "unscheduled")
ROLE_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
ROLE_TITLE_SUFFIXES = ("经理", "总监", "工程师", "主管", "负责人", "组长", "专员")
ALLOWED_ROLE_PREFIXES = frozenset(
    {"", "各", "该", "本", "上级", "下级", "一线", "值班", "运维", "技术", "模块", "迭代", "客户", "项目"}
)
# 常见中文姓氏，用于识别「张三经理」这类人名参与角色表述的写法
SURNAMES = "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜谢邹喻柏窦章云苏潘葛范彭郎鲁韦昌马苗方俞任袁柳鲍史唐费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄和穆萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋庞熊纪舒屈项祝董梁杜阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊胡凌霍虞万柯管卢莫房解应宗丁宣邓郁单杭洪包左石崔吉龚程邢裴陆荣翁荀羊惠甄曲封储靳段富巫乌焦巴牧山谷车侯全班仰秋仲伊宫宁仇栾暴甘厉戎祖武符刘景詹束龙叶幸司韶郜黎薄印宿白怀蒲邰从鄂索咸籍赖卓蔺屠蒙池乔阴能苍双闻莘党翟谭贡劳姬申扶冉宰郦雍桑桂濮牛寿通边扈燕冀浦尚农温庄晏柴瞿阎充慕连茹习宦艾鱼容向古易慎戈廖庾居衡步都耿满匡国文寇广禄阙东欧沃利蔚越隆师巩聂晁勾敖融冷辛那简饶曾沙鞠须丰巢关蒯相查后荆红游权盖益桓"
PERSON_ROLE_ALLOWLIST = frozenset({"项目经理", "产品经理", "客户经理", "实施经理", "测试经理", "质量经理"})
PLACEHOLDER_RE = re.compile(r"\bTODO\b|\bTBD\b|lorem ipsum|待补充|待定|XXX+", re.IGNORECASE)
CST = timezone(timedelta(hours=8), "Asia/Shanghai")


class PolicyError(Exception):
    """策略数据不满足约定时抛出，code 用于校验报告与测试断言。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# 加载
# ---------------------------------------------------------------------------
def load_json(path: Path | str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_policy(path: Path | str | None = None) -> Dict[str, Any]:
    return load_json(path or DEFAULT_POLICY_PATH)


def load_scenarios(path: Path | str | None = None) -> Dict[str, Any]:
    return load_json(path or DEFAULT_SCENARIOS_PATH)


def level_by_id(policy: Dict[str, Any], level_id: str) -> Dict[str, Any]:
    for item in policy["levels"]:
        if item["id"] == level_id:
            return item
    raise PolicyError("level.unknown", "未定义的级别：%s" % level_id)


def role_titles(policy: Dict[str, Any]) -> List[str]:
    return [role["title"] for role in policy["roles"]]


def channel_map(policy: Dict[str, Any]) -> Dict[str, str]:
    return {ch["id"]: ch["title"] for ch in policy["channels"]}


# ---------------------------------------------------------------------------
# 时限
# ---------------------------------------------------------------------------
def minutes_of(limit: Dict[str, Any]) -> int:
    unit = limit.get("unit")
    if unit not in UNIT_MINUTES:
        raise PolicyError("time.unit", "不支持的时间单位：%r" % (unit,))
    value = limit.get("value")
    if not isinstance(value, int) or value < 0:
        raise PolicyError("time.value", "时限必须是非负整数：%r" % (value,))
    return value * UNIT_MINUTES[unit]


UNIT_TITLES = {"minute": "分钟", "hour": "小时", "business_hour": "个工作小时", "business_day": "个工作日"}


def limit_label(limit: Dict[str, Any]) -> str:
    if limit.get("label"):
        return str(limit["label"])
    return "%s%s" % (limit.get("value"), UNIT_TITLES.get(limit.get("unit"), limit.get("unit")))


def _parse_hm(text: str) -> int:
    hour, minute = text.split(":")
    return int(hour) * 60 + int(minute)


def add_business_minutes(start: datetime, amount: int, calendar: Dict[str, Any]) -> datetime:
    """按工作时段（默认 09:00-12:00、13:00-18:00，周一至周五）推进 amount 分钟。"""
    if amount < 0:
        raise PolicyError("time.negative", "工作日分钟数不能为负")
    windows = sorted((_parse_hm(a), _parse_hm(b)) for a, b in calendar["windows"])
    workdays = set(calendar["workdays"])
    cursor = start.replace(second=0, microsecond=0)
    remaining = amount
    guard = 0
    while remaining > 0:
        guard += 1
        if guard > 4000:
            raise PolicyError("time.overflow", "工作日推进超过 4000 次迭代，检查日历配置")
        if cursor.isoweekday() not in workdays:
            cursor = datetime.combine(cursor.date() + timedelta(days=1), time(0, 0), tzinfo=cursor.tzinfo)
            continue
        minute_of_day = cursor.hour * 60 + cursor.minute
        current = next(((a, b) for a, b in windows if a <= minute_of_day < b), None)
        if current is None:
            later = next((a for a, _ in windows if a > minute_of_day), None)
            if later is None:
                cursor = datetime.combine(cursor.date() + timedelta(days=1), time(0, 0), tzinfo=cursor.tzinfo)
            else:
                cursor = datetime.combine(cursor.date(), time(later // 60, later % 60), tzinfo=cursor.tzinfo)
            continue
        window_start, window_end = current
        available = window_end - minute_of_day
        if remaining <= available:
            return cursor + timedelta(minutes=remaining)
        remaining -= available
        cursor = datetime.combine(cursor.date(), time(window_end // 60, window_end % 60), tzinfo=cursor.tzinfo)
    return cursor


def deadline_for(start: datetime, limit: Dict[str, Any], calendar: Dict[str, Any]) -> datetime:
    amount = minutes_of(limit)
    if limit.get("unit") in BUSINESS_UNITS:
        return add_business_minutes(start, amount, calendar)
    return start + timedelta(minutes=amount)


def parse_moment(text: str) -> datetime:
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        value = value.replace(tzinfo=CST)
    return value.astimezone(CST)


# ---------------------------------------------------------------------------
# 决策树
# ---------------------------------------------------------------------------
def tree_nodes(policy: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {node["id"]: node for node in policy["decision_tree"]["nodes"]}


def walk_tree(policy: Dict[str, Any], inputs: Dict[str, str]) -> Tuple[str, List[Dict[str, str]]]:
    """遍历决策树，返回 (级别, 路径)。路径每步为 {node, answer}，最后一步 answer 为级别。"""
    nodes = tree_nodes(policy)
    node = nodes.get(policy["decision_tree"]["entry"])
    if node is None:
        raise PolicyError("tree.entry", "决策树入口不存在")
    steps: List[Dict[str, str]] = []
    seen = set()
    while True:
        if node["id"] in seen:
            raise PolicyError("tree.cycle", "决策树出现环路：%s" % node["id"])
        seen.add(node["id"])
        if node["kind"] == "level":
            steps.append({"node": node["id"], "answer": node["level"]})
            return node["level"], steps
        axis = node["axis"]
        if axis not in inputs:
            raise PolicyError("tree.input", "缺少维度取值：%s" % axis)
        answer = inputs[axis]
        branch = next((b for b in node["branches"] if b["when"] == answer), None)
        if branch is None:
            raise PolicyError("tree.branch", "维度 %s 的取值 %r 没有对应分支" % (axis, answer))
        steps.append({"node": node["id"], "answer": str(answer)})
        target = nodes.get(branch["next"])
        if target is None:
            raise PolicyError("tree.branch", "分支指向不存在的节点：%s" % branch["next"])
        node = target


def path_text(steps: Sequence[Dict[str, str]]) -> str:
    parts = []
    for step in steps:
        if step["answer"] in LEVEL_IDS:
            parts.append(step["answer"])
        else:
            parts.append("%s=%s" % (step["node"], step["answer"]))
    return " → ".join(parts)


def evaluate_tree(policy: Dict[str, Any], inputs: Dict[str, str]) -> Dict[str, Any]:
    level, steps = walk_tree(policy, inputs)
    return {"level": level, "steps": steps, "path": path_text(steps)}


def axis_values(policy: Dict[str, Any], axis: str) -> List[str]:
    return list(policy["decision_tree"]["axes"][axis]["values"].keys())


# ---------------------------------------------------------------------------
# 人名识别（仅用于文档 lint）
# ---------------------------------------------------------------------------
def person_name_candidates(text: str, titles: Sequence[str]) -> List[str]:
    """识别「姓氏 + 名 + 角色」的人名写法，如「张三运维经理」。

    角色名本身（含「各模块负责人」这类限定词）不计为可疑；命中返回原文片段。
    """
    surname_class = "".join(SURNAMES)
    role_class = "|".join(ROLE_TITLE_SUFFIXES)
    pattern = re.compile(r"[%s][\u4e00-\u9fa5]{0,2}(?:%s)" % (surname_class, role_class))
    suspects: List[str] = []
    for match in pattern.finditer(text):
        token = match.group(0)
        if (any(token.endswith(title) for title in titles)
                or token in PERSON_ROLE_ALLOWLIST
                or any(token in title for title in titles)):
            continue
        # 「项目经理」这类通用岗位即使带姓氏字面也放行（上方 allowlist 已覆盖）
        suspects.append(token)
    explicit = re.compile(r"(?:姓名|联系人|负责人姓名)\s*[:：]\s*([\u4e00-\u9fa5]{2,4})")
    for match in explicit.finditer(text):
        value = match.group(1)
        if not any(value.endswith(title) for title in titles):
            suspects.append(match.group(0))
    return suspects


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------
def _finding(code: str, message: str, where: str) -> Dict[str, str]:
    return {"code": code, "message": message, "where": where}


def _check_levels(policy: Dict[str, Any], scenarios: Dict[str, Any], findings: List[Dict[str, str]]) -> None:
    levels = policy.get("levels", [])
    ids = [level.get("id") for level in levels]
    if tuple(ids) != LEVEL_IDS:
        findings.append(_finding("levels.enum", "级别必须且只能按顺序为 P0-P3，实际 %r" % (ids,), "levels"))
        return
    scenario_index = {item["id"]: item for item in scenarios.get("scenarios", [])}
    for level in levels:
        where = "levels[%s]" % level["id"]
        if not str(level.get("definition", "")).strip():
            findings.append(_finding("level.definition", "缺少定义", where))
        criteria = level.get("criteria") or []
        if len(criteria) < 3:
            findings.append(_finding("level.criteria", "判定清单少于 3 条", where))
        examples = level.get("examples") or []
        if len(examples) != 3:
            findings.append(_finding("level.examples", "示例必须为 3 个，实际 %d" % len(examples), where))
        for example in examples:
            scenario = scenario_index.get(example.get("scenario_id"))
            if scenario is None:
                findings.append(_finding("level.example.reference", "示例引用不存在的场景 %r" % example.get("scenario_id"), where))
            elif scenario.get("level") != level["id"]:
                findings.append(
                    _finding(
                        "level.example.level",
                        "示例 %s 的级别是 %s，与所在级别 %s 不一致" % (scenario.get("id"), scenario.get("level"), level["id"]),
                        where,
                    )
                )
        for field in ("response", "restore"):
            limit = level.get(field) or {}
            try:
                minutes_of(limit)
            except PolicyError as exc:
                findings.append(_finding("time.%s" % exc.code, str(exc), "%s.%s" % (where, field)))
            if not str(limit.get("label", "")).strip():
                findings.append(_finding("time.label", "%s 缺少时限文案" % field, where))
        notify = level.get("notify") or {}
        role_ids = {role["id"] for role in policy.get("roles", [])}
        channel_ids = {ch["id"] for ch in policy.get("channels", [])}
        if not notify.get("roles"):
            findings.append(_finding("notify.roles", "通知范围为空", where))
        for role in notify.get("roles", []):
            if role not in role_ids:
                findings.append(_finding("notify.role.unknown", "通知角色未登记：%s" % role, where))
        for channel in notify.get("channels", []):
            if channel not in channel_ids:
                findings.append(_finding("notify.channel.unknown", "通知渠道未登记：%s" % channel, where))
        if not isinstance(notify.get("within_minutes"), int) or notify.get("within_minutes", 0) <= 0:
            findings.append(_finding("notify.within", "通知时限必须是正整数分钟", where))
        postmortem = level.get("postmortem") or {}
        if level["id"] in ("P0", "P1"):
            if postmortem.get("required") is not True:
                findings.append(_finding("postmortem.required", "P0/P1 必须要求复盘", where))
            if postmortem.get("due_business_days") != 3:
                findings.append(_finding("postmortem.due", "P0/P1 复盘时限必须为 3 个工作日", where))
            if not postmortem.get("fields"):
                findings.append(_finding("postmortem.fields", "复盘必须给出必填字段", where))
        else:
            if postmortem.get("required") is not False:
                findings.append(_finding("postmortem.required", "P2/P3 不应强制复盘", where))


def _check_roles(policy: Dict[str, Any], findings: List[Dict[str, str]]) -> None:
    roles = policy.get("roles", [])
    if len({role.get("id") for role in roles}) != len(roles):
        findings.append(_finding("roles.duplicate", "角色 id 重复", "roles"))
    for role in roles:
        if not ROLE_ID_RE.match(str(role.get("id", ""))):
            findings.append(_finding("roles.id", "角色 id 必须是 snake_case：%r" % role.get("id"), "roles"))
        if not str(role.get("title", "")).strip():
            findings.append(_finding("roles.title", "角色缺少中文名称", "roles"))
        if not isinstance(role.get("authority"), int) or role["authority"] < 1:
            findings.append(_finding("roles.authority", "角色必须声明正整数权限层级", "roles[%s]" % role.get("id")))
    owner = policy.get("owner_role")
    if owner and owner not in {role["id"] for role in roles}:
        findings.append(_finding("roles.owner", "维护角色未登记：%s" % owner, "owner_role"))


def _check_times(policy: Dict[str, Any], findings: List[Dict[str, str]]) -> None:
    levels = policy.get("levels", [])
    if len(levels) != 4:
        return
    for field in ("response", "restore"):
        values = []
        for level in levels:
            try:
                values.append(minutes_of(level[field]))
            except (KeyError, PolicyError):
                values = []
                break
        if values and any(later <= earlier for earlier, later in zip(values, values[1:])):
            findings.append(_finding("time.%s.monotonic" % field, "时限必须随级别递减（P0 最短）而数值递增，实际 %r" % (values,), field))
    for level in levels:
        try:
            response = minutes_of(level["response"])
            restore = minutes_of(level["restore"])
        except (KeyError, PolicyError):
            continue
        if restore <= response:
            findings.append(_finding("time.restore", "恢复时限必须大于响应时限：%s" % level["id"], "levels[%s]" % level["id"]))
        notify = level.get("notify", {}).get("within_minutes")
        if isinstance(notify, int) and notify > response:
            findings.append(_finding("time.notify", "通知时限不得晚于响应时限：%s" % level["id"], "levels[%s]" % level["id"]))
    # 通知时限随级别放宽
    notify_values = [level.get("notify", {}).get("within_minutes") for level in levels]
    if all(isinstance(value, int) for value in notify_values) and any(b <= a for a, b in zip(notify_values, notify_values[1:])):
        findings.append(_finding("time.notify.monotonic", "通知时限必须随级别放宽，实际 %r" % (notify_values,), "notify"))


def _role_authority(policy: Dict[str, Any]) -> Dict[str, int]:
    return {role["id"]: role["authority"] for role in policy.get("roles", [])}


def _check_escalation(policy: Dict[str, Any], findings: List[Dict[str, str]]) -> None:
    steps = policy.get("escalation", {}).get("steps", [])
    if not steps:
        findings.append(_finding("escalation.empty", "升级矩阵为空", "escalation"))
        return
    role_ids = set(_role_authority(policy))
    per_level: Dict[str, List[Dict[str, Any]]] = {level: [] for level in LEVEL_IDS}
    for step in steps:
        where = "escalation[%s]" % step.get("id", "?")
        level_id = step.get("level")
        if level_id not in per_level:
            findings.append(_finding("escalation.level", "升级步骤的级别未定义：%r" % level_id, where))
            continue
        per_level[level_id].append(step)
        if step.get("trigger") not in TRIGGERS:
            findings.append(_finding("escalation.trigger", "未知触发条件：%r" % step.get("trigger"), where))
        for field in ("from_role", "to_role"):
            if step.get(field) not in role_ids:
                findings.append(_finding("escalation.role.unknown", "%s 未登记：%r" % (field, step.get(field)), where))
        try:
            minutes_of(step.get("threshold") or {})
        except PolicyError as exc:
            findings.append(_finding("escalation.threshold", str(exc), where))
        if not str(step.get("action", "")).strip():
            findings.append(_finding("escalation.action", "缺少升级动作说明", where))
        for channel in step.get("notify", []):
            if channel not in {ch["id"] for ch in policy.get("channels", [])}:
                findings.append(_finding("escalation.channel", "升级通知渠道未登记：%r" % channel, where))
    for level_id, level_steps in per_level.items():
        where = "escalation[%s]" % level_id
        if not level_steps:
            findings.append(_finding("escalation.level.missing", "%s 没有升级步骤" % level_id, where))
            continue
        numbers = [step.get("step") for step in level_steps]
        if numbers != list(range(1, len(level_steps) + 1)):
            findings.append(_finding("escalation.step.order", "步骤序号必须从 1 连续递增，实际 %r" % (numbers,), where))
        if not any(step.get("trigger") in ("unacknowledged", "unassessed") for step in level_steps):
            findings.append(_finding("escalation.unacknowledged", "%s 缺少「超时未响应」自动升级" % level_id, where))
        thresholds = []
        for step in level_steps:
            try:
                thresholds.append(minutes_of(step.get("threshold") or {}))
            except PolicyError:
                thresholds = []
                break
        if thresholds and any(b <= a for a, b in zip(thresholds, thresholds[1:])):
            findings.append(_finding("escalation.threshold.monotonic", "同级升级阈值必须递增，实际 %r" % (thresholds,), where))
        # 相邻步骤必须形成 上一角色 -> 下一角色 的链
        for previous, current in zip(level_steps, level_steps[1:]):
            if previous.get("to_role") != current.get("from_role"):
                findings.append(
                    _finding(
                        "escalation.chain",
                        "升级链断开：%s 升到 %s，下一跳却从 %s 发起" % (previous.get("id"), previous.get("to_role"), current.get("from_role")),
                        where,
                    )
                )
    # P0：1 小时内未恢复升级客户项目负责人（验收标准第 4 条）
    p0 = [step for step in steps if step.get("level") == "P0" and step.get("trigger") == "unresolved"]
    hit = False
    for step in p0:
        try:
            threshold = minutes_of(step["threshold"])
        except (KeyError, PolicyError):
            continue
        if threshold == 60 and step.get("to_role") == "customer_project_lead":
            hit = True
    if not hit:
        findings.append(_finding("escalation.p0.customer_lead", "P0 缺少「1 小时未恢复升级客户项目负责人」步骤", "escalation"))
    # 升级方向必须提升权限层级
    authority = _role_authority(policy)
    for step in steps:
        source, target = step.get("from_role"), step.get("to_role")
        if source in authority and target in authority and authority[target] <= authority[source]:
            findings.append(
                _finding(
                    "escalation.authority",
                    "升级必须指向更高权限角色：%s(%s) -> %s(%s)" % (source, authority[source], target, authority[target]),
                    "escalation[%s]" % step.get("id"),
                )
            )
    # 全局无环检测（含同角色自环）
    graph: Dict[str, set] = {}
    for step in steps:
        source, target = step.get("from_role"), step.get("to_role")
        if source and target:
            graph.setdefault(source, set()).add(target)
    visiting: set = set()
    visited: set = set()

    def visit(node: str) -> bool:
        if node in visiting:
            return False
        if node in visited:
            return True
        visiting.add(node)
        for nxt in graph.get(node, ()):  # type: ignore[arg-type]
            if not visit(nxt):
                return False
        visiting.discard(node)
        visited.add(node)
        return True

    for node in list(graph):
        if not visit(node):
            findings.append(_finding("escalation.cycle", "升级路径存在环，涉及角色：%s" % node, "escalation"))
            break


def _check_tree(policy: Dict[str, Any], findings: List[Dict[str, str]]) -> None:
    tree = policy.get("decision_tree") or {}
    nodes = tree.get("nodes") or []
    axes = tree.get("axes") or {}
    ids = [node.get("id") for node in nodes]
    if len(ids) != len(set(ids)):
        findings.append(_finding("tree.node.duplicate", "决策树节点 id 重复", "decision_tree"))
    index = {node.get("id"): node for node in nodes}
    if tree.get("entry") not in index:
        findings.append(_finding("tree.entry", "决策树入口不存在", "decision_tree"))
        return
    for node in nodes:
        where = "tree[%s]" % node.get("id")
        if node.get("kind") == "question":
            axis = node.get("axis")
            if axis not in axes:
                findings.append(_finding("tree.axis", "未知维度：%r" % axis, where))
                continue
            branches = node.get("branches") or []
            for branch in branches:
                if branch.get("next") not in index:
                    findings.append(_finding("tree.branch.target", "分支指向不存在的节点：%r" % branch.get("next"), where))
            covered = {branch.get("when") for branch in branches}
            expected = set(axes[axis]["values"].keys())
            if covered != expected:
                findings.append(
                    _finding("tree.axis.incomplete", "维度 %s 取值未全覆盖，缺少 %r" % (axis, sorted(expected - covered)), where)
                )
        elif node.get("kind") == "level":
            if node.get("level") not in LEVEL_IDS:
                findings.append(_finding("tree.level", "叶子引用了未定义的级别：%r" % node.get("level"), where))
        else:
            findings.append(_finding("tree.kind", "未知节点类型：%r" % node.get("kind"), where))
    # 穷举所有维度组合，确认决策树是全域函数
    reachable = set()
    inputs_space = [{}]
    for axis in ("data_impact", "scope", "workaround"):
        values = list(axes.get(axis, {}).get("values", {}).keys())
        inputs_space = [dict(base, **{axis: value}) for base in inputs_space for value in values]
    undefined = 0
    for inputs in inputs_space:
        try:
            level, _ = walk_tree(policy, inputs)
            reachable.add(level)
        except PolicyError:
            undefined += 1
    if undefined:
        findings.append(_finding("tree.partial", "有 %d 个维度组合无法判定级别" % undefined, "decision_tree"))
    missing = [level for level in LEVEL_IDS if level not in reachable]
    if missing:
        findings.append(_finding("tree.level.unreachable", "以下级别无法由决策树得出：%r" % (missing,), "decision_tree"))


def _check_scenarios(policy: Dict[str, Any], scenarios: Dict[str, Any], findings: List[Dict[str, str]]) -> None:
    items = scenarios.get("scenarios") or []
    if len(items) != 12:
        findings.append(_finding("scenarios.count", "示例场景必须为 12 个，实际 %d" % len(items), "scenarios"))
    ids = [item.get("id") for item in items]
    if len(ids) != len(set(ids)):
        findings.append(_finding("scenarios.duplicate", "场景 id 重复", "scenarios"))
    per_level: Dict[str, int] = {level: 0 for level in LEVEL_IDS}
    for item in items:
        where = "scenarios[%s]" % item.get("id")
        level_id = item.get("level")
        if level_id not in LEVEL_IDS:
            findings.append(_finding("scenario.level", "未知级别：%r" % level_id, where))
            continue
        per_level[level_id] += 1
        inputs = item.get("inputs") or {}
        for axis in ("scope", "workaround", "data_impact"):
            allowed = policy["decision_tree"]["axes"][axis]["values"].keys()
            if inputs.get(axis) not in allowed:
                findings.append(_finding("scenario.input", "维度 %s 取值非法：%r" % (axis, inputs.get(axis)), where))
        try:
            result = evaluate_tree(policy, inputs)
        except PolicyError as exc:
            findings.append(_finding("scenario.tree", str(exc), where))
            continue
        if result["level"] != level_id:
            findings.append(
                _finding("scenario.mismatch", "决策树判定为 %s，场景标注为 %s" % (result["level"], level_id), where)
            )
        if item.get("decision_path") and item["decision_path"] != result["path"]:
            findings.append(
                _finding("scenario.path", "判定路径不一致：文档 %r，决策树 %r" % (item["decision_path"], result["path"]), where)
            )
        anchor = item.get("anchor_criterion")
        level = level_by_id(policy, level_id)
        if anchor not in level.get("criteria", []):
            findings.append(_finding("scenario.anchor", "判定依据不是该级别判定清单原文：%r" % anchor, where))
    for level_id, count in per_level.items():
        if count != 3:
            findings.append(_finding("scenarios.per_level", "%s 的场景数为 %d，应为 3" % (level_id, count), "scenarios"))


def check_docs(policy: Dict[str, Any], docs: Dict[str, str]) -> List[Dict[str, str]]:
    findings: List[Dict[str, str]] = []
    titles = role_titles(policy)
    for name, text in docs.items():
        for suspect in person_name_candidates(text, titles):
            findings.append(_finding("docs.person_name", "疑似人名参与角色表述：%s" % suspect, name))
        match = PLACEHOLDER_RE.search(text)
        if match:
            findings.append(_finding("docs.placeholder", "文档包含占位词：%s" % match.group(0), name))
        if "TODO" in text:
            findings.append(_finding("docs.placeholder", "文档包含 TODO", name))
    return findings


def validate(policy: Dict[str, Any], scenarios: Dict[str, Any]) -> List[Dict[str, str]]:
    findings: List[Dict[str, str]] = []
    _check_levels(policy, scenarios, findings)
    _check_roles(policy, findings)
    _check_times(policy, findings)
    _check_escalation(policy, findings)
    _check_tree(policy, findings)
    _check_scenarios(policy, scenarios, findings)
    return findings
