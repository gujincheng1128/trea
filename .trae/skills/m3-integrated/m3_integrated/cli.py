"""命令行接口"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import M3Integrated


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="m3-integrated", description="m3 四大能力一体化技能")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("init", help="初始化工作区")

    p_code = sub.add_parser("code", help="编写功能")
    p_code.add_argument("--task", required=True)
    p_code.add_argument("--language", default="python")

    p_debug = sub.add_parser("debug", help="调试")
    p_debug.add_argument("--error", required=True)
    p_debug.add_argument("--max-retries", type=int, default=10)

    p_remember = sub.add_parser("remember", help="写入记忆")
    p_remember.add_argument("--content", required=True)
    p_remember.add_argument("--tags", default="")
    p_remember.add_argument("--project", default="")

    p_recall = sub.add_parser("recall", help="查询记忆")
    p_recall.add_argument("query")
    p_recall.add_argument("--k", type=int, default=5)

    p_dream = sub.add_parser("dream", help="梦境巩固")
    p_dream.add_argument("--consolidate", action="store_true")

    p_evolve = sub.add_parser("evolve", help="系统进化")
    p_evolve.add_argument("--task", required=True)
    p_evolve.add_argument("--rounds", type=int, default=3)

    sub.add_parser("selftest", help="冒烟测试")

    p_run = sub.add_parser("run", help="运行完整闭环")
    p_run.add_argument("--task", required=True)
    p_run.add_argument("--language", default="python")
    p_run.add_argument("--no-tdd", action="store_true")
    p_run.add_argument("--no-remember", action="store_true")
    p_run.add_argument("--no-consolidate", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    m3 = M3Integrated()

    if args.command == "init":
        m3.init()
    elif args.command == "code":
        m3.coding.implement(args.task, language=args.language)
    elif args.command == "debug":
        m3.debug.fix_loop(max_rounds=args.max_retries)
    elif args.command == "remember":
        from .memory import MemoryEntry
        tags = [t for t in args.tags.split(",") if t]
        entry = MemoryEntry(layer="HOT", content=args.content, tags=tags, project=args.project)
        m3.memory.store(entry)
        print(f"[m3-integrated] 已写入 HOT 记忆：{args.content[:30]}...")
    elif args.command == "recall":
        results = m3.memory.recall(args.query, k=args.k)
        for r in results:
            print(f"[{r.get('layer')}] {r.get('content')} (score={r.get('score', 0):.1f})")
    elif args.command == "dream":
        m3.memory.dream()
    elif args.command == "evolve":
        m3.evolution.check_and_evolve(args.task)
    elif args.command == "selftest":
        m3.selftest()
    elif args.command == "run":
        result = m3.run(
            task=args.task,
            language=args.language,
            tdd=not args.no_tdd,
            remember=not args.no_remember,
            consolidate=not args.no_consolidate,
        )
        print(f"[m3-integrated] 结果：{result.state}")
        print(f"  文件：{result.files}")
        print(f"  记忆写入：{result.memory_written}")
        print(f"  报告：{result.report_path}")
    else:
        parser.print_help()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
