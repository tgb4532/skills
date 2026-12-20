"""按周组织需求与验收。工作区、暂存区和集成版本共用校验规则。"""
from __future__ import annotations

from datetime import date, timedelta
import re

PLAN = "docs/tasks/plan.json"


def check(ok, message):
    if not ok:
        raise ValueError(f"{PLAN} · {message}")


def ids(values, label, empty=False):
    check(isinstance(values, list) and (empty or values)
          and all(isinstance(v, str) and v.strip() for v in values), f"{label} 应为编号列表")
    check(len(values) == len(set(values)), f"{label} 有重复编号")
    return values


def rows(plan, key, fields):
    entries = plan.get(key)
    check(isinstance(entries, list), f"缺少 {key} 数组")
    result = {}
    for row in entries:
        check(isinstance(row, dict) and all(isinstance(row.get(k), str) and row[k].strip()
                                            for k in ("id", *fields)), f"{key} 缺少编号或 {fields}")
        check(row["id"] not in result, f"{key} 重复编号 {row['id']}")
        result[row["id"]] = row
    return result


def validate_plan(plan, members, scenes):
    """一项任务只有一个主责和一个需求。已归档记录不可重新进入排期。"""
    start = plan.get("start_date")
    if start is not None:
        try:
            check(date.fromisoformat(start).isoformat() == start, "开工日请用 YYYY-MM-DD")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{PLAN} · 开工日须为有效日期 YYYY-MM-DD 或 null") from exc
    cadence = plan.get("stages_per_week")
    check(isinstance(cadence, list) and cadence and all(type(n) is int and n > 0 for n in cadence),
          "stages_per_week 应逐周列出验收阶段数")
    stages = rows(plan, "stages", ("goal", "week", "test"))
    weeks = [f"W{i}" for i in range(1, len(cadence) + 1)]
    check(sum(cadence) == len(stages)
          and [s["week"] for s in stages.values()] == [w for w, n in zip(weeks, cadence) for _ in range(n)],
          "验收周次与每周的阶段数量不符")
    assigned = [v for key, s in stages.items() for v in ids(s.get("scenes"), key, empty=True)]
    check(assigned == [s["id"] for s in scenes], "场次须按剧本顺序完整覆盖一次")

    owners, tasks, archived = {}, {}, set()
    for m in members:
        for task in m["tasks"] + m.get("archived_tasks", []):
            code = task["id"]
            check(code not in owners, f"{code} 重复分配")
            owners[code] = m["id"]
        tasks.update((t["id"], t) for t in m["tasks"])
        archived.update(t["id"] for t in m.get("archived_tasks", []))
    baseline = set(ids(plan.get("baseline"), "历史交付", empty=True))
    check(baseline <= tasks.keys(), "历史交付含未知或已归档任务")
    for code in baseline:
        check(tasks[code]["status"] in ("done", "in_review"), f"{code} 不能当作历史交付")
    linked = set(baseline)
    requirements = rows(plan, "requirements", ("stage", "goal", "test"))
    for key, item in requirements.items():
        check(item["stage"] in stages, f"{key} 阶段不存在")
        for code in ids(item.get("tasks"), key):
            check(code in tasks, f"{key} 引用未知或已归档任务 {code}")
            check(code not in linked, f"{code} 重复安排")
            linked.add(code)
            task = tasks[code]
            check(task.get("priority") in ("P0", "P1", "P2"), f"{code} 优先级无效")
            check(task.get("milestone") in weeks and int(task["milestone"][1:]) <= int(stages[item["stage"]]["week"][1:]),
                  f"{code} 排期超出 {item['stage']} 的验收周")
    check(linked == tasks.keys(), "遗漏任务 " + "、".join(sorted(tasks.keys() - linked)))
    focus = plan.get("focus")
    check(isinstance(focus, dict) and set(focus) == {m["id"] for m in members}, "每人须有一个主攻项")
    for owner, code in focus.items():
        check((code is None and not any(owners[t] == owner for t in tasks.keys() - baseline)) or
              (isinstance(code, str) and code in tasks and code not in baseline and owners[code] == owner),
              f"{owner} 主攻项 {code} 不属于自己的有效排期")
    ideas = rows(plan, "ideas", ("goal", "reason"))
    check(not (ideas.keys() & (requirements.keys() | owners.keys())), "想法与已分配编号不能重复")
    for row in ideas.values():
        check("tasks" not in row, f"{row['id']} 未批准的想法不能派工")
    for key, change in rows(plan, "changes", ("summary",)).items():
        check(set(ids(change.get("tasks"), key)) <= tasks.keys() | archived, f"{key} 变更涉及未知任务")
    verified = plan.get("verified")
    check(isinstance(verified, dict) and verified.keys() <= stages.keys(), "无效的阶段验收记录")
    for key, proof in verified.items():
        check(isinstance(proof, dict) and isinstance(proof.get("commit"), str)
              and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", proof["commit"])
              and isinstance(proof.get("evidence"), str) and proof["evidence"].strip(),
              f"{key} 需要实测版本完整提交号和操作结果")
    return requirements


