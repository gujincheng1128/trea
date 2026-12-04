"""__main__.py - python -m ai_coding_pipeline 的 CLI 入口。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .pipeline import Pipeline
from .selfcheck import format_selfcheck, run_selfcheck


def _ensure_utf8() -> None:
    """Windows GBK 控制台下强制 UTF-8，避免中文输出崩溃。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            reconfigure = getattr(stream, "reconfigure", None)
            if reconfigure:
                reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _load_acceptance(value: str | None) -> dict[str, Any] | None:
    """接受 JSON 字面量或 JSON 文件路径。"""
    if not value:
        return None
    candidate = Path(value)
    if candidate.exists():
        loaded = json.loads(candidate.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else None
    loaded = json.loads(value)
    return loaded if isinstance(loaded, dict) else None


def _emit(data: dict[str, Any]) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    """构造五个子命令 + selftest 的解析器。"""
    parser = argparse.ArgumentParser(
        prog="ai-coding-pipeline",
        description="AI 编码流水线：init / code / debug / accept / report",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="初始化项目骨架")
    p_init.add_argument("--path", default="./my-project", help="项目目录")

    p_code = sub.add_parser("code", help="按任务生成真实代码与测试")
    p_code.add_argument("--task", required=True, help="功能描述")
    p_code.add_argument("--language", default="python", help="语言，当前仅 python")
    p_code.add_argument("--path", default="./my-project", help="项目目录")
    p_code.add_argument("--no-tdd", action="store_true", help="不生成测试文件")
    p_code.add_argument("--acceptance", help="门禁配置 JSON 文件或字面量")

    p_debug = sub.add_parser("debug", help="错误分类诊断或指数退避重试")
    p_debug.add_argument("--error", default="", help="错误文本")
    p_debug.add_argument("--path", default="./my-project", help="项目目录")
    p_debug.add_argument("--max-retries", type=int, default=5, help="最大尝试次数")
    p_debug.add_argument("--cmd", nargs=argparse.REMAINDER, help="要重试的命令（放在最后）")

    p_accept = sub.add_parser("accept", help="执行 ruff/mypy/pytest/覆盖率门禁")
    p_accept.add_argument("--path", default="./my-project", help="项目目录")
    p_accept.add_argument("--spec", help="门禁配置 JSON 文件")

    p_report = sub.add_parser("report", help="导出 Markdown 验收报告")
    p_report.add_argument("--path", default="./my-project", help="项目目录")
    p_report.add_argument("--output", help="输出路径，默认 <path>/acceptance-report.md")

    sub.add_parser("selftest", help="真实能力自检（生成→测试→门禁拦截）")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI 主入口。"""
    _ensure_utf8()
    args = build_parser().parse_args(argv)

    if args.command == "selftest":
        report = run_selfcheck()
        print(format_selfcheck(report))
        return 0 if report["passed"] else 1

    pipeline = Pipeline(args.path)

    if args.command == "init":
        _emit(dict(pipeline.init()))
        return 0

    if args.command == "code":
        result = pipeline.code(
            task=args.task,
            language=args.language,
            tdd=not args.no_tdd,
            acceptance=_load_acceptance(args.acceptance),
        )
        _emit(dict(result))
        return 0 if result["state"] != "risk" else 1

    if args.command == "debug":
        if args.cmd:
            result = pipeline.debug(command=args.cmd, max_retries=args.max_retries)
        else:
            result = pipeline.debug(error=args.error, max_retries=args.max_retries)
        _emit(dict(result))
        return 0 if result["success"] else 1

    if args.command == "accept":
        result = pipeline.accept(spec=args.spec)
        _emit(dict(result))
        return 0 if result["passed"] else 1

    if args.command == "report":
        result = pipeline.report(output=args.output)
        _emit(dict(result))
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
