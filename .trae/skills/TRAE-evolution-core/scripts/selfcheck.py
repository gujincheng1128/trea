"""Source-level anti-regression gate (shortvideo-studio pattern).

Checks documentation/code consistency and forbids known-bad patterns.
Run: python scripts/selfcheck.py [--root PATH] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import __version__  # noqa: E402

FORBIDDEN_PATTERNS = {
    "bare_except": re.compile(r"except\s*:"),
    "swallow_all": re.compile(r"except\s+Exception\s*:\s*(?:pass|\.\.\.)\s*$", re.MULTILINE),
    "shell_true": re.compile(r"shell\s*=\s*True"),
    "hardcoded_drive": re.compile(r"[\"'][A-Za-z]:\\\\[^\"']+[\"']"),
}

VERSION_RE = re.compile(r"^version:\s*[\"']?([\d.]+)", re.MULTILINE)
CHANGELOG_RE = re.compile(r"^##\s*\[?v?([\d.]+)", re.MULTILINE)
PY = Path(__file__).resolve().parent.parent


def check(root: Path) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    skill_md = root / "SKILL.md"
    skill_text = skill_md.read_text(encoding="utf-8") if skill_md.exists() else ""
    found_version = VERSION_RE.search(skill_text)
    version_ok = bool(found_version and found_version.group(1) == __version__)
    checks.append({"name": "version_consistency", "ok": version_ok,
                   "detail": f"core={__version__} skillmd={found_version.group(1) if found_version else 'missing'}"})

    changelog = root / "docs" / "CHANGELOG.md"
    change_text = changelog.read_text(encoding="utf-8") if changelog.exists() else ""
    versions = CHANGELOG_RE.findall(change_text)
    log_ok = bool(versions and versions[0] == __version__)
    checks.append({"name": "changelog_head", "ok": log_ok, "detail": f"head={versions[0] if versions else 'none'}"})

    core_dir = root / "core"
    py_files = sorted(core_dir.glob("*.py")) if core_dir.exists() else []
    forbidden_hits: List[str] = []
    for path in py_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for label, pattern in FORBIDDEN_PATTERNS.items():
            for match in pattern.finditer(text):
                line = text[: match.start()].count("\n") + 1
                forbidden_hits.append(f"{path.name}:{line}:{label}")
    checks.append({"name": "forbidden_patterns", "ok": not forbidden_hits,
                   "detail": "; ".join(forbidden_hits) if forbidden_hits else "clean"})

    required_modules = 17
    actual_modules = len([p for p in py_files if p.name != "__pycache__"])
    checks.append({"name": "module_count", "ok": actual_modules >= required_modules,
                   "detail": f"expected>={required_modules} actual={actual_modules}"})

    failed = [c for c in checks if not c["ok"]]
    return {"failed": len(failed), "checks": checks, "version": __version__}


def preflight(root: Path) -> Dict[str, Any]:
    """Environment preflight (SOP #8/#9): config file safety gates present.

    Returns a check-style dict; never mutates state. Idempotent and poll-safe.
    """
    checks: List[Dict[str, Any]] = []
    config_path = root / "config.yaml"
    config_ok = config_path.exists()
    if config_ok:
        text = config_path.read_text(encoding="utf-8")
        safety_ok = "safety:" in text and "credits_confirmed" in text
        checks.append({"name": "safety_gate_declared", "ok": safety_ok,
                       "detail": "credits_confirmed present" if safety_ok else "missing safety.credits_confirmed"})
    else:
        checks.append({"name": "config_file", "ok": False, "detail": "config.yaml missing"})
    tests_ok = (root / "tests").is_dir() and len(list((root / "tests").glob("test_*.py"))) >= 1
    checks.append({"name": "tests_present", "ok": tests_ok, "detail": "test files found" if tests_ok else "no tests"})
    failed = sum(1 for c in checks if not c["ok"])
    return {"failed": failed, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(PY))
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--doctor", action="store_true", help="include environment preflight")
    parser.add_argument("--preflight", action="store_true", help="alias of --doctor")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    report = check(root)
    all_checks: List[Dict[str, Any]] = list(report["checks"])
    failed_total = int(report["failed"])
    if args.doctor or args.preflight:
        pre = preflight(root)
        all_checks += list(pre["checks"])
        failed_total += int(pre["failed"])
    report["checks"] = all_checks
    report["failed"] = failed_total
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"TRAE-evolution-core selfcheck v{report['version']}")
        for item in all_checks:
            flag = "OK  " if item.get("ok") else "FAIL"
            print(f"  [{flag}] {item.get('name')}: {item.get('detail')}")
        print(f"failed={failed_total}")
    return 1 if failed_total else 0


if __name__ == "__main__":
    raise SystemExit(main())
