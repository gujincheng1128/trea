"""selftest.py - 兼容入口，真实自检逻辑在 ai_coding_pipeline.selfcheck。"""
import sys
from pathlib import Path

_skill_dir = str(Path(__file__).resolve().parent)
if _skill_dir not in sys.path:
    sys.path.insert(0, _skill_dir)

from ai_coding_pipeline.selfcheck import format_selfcheck, run_selfcheck

if __name__ == "__main__":
    report = run_selfcheck()
    print(format_selfcheck(report))
    sys.exit(0 if report["passed"] else 1)
