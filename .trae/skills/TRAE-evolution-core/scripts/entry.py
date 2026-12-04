"""CLI entry: verify / run / doctor / evolve / dream / guard / pack / check.

Every command emits structured JSON on stdout, errors on stderr, exit code 0/1.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import Config, Engine  # noqa: E402


def _workspace(path: str | None) -> Path:
    return Path(path).expanduser().resolve() if path else (ROOT / ".workspace")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="longer-evo")
    parser.add_argument("--workspace", "-w", default=None)
    parser.add_argument("--config", "-c", default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    p_verify = sub.add_parser("verify", help="evaluate acceptance criteria")
    p_verify.add_argument("--criteria", required=True, help="JSON file with a criteria list")
    p_verify.add_argument("--text", default="")

    p_run = sub.add_parser("run", help="run six-stage closed loop")
    p_run.add_argument("--task", required=True)
    p_run.add_argument("--criteria", default="[]")
    p_run.add_argument("--task-id", default=None)
    p_run.add_argument("--no-resume", action="store_true")

    sub.add_parser("doctor", help="health report")
    sub.add_parser("preflight", help="safety preflight gate (fail-fast with fixes)")
    sub.add_parser("dream", help="DCP memory consolidation")

    p_evolve = sub.add_parser("evolve", help="GEPA prompt optimisation")
    p_evolve.add_argument("--prompt", required=True)

    p_guard = sub.add_parser("guard", help="constitution risk check")
    p_guard.add_argument("--text", required=True)

    p_pack = sub.add_parser("pack", help="4-channel packaging")
    p_pack.add_argument("--source", required=True)
    p_pack.add_argument("--output", required=True)
    p_pack.add_argument("--channels", default="bytecode,jit,static,pack")

    sub.add_parser("check", help="source-level selfcheck")

    args = parser.parse_args(argv)

    try:
        config = Config.load(Path(args.config)) if args.config else Config()
        engine = Engine(_workspace(args.workspace), config)

        if args.command == "verify":
            criteria = json.loads(Path(args.criteria).read_text(encoding="utf-8"))
            result: Any = engine.verify(criteria, args.text)
        elif args.command == "run":
            criteria = json.loads(args.criteria) if args.criteria.strip().startswith("[") else json.loads(
                Path(args.criteria).read_text(encoding="utf-8")
            )
            result = engine.run_task(
                args.task, criteria, lambda task: task, task_id=args.task_id, resume=not args.no_resume
            ).to_dict()
        elif args.command == "doctor":
            result = engine.doctor()
        elif args.command == "preflight":
            result = engine.preflight()
        elif args.command == "dream":
            result = engine.dream()
        elif args.command == "evolve":
            result = engine.evolve(args.prompt)
        elif args.command == "guard":
            result = engine.guard(args.text)
        elif args.command == "pack":
            result = engine.packaging.run_all(
                Path(args.source).resolve(),
                Path(args.output).resolve(),
                [c.strip() for c in args.channels.split(",") if c.strip()],
            ).to_dict()
        elif args.command == "check":
            from selfcheck import check

            result = check(ROOT)
        else:  # pragma: no cover - argparse enforces choice
            parser.error("unknown command")
            return 2
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        if args.command in ("verify", "preflight"):
            return int(result.get("exit_code", 0))
        return 0 if not (isinstance(result, dict) and result.get("failed")) else 1
    except Exception as exc:  # noqa: BLE001 - CLI boundary: always emit JSON error
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
