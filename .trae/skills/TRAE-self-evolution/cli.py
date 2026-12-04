# -*- coding: utf-8 -*-
"""命令行入口：不依赖任何第三方库，便于在任意 Agent 终端直接调用。"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from typing import Any, Dict, List, Optional

from unified_evo import __version__, Engine
from unified_evo.types import MemoryLevel, SkillSpec

GLOBAL = argparse.ArgumentParser(add_help=False)
GLOBAL.add_argument("--home", help="数据目录（默认 ~/.trae-cn/self-evolution）")
GLOBAL.add_argument("--config", help="配置文件路径（yaml/json）")
GLOBAL.add_argument("--json", action="store_true", help="以 JSON 输出")


def _print(data: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, (dict, list)):
                print(f"{key}: {json.dumps(value, ensure_ascii=False, default=str)}")
            else:
                print(f"{key}: {value}")
    elif isinstance(data, list):
        for item in data:
            print(json.dumps(item, ensure_ascii=False, default=str))
    else:
        print(data)


def _engine(args) -> Engine:
    return Engine(home=args.home, config_path=args.config)


# ----------------------------------------------------------------------
def cmd_run(args) -> int:
    engine = _engine(args)
    try:
        report = engine.run_task(args.task, args.domain)
    finally:
        engine.close()
    if args.json:
        _print({"summary": report.summary(), "report": _report_dict(report)}, True)
    else:
        summary = report.summary()
        print(f"[{summary['task_id']}] {summary['scene']} / {summary['complexity']}")
        print(f"成功={summary['success']} 质量分={summary['score']} 等级={summary['grade']} "
              f"复用={summary['reused']} 沉淀={summary['deposited']}")
        print(f"触发分={summary['trigger_score']} 进化={summary['evolutions']} "
              f"耗时={summary['total_ms']}ms")
        print("\n--- 输出 ---")
        print(report.execution.output[:2000])
        if report.reflection.suggestions:
            print("\n--- 改进建议 ---")
            for item in report.reflection.suggestions[:6]:
                print(f"- {item}")
    return 0


def _report_dict(report) -> Dict[str, Any]:
    return {
        "task_id": report.task_id,
        "observation": report.observation.to_dict(),
        "reuse": vars(report.reuse),
        "execution": {k: v for k, v in vars(report.execution).items() if k != "output"},
        "score": vars(report.reflection.score),
        "reflection": {k: v for k, v in vars(report.reflection).items() if k != "score"},
        "deposit": vars(report.deposit),
        "trigger": report.trigger,
        "evolutions": report.evolutions,
        "timings_ms": report.timings_ms,
    }


def cmd_evolve(args) -> int:
    engine = _engine(args)
    try:
        report = engine.evolve(args.level, force=args.force)
    finally:
        engine.close()
    data = report.to_dict()
    if args.json:
        _print(data, True)
    else:
        print(f"层级={report.level} 触发={report.triggered} 耗时={report.duration_ms}ms")
        for action in report.actions:
            print(f"+ {action}")
        for reason in report.reasons:
            print(f"- {reason}")
        if report.skills_created:
            print(f"新技能: {', '.join(report.skills_created)}")
    return 0


def cmd_status(args) -> int:
    engine = _engine(args)
    try:
        data = engine.status()
    finally:
        engine.close()
    _print(data, args.json)
    return 0


def cmd_skills(args) -> int:
    engine = _engine(args)
    try:
        manager = engine.skills
        if args.action == "list":
            data = manager.list(args.domain)
        elif args.action == "show":
            data = {"name": args.name, "content": manager.read(args.name)}
        elif args.action == "search":
            data = manager.search(args.query or "")
        elif args.action == "delete":
            data = {"deleted": args.name, "trash": manager.delete(args.name)}
        elif args.action == "patch":
            data = manager.patch(args.name, args.old, args.new, args.reason or "")
        elif args.action == "create":
            spec = SkillSpec(name=args.name, description=args.description or "",
                             steps=args.step or [], domain=args.domain or "general",
                             tags=args.tag or [])
            data = manager.create(spec)
        else:
            data = manager.stats()
    finally:
        engine.close()
    _print(data, args.json)
    return 0


def cmd_memory(args) -> int:
    engine = _engine(args)
    try:
        if args.action == "add":
            result = engine.memory.add(args.text, MemoryLevel(args.level),
                                       args.category or "experience", importance=args.importance)
            _print(result, args.json)
        elif args.action == "search":
            hits = [h.to_dict() for h in engine.memory.recall(args.query, args.top_k)]
            _print(hits, args.json)
        elif args.action == "consolidate":
            _print(engine.memory.consolidate(), args.json)
        elif args.action == "recent":
            _print(engine.memory.recent(args.top_k), args.json)
        else:
            _print(engine.memory.stats(), args.json)
    finally:
        engine.close()
    return 0


def cmd_trigger(args) -> int:
    engine = _engine(args)
    try:
        trigger = engine.trigger
        if args.record_error:
            trigger.record_error(args.record_error)
        if args.add_gap:
            trigger.record_gap(args.add_gap)
        if args.resolve:
            trigger.resolve_gap(args.resolve)
        if args.check:
            trigger.mark_checked()
        if args.perf is not None:
            trigger.update_performance(args.perf, args.baseline)
        _print(trigger.status(), args.json)
    finally:
        engine.close()
    return 0


def cmd_llm(args) -> int:
    engine = _engine(args)
    try:
        if args.action == "probe":
            _print(engine.llm.probe(), args.json)
        else:
            _print({"available": engine.llm.available, "stats": engine.llm.stats.to_dict()},
                   args.json)
    finally:
        engine.close()
    return 0


def cmd_verify(args) -> int:
    """在临时目录做端到端自检，不触碰真实数据。"""
    checks: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="use_verify_") as tmp:
        engine = Engine(home=tmp)
        try:
            first = engine.run_task("修复 Python 语法错误")
            second = engine.run_task("修复 Python 语法错误")
            checks.append({"name": "pipeline", "ok": bool(first.execution.output)})
            checks.append({"name": "scoring", "ok": 0 <= first.reflection.score.total <= 100})
            checks.append({"name": "memory_write", "ok": engine.memory.warm.count() >= 1})
            checks.append({"name": "reuse", "ok": second.reuse.matched})
            checks.append({"name": "fts", "ok": engine.memory.warm.fts_enabled})
            checks.append({"name": "skill_manager", "ok": isinstance(engine.skills.stats(), dict)})
            checks.append({"name": "trajectory", "ok": engine.trajectories.stats()["records"] >= 2})
            evolve = engine.evolve("L2", force=True)
            checks.append({"name": "evolver", "ok": isinstance(evolve.to_dict(), dict)})
            checks.append({"name": "trigger", "ok": 0 <= engine.trigger.status()["score"] <= 100})
        finally:
            engine.close()
    failed = [c for c in checks if not c["ok"]]
    _print({"version": __version__, "passed": len(checks) - len(failed),
            "failed": len(failed), "checks": checks}, args.json)
    return 1 if failed else 0


def cmd_config(args) -> int:
    engine = _engine(args)
    try:
        data = {"home": str(engine.config.home), "path": str(engine.config.path or "(defaults)"),
                "version": engine.config.get("version")}
    finally:
        engine.close()
    _print(data, args.json)
    return 0


# ----------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trea-evo", description=f"TREA-self-evolution v{__version__} CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", parents=[GLOBAL], help="执行一次六层闭环任务")
    run.add_argument("task")
    run.add_argument("--domain")
    run.set_defaults(func=cmd_run)

    evolve = sub.add_parser("evolve", parents=[GLOBAL], help="触发指定层级进化")
    evolve.add_argument("--level", default="L2", choices=["L1", "L2", "L3"])
    evolve.add_argument("--force", action="store_true")
    evolve.set_defaults(func=cmd_evolve)

    status = sub.add_parser("status", parents=[GLOBAL], help="查看引擎状态")
    status.set_defaults(func=cmd_status)

    skills = sub.add_parser("skills", parents=[GLOBAL], help="技能库操作")
    skills.add_argument("action", nargs="?", default="stats",
                        choices=["list", "show", "search", "delete", "patch", "create", "stats"])
    skills.add_argument("name", nargs="?")
    skills.add_argument("--query")
    skills.add_argument("--old")
    skills.add_argument("--new")
    skills.add_argument("--reason")
    skills.add_argument("--description")
    skills.add_argument("--domain")
    skills.add_argument("--step", action="append")
    skills.add_argument("--tag", action="append")
    skills.set_defaults(func=cmd_skills)

    memory = sub.add_parser("memory", parents=[GLOBAL], help="记忆操作")
    memory.add_argument("action", nargs="?", default="stats",
                        choices=["add", "search", "consolidate", "recent", "stats"])
    memory.add_argument("text", nargs="?")
    memory.add_argument("--query")
    memory.add_argument("--level", default="warm", choices=["frozen", "hot", "warm"])
    memory.add_argument("--category")
    memory.add_argument("--importance", type=float, default=0.5)
    memory.add_argument("--top-k", type=int, default=5)
    memory.set_defaults(func=cmd_memory)

    trigger = sub.add_parser("trigger", parents=[GLOBAL], help="触发信号管理")
    trigger.add_argument("--record-error", nargs="?", const="manual")
    trigger.add_argument("--add-gap", type=int)
    trigger.add_argument("--resolve", type=int)
    trigger.add_argument("--perf", type=float)
    trigger.add_argument("--baseline", type=float)
    trigger.add_argument("--check", action="store_true", help="标记一次主动检查")
    trigger.set_defaults(func=cmd_trigger)

    llm = sub.add_parser("llm", parents=[GLOBAL], help="LLM 配置探测")
    llm.add_argument("action", nargs="?", default="stats", choices=["stats", "probe"])
    llm.set_defaults(func=cmd_llm)

    verify = sub.add_parser("verify", parents=[GLOBAL], help="临时目录端到端自检")
    verify.set_defaults(func=cmd_verify)

    config = sub.add_parser("config", parents=[GLOBAL], help="显示配置解析结果")
    config.set_defaults(func=cmd_config)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        print("已中断", file=sys.stderr)
        return 130
    except Exception as exc:
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "error": str(exc),
                              "type": type(exc).__name__}, ensure_ascii=False))
        else:
            print(f"错误: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
