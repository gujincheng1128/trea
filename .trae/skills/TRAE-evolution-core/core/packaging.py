"""4-channel packaging pipeline (v6 gap fill): bytecode -> JIT -> static -> exe.

Shell=False everywhere, explicit timeouts, toolchain probe, no path hardcoding.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import Config
from .types import PackError
from .utils import sanitize_text


@dataclass
class ChannelResult:
    name: str
    success: bool
    detail: str = ""
    elapsed_ms: float = 0.0
    artifacts: List[str] = field(default_factory=list)


@dataclass
class PackReport:
    results: List[ChannelResult] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(r.success for r in self.results)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "channels": [r.__dict__ for r in self.results],
        }


class CompilePipeline:
    def __init__(self, config: Config, timeout: int = 300):
        self.config = config
        self.timeout = timeout

    def check_toolchain(self) -> Dict[str, bool]:
        return {
            "python": bool(sys.executable),
            "numba": self._has_module("numba"),
            "nuitka": shutil.which("nuitka") is not None,
            "pyinstaller": shutil.which("pyinstaller") is not None,
        }

    @staticmethod
    def _has_module(name: str) -> bool:
        import importlib.util

        try:
            return importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            return False

    def _run(self, argv: List[str], cwd: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            argv,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=self.timeout,
            shell=False,
            check=False,
        )

    def bytecode(self, source: Path) -> ChannelResult:
        start = time.monotonic()
        target = source if source.is_dir() else source.parent
        try:
            if source.is_dir():
                proc = self._run([sys.executable, "-m", "compileall", "-q", str(source)], target)
            else:
                proc = self._run(
                    [sys.executable, "-c", f"import py_compile; py_compile.compile({str(source)!r}, doraise=True)"],
                    target,
                )
            ok = proc.returncode == 0
            return ChannelResult("bytecode", ok, sanitize_text(proc.stderr)[:300] if not ok else "ok", (time.monotonic() - start) * 1000)
        except (OSError, subprocess.SubprocessError) as exc:
            return ChannelResult("bytecode", False, sanitize_text(str(exc)), (time.monotonic() - start) * 1000)

    def jit(self, source: Path) -> ChannelResult:
        start = time.monotonic()
        if sys.implementation.name == "pypy":
            return ChannelResult("jit", True, "pypy runtime", (time.monotonic() - start) * 1000)
        text = ""
        if source.is_file():
            try:
                text = source.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
        if not self.check_toolchain()["numba"] or "@jit" not in text and "@njit" not in text:
            return ChannelResult("jit", True, "skipped: no numba/jit markers", (time.monotonic() - start) * 1000)
        try:
            proc = self._run([sys.executable, "-m", "numba", "--help"], source.parent)
            return ChannelResult("jit", proc.returncode == 0, "numba available", (time.monotonic() - start) * 1000)
        except (OSError, subprocess.SubprocessError) as exc:
            return ChannelResult("jit", False, sanitize_text(str(exc)), (time.monotonic() - start) * 1000)

    def static(self, source: Path, output_dir: Path) -> ChannelResult:
        start = time.monotonic()
        if not shutil.which("nuitka"):
            return ChannelResult("static", True, "skipped: nuitka not installed", (time.monotonic() - start) * 1000)
        output_dir.mkdir(parents=True, exist_ok=True)
        try:
            proc = self._run(
                ["nuitka", "--standalone", "--onefile", f"--output-dir={output_dir}", str(source)],
                source.parent,
            )
            ok = proc.returncode == 0
            return ChannelResult("static", ok, sanitize_text(proc.stderr)[:300] if not ok else "ok", (time.monotonic() - start) * 1000)
        except (OSError, subprocess.SubprocessError) as exc:
            return ChannelResult("static", False, sanitize_text(str(exc)), (time.monotonic() - start) * 1000)

    def pack(self, source: Path, output_dir: Path) -> ChannelResult:
        start = time.monotonic()
        if not shutil.which("pyinstaller"):
            return ChannelResult("pack", True, "skipped: pyinstaller not installed", (time.monotonic() - start) * 1000)
        output_dir.mkdir(parents=True, exist_ok=True)
        try:
            proc = self._run(
                ["pyinstaller", "--onefile", "--clean", f"--distpath={output_dir}", str(source)],
                source.parent,
            )
            ok = proc.returncode == 0
            artifacts = [str(p) for p in output_dir.glob("*") if p.is_file()] if ok else []
            return ChannelResult("pack", ok, sanitize_text(proc.stderr)[:300] if not ok else "ok", (time.monotonic() - start) * 1000, artifacts)
        except (OSError, subprocess.SubprocessError) as exc:
            return ChannelResult("pack", False, sanitize_text(str(exc)), (time.monotonic() - start) * 1000)

    def run_all(
        self,
        source: Path,
        output_dir: Path,
        channels: Optional[List[str]] = None,
    ) -> PackReport:
        if not source.exists():
            raise PackError(f"source not found: {source}")
        channels = channels or ["bytecode", "jit", "static", "pack"]
        report = PackReport()
        for channel in channels:
            if channel == "bytecode":
                report.results.append(self.bytecode(source))
            elif channel == "jit":
                report.results.append(self.jit(source))
            elif channel == "static":
                report.results.append(self.static(source, output_dir))
            elif channel == "pack":
                report.results.append(self.pack(source, output_dir))
        return report