def brief(plan, data, signals=None, today=None):
    """只把正式提验送入待验列表。分支自报只补充开发情况，不能修改验收结果。"""
    requirements = validate_plan(plan, data["members"], data["scenes"])
    links = {t: r for r in requirements.values() for t in r["tasks"]}
    confirmed = {s["id"] for s in data["scenes"] if s["status"] == "done"}
    submitted = {r["id"] for r in data["changes"]}
    approved = {r["id"] for r in data.get("approved", [])}
    start = date.fromisoformat(plan["start_date"]) if plan.get("start_date") else None
    today = today or date.today()
    result = {"source": data["source"], "start_date": plan.get("start_date"),
              "stages": [], "people": [], "risks": [], "pending": sorted(submitted),
              "approved": sorted(approved), "scenes_done": len(confirmed), "scenes": len(data["scenes"])}
    done = {t["id"] for m in data["members"] for t in m["tasks"] if t["status"] == "done"}
    for stage in plan["stages"]:
        key = stage["id"]
        missing = [s for s in stage["scenes"] if s not in confirmed]
        left = [code for code, r in links.items() if r["stage"] == key and code not in done]
        # 模块交付、逐场验收与完整版本实测互不代替。
        passed = not missing and not left and key in plan["verified"]
        result["stages"].append(dict(stage, missing=missing, remaining=left, passed=passed))
    for m in data["members"]:
        who = m["id"]
        work = []
        for task in m["tasks"]:
            code = task["id"]
            if code in done or code not in links:
                continue
            req = links[code]
            row = (signals or {}).get(code, task)
            state = row["status"]
            if code in approved:
                status = "通过待合入"
            elif code in submitted:
                status = "待验收"
            elif state == "blocked" and code not in data.get("resolved_blockers", {}):
                status = "需要协助"
                result["risks"].append(f"{code} · {row['blocked_by']}")
            elif state == "in_progress":
                status = "开发中"
            elif code in data.get("returned_tasks", []):
                status = "待修改"
            else:
                status = "已安排"
            week = task["milestone"]
            deadline = start + timedelta(days=7 * int(week[1:]) - 1) if start else None
            if deadline and today > deadline and code not in submitted | approved:
                result["risks"].append(f"{code} · 已过第 {week[1:]} 周，尚未交付")
            work.append(dict(id=code, title=task["title"], week=week, priority=task["priority"],
                             due=deadline.isoformat() if deadline else None, status=status,
                             requirement=req["id"], stage=req["stage"], test=req["test"],
                             step=task.get("note") or req["test"]))
        work.sort(key=lambda t: (t["status"] in ("待验收", "通过待合入"),
                                t["id"] != plan["focus"][who], int(t["week"][1:]), t["priority"], t["id"]))
        my_codes = {t["id"] for t in m["tasks"] + m.get("archived_tasks", [])}
        changes = [c["summary"] for c in plan["changes"] if my_codes.intersection(c["tasks"])]
        result["people"].append(dict(id=who, name=m["name"].split("（")[0], work=work, changes=changes))
    return result


def display(report, member=None):
    """默认只显示每人一行。学生按自己的编号查看具体操作。"""
    if not member:
        print(report["source"])
        print(f"剧情实测通过 {report['scenes_done']}/{report['scenes']} 场 · 待验 {len(report['pending'])} 项"
              f" · 通过待合入 {len(report['approved'])} 项")
        stage = next((s for s in report["stages"] if not s["passed"]), None)
        print(f"下一次验收 · {stage['goal']}" if stage else "所有阶段已通过，发版另批")
    for person in report["people"]:
        if member and member != person["id"]:
            continue
        if not person["work"]:
            print(person["name"], "排期内工作已完成")
            continue
        t = person["work"][0]
        due = t["due"] or f"第 {t['week'][1:]} 周"
        print(f"{person['name']} · {t['id']} {t['title']} · {t['status']} · {due}")
        if member:
            print("本步", t["step"])
            if t["step"] != t["test"]:
                print("整体验收", t["test"])
            if person["changes"]:
                print("最近调整", person["changes"][-1])
            for w in sorted({x["week"] for x in person["work"]}, key=lambda v: int(v[1:])):
                codes = [x["id"] for x in person["work"] if x["week"] == w]
                if codes:
                    print(f"第 {w[1:]} 周", "、".join(codes))
    if not member:
        for risk in report["risks"]:
            print("需跟进", risk)
