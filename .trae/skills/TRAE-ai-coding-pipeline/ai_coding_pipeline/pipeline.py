"""pipeline.py - 真实六阶段编排：初始化→红→绿→调试→验收→报告。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .debugger import debug_text, retry
from .gate import run_gate
from .generator import generate
from .reporter import export_markdown, write_json

DEFAULT_ACCEPTANCE: dict[str, Any] = {
    "ruff": True,
    "mypy": True,
    "pytest": True,
    "coverage": 80,
}


class Result(dict[str, Any]):
    """既是 dict，也支持 result.state 属性访问。"""

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


class Pipeline:
    """AI 编码流水线；所有阶段产出真实文件与真实检查结果。"""

    def __init__(self, project_path: str | Path = "./my-project"):
        self.project_path = Path(project_path)
        self.project_path.mkdir(parents=True, exist_ok=True)
        self.src_dir = self.project_path / "src"
        self.tests_dir = self.project_path / "tests"

    def init(self) -> Result:
        """初始化项目骨架，返回创建的文件列表。"""
        self.src_dir.mkdir(parents=True, exist_ok=True)
        self.tests_dir.mkdir(parents=True, exist_ok=True)

        init_files = {
            self.src_dir / "__init__.py": '"""项目源码包。"""\n',
            self.tests_dir / "__init__.py": '"""项目测试包。"""\n',
            self.project_path / ".gitignore": "__pycache__/\n.pytest_cache/\n.mypy_cache/\n.ruff_cache/\n.coverage\n",
            self.project_path / "pyproject.toml": (
                '[project]\n'
                'name = "pipeline-project"\n'
                'version = "0.1.0"\n'
                'requires-python = ">=3.13"\n\n'
                '[tool.pytest.ini_options]\n'
                'pythonpath = ["."]\n'
                'testpaths = ["tests"]\n'
            ),
        }
        created: list[str] = []
        for path, content in init_files.items():
            if not path.exists():
                path.write_text(content, encoding="utf-8")
            created.append(str(path))
        return Result({"state": "done", "files": created, "project": str(self.project_path)})

    def code(
        self,
        task: str,
        language: str = "python",
        tdd: bool = True,
        acceptance: dict[str, Any] | None = None,
    ) -> Result:
        """生成真实实现与测试；启用门禁时同步产出 JSON 验收报告。"""
        generated = generate(task, language)
        impl_path = self.src_dir / f"{generated.module}.py"
        test_path = self.tests_dir / f"test_{generated.module}.py"
        impl_path.write_text(generated.implementation, encoding="utf-8")
        files = [str(impl_path)]

        if tdd:
            test_path.write_text(generated.test, encoding="utf-8")
            files.append(str(test_path))

        state = "done"
        report_path: str | None = None
        if acceptance:
            gate_result = run_gate(self.project_path, acceptance)
            report = {
                "passed": gate_result["passed"],
                "checks": gate_result["checks"],
                "task": task,
                "files": files,
            }
            report_path = str(write_json(report, self.project_path / "acceptance_report.json"))
            if not gate_result["passed"]:
                state = "risk"

        return Result(
            {
                "state": state,
                "files": files,
                "report_path": report_path,
                "module": generated.module,
                "function": generated.function,
                "pattern": generated.pattern,
            }
        )

    def accept(
        self,
        spec: str | Path | dict[str, Any] | None = None,
        acceptance: dict[str, Any] | None = None,
    ) -> Result:
        """执行门禁并写入 acceptance_report.json。"""
        config: dict[str, Any] = dict(DEFAULT_ACCEPTANCE)
        if acceptance:
            config = dict(acceptance)
        if isinstance(spec, dict):
            config = dict(spec)
        elif spec:
            spec_path = Path(spec)
            if spec_path.exists():
                loaded = json.loads(spec_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    config = loaded

        gate_result = run_gate(self.project_path, config)
        report_file = self.project_path / "acceptance_report.json"
        previous: dict[str, Any] = {}
        if report_file.exists():
            try:
                loaded = json.loads(report_file.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    previous = loaded
            except (OSError, ValueError):
                previous = {}
        report = {
            "passed": gate_result["passed"],
            "checks": gate_result["checks"],
            "config": config,
            "task": previous.get("task", ""),
            "files": previous.get("files", []),
        }
        report_path = write_json(report, report_file)
        return Result(
            {
                "state": "done" if gate_result["passed"] else "risk",
                "passed": gate_result["passed"],
                "checks": gate_result["checks"],
                "report_path": str(report_path),
            }
        )

    def debug(
        self,
        error: str = "",
        command: list[str] | None = None,
        max_retries: int = 5,
        base_delay: float = 0.5,
    ) -> Result:
        """对错误文本分类诊断，或对命令做指数退避重试。"""
        if command:
            report = retry(
                command,
                cwd=self.project_path,
                max_retries=max_retries,
                base_delay=base_delay,
            )
        else:
            report = debug_text(error, max_retries)
        return Result(report)

    def report(
        self,
        output: str | Path | None = None,
        data: dict[str, Any] | None = None,
    ) -> Result:
        """导出 Markdown 验收报告。"""
        if data is None:
            report_file = self.project_path / "acceptance_report.json"
            if report_file.exists():
                data = json.loads(report_file.read_text(encoding="utf-8"))
            else:
                data = {"passed": False, "checks": {}, "files": [], "task": ""}
        target = Path(output) if output else self.project_path / "acceptance-report.md"
        path = export_markdown(data, target)
        return Result({"state": "done", "report_path": str(path)})

    def run(
        self,
        task: str,
        language: str = "python",
        tdd: bool = True,
        acceptance: dict[str, Any] | None = None,
    ) -> Result:
        """完整闭环：init → code → accept → report（兼容旧版 API）。"""
        init_result = self.init()
        code_result = self.code(task, language, tdd, acceptance=None)

        state = "done"
        if acceptance:
            accept_result = self.accept(acceptance=acceptance)
            state = "done" if accept_result["passed"] else "risk"

        report_file = self.project_path / "acceptance_report.json"
        if report_file.exists():
            data = json.loads(report_file.read_text(encoding="utf-8"))
        else:
            data = {"passed": True, "checks": {}, "files": code_result["files"], "task": task}
        data.setdefault("files", code_result["files"])
        data.setdefault("task", task)
        report_result = self.report(data=data)

        return Result(
            {
                "state": state,
                "files": init_result["files"] + code_result["files"],
                "report_path": report_result["report_path"],
                "module": code_result["module"],
                "function": code_result["function"],
            }
        )


__all__ = ["DEFAULT_ACCEPTANCE", "Pipeline", "Result"]
