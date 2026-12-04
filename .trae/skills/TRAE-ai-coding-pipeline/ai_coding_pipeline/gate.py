"""gate.py - 真实验收门禁：ruff / mypy / pytest / 覆盖率。

全部通过 sys.executable -m 调用，不依赖外部 PATH，规避 Windows
工具体安装到 Scripts 目录但不在 PATH 的环境问题。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def _run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> tuple[bool, str]:
    """在指定项目目录执行命令，返回 (是否成功, 合并输出)。"""
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            check=False,
        )
        output = (result.stdout or "") + (result.stderr or "")
        return result.returncode == 0, output.strip()
    except FileNotFoundError:
        return False, f"命令不存在: {cmd}"
    except subprocess.TimeoutExpired:
        return False, f"命令超时(180s): {cmd}"
    except OSError as exc:
        return False, f"执行失败: {exc}"


def run_gate(project_path: str | Path, acceptance: dict[str, Any] | None = None) -> dict[str, Any]:
    """按配置执行验收门禁。

    Args:
        project_path: 项目根目录，需含 src/ 与 tests/。
        acceptance: 例如 {"ruff": True, "mypy": True, "pytest": True, "coverage": 80}。

    Returns:
        {"passed": bool, "checks": {名称: {"passed": bool, "output": str}}}
    """
    acceptance = acceptance or {}
    root = Path(project_path).resolve()
    checks: dict[str, dict[str, Any]] = {}
    passed = True

    env = os.environ.copy()
    src_path = str(root / "src")
    env["MYPYPATH"] = src_path + os.pathsep + env.get("MYPYPATH", "")

    if acceptance.get("ruff"):
        ok, out = _run([sys.executable, "-m", "ruff", "check", "src", "tests"], root, env)
        checks["ruff"] = {"passed": ok, "output": out[-1200:]}
        passed = passed and ok

    if acceptance.get("mypy"):
        ok, out = _run([sys.executable, "-m", "mypy", "src", "tests"], root, env)
        checks["mypy"] = {"passed": ok, "output": out[-1200:]}
        passed = passed and ok

    if acceptance.get("pytest"):
        coverage = acceptance.get("coverage", 0)
        try:
            threshold = int(coverage)
        except (TypeError, ValueError):
            threshold = 0
        cmd = [sys.executable, "-m", "pytest", "tests", "-q"]
        if threshold > 0:
            cmd.extend(["--cov=src", f"--cov-fail-under={threshold}"])
        ok, out = _run(cmd, root, env)
        checks["pytest"] = {"passed": ok, "output": out[-1200:]}
        passed = passed and ok

    return {"passed": passed, "checks": checks}
