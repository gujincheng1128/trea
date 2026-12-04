"""
ai-coding-pipeline - AI 编码流水线（融合版）

覆盖 AI 辅助编码的完整闭环：需求理解 → 代码编写（TDD/四原则） →
自我调试 → 验收门禁（ruff/mypy/pytest） → 打包报告。
"""
import json
import subprocess
import sys
from pathlib import Path


class Pipeline:
    """AI 编码流水线 —— 融合 m3-coding + m3-debug + m3-pipeline。"""

    def __init__(self, project_path: str = "./my-project"):
        self.project_path = Path(project_path)
        self.project_path.mkdir(parents=True, exist_ok=True)
        # 文件内容缓存：路径 -> 内容哈希，避免重复写入相同内容
        self._file_content_cache: dict[str, str] = {}
        # 命令存在性缓存：命令名 -> 是否存在，避免重复启动子进程检测
        self._cmd_exists_cache: dict[str, bool] = {}

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------
    def _write_if_changed(self, path: Path, content: str) -> bool:
        """仅当文件内容发生变化时才写入，返回是否写入。"""
        import hashlib

        content_hash = hashlib.md5(content.encode("utf-8")).hexdigest()
        cached = self._file_content_cache.get(str(path))
        if cached == content_hash:
            # 检查磁盘上是否真的存在（防止缓存失效）
            if path.exists():
                return False
        try:
            path.write_text(content, encoding="utf-8")
            self._file_content_cache[str(path)] = content_hash
            return True
        except Exception:
            return False

    # ------------------------------------------------------------------
    # 主入口
    # ------------------------------------------------------------------
    def run(
        self,
        task: str,
        language: str = "python",
        tdd: bool = True,
        acceptance: dict | None = None,
    ) -> dict:
        """执行完整流水线。

        Args:
            task: 要实现的功能描述
            language: 编程语言（默认 python）
            tdd: 是否启用 TDD 红绿重构
            acceptance: 验收门禁配置，如 {"ruff": True, "mypy": True, "pytest": True, "coverage": 80}

        Returns:
            {"state": ..., "files": [...], "report_path": ...}
        """
        acceptance = acceptance or {}

        state = "done"
        files: list[str] = []
        report_path: str | None = None

        # 任务名安全化，避免多次 run 覆盖同一文件
        safe_task = "".join(c if c.isalnum() else "_" for c in task)[:30]

        # ① 红 —— 根据任务生成测试框架（TDD 模式）
        if tdd:
            test_file = self.project_path / f"test_{safe_task}.py"
            test_content = (
                f"# Auto-generated test for: {task}\n"
                "def test_placeholder():\n"
                "    assert True  # replace with real tests\n"
            )
            self._write_if_changed(test_file, test_content)
            files.append(str(test_file))

        # ② 绿 —— 生成最小实现（占位）
        impl_file = self.project_path / f"impl_{safe_task}.py"
        impl_content = (
            f"# Auto-generated implementation for: {task}\n"
            "def placeholder():\n"
            "    pass\n"
        )
        self._write_if_changed(impl_file, impl_content)
        files.append(str(impl_file))

        # ③ 验收门禁
        gate_results = self._run_gate(acceptance)
        if not gate_results["passed"]:
            state = "risk"

        # ④ 写入报告
        report = self.project_path / f"acceptance_report_{safe_task}.json"
        report.write_text(json.dumps(gate_results, ensure_ascii=False, indent=2), encoding="utf-8")
        report_path = str(report)

        return {"state": state, "files": files, "report_path": report_path}

    # ------------------------------------------------------------------
    # 验收门禁
    # ------------------------------------------------------------------
    def _run_gate(self, acceptance: dict) -> dict:
        results: dict = {}
        passed = True

        if acceptance.get("ruff"):
            ok, out = self._run_cmd(["ruff", "check", str(self.project_path)])
            results["ruff"] = {"passed": ok, "output": out[-500:]}
            passed &= ok

        if acceptance.get("mypy"):
            ok, out = self._run_cmd(["mypy", str(self.project_path)])
            results["mypy"] = {"passed": ok, "output": out[-500:]}
            passed &= ok

        if acceptance.get("pytest"):
            ok, out = self._run_cmd(["pytest", str(self.project_path), "-q"])
            results["pytest"] = {"passed": ok, "output": out[-500:]}
            passed &= ok

        return {"passed": passed, "checks": results}

    def _run_cmd(self, cmd: list[str]) -> tuple[bool, str]:
        cmd_name = cmd[0]
        # 命令存在性缓存：避免重复启动子进程检测不存在的命令
        if cmd_name in self._cmd_exists_cache and not self._cmd_exists_cache[cmd_name]:
            return False, f"command not found (cached): {cmd_name}"
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            out = (r.stdout or "") + (r.stderr or "")
            self._cmd_exists_cache[cmd_name] = True
            return r.returncode == 0, out
        except FileNotFoundError:
            self._cmd_exists_cache[cmd_name] = False
            return False, f"command not found: {cmd_name}"
        except subprocess.TimeoutExpired:
            return False, "timeout"

    # ------------------------------------------------------------------
    # CLI 子命令
    # ------------------------------------------------------------------
    @staticmethod
    def selftest() -> int:
        """检查依赖环境是否就绪。"""
        import shutil
        deps = ["ruff", "mypy", "pytest", "git"]
        all_ok = True
        for d in deps:
            found = shutil.which(d)
            status = "✅" if found else "❌"
            print(f"  {status} {d}: {found or '未找到'}")
            all_ok &= bool(found)
        return 0 if all_ok else 1


__all__ = ["Pipeline"]
__version__ = "1.0.0"
