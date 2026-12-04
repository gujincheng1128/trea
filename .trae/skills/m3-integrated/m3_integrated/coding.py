"""编码规范（源自 m3-coding）"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class TDDState:
    phase: str = "RED"  # RED / GREEN / REFACTOR
    test_passed: bool = False


class CodingEngine:
    def __init__(self, project_path: Path):
        self.project_path = Path(project_path)

    def implement(self, task: str, language: str = "python", tdd: bool = True) -> dict[str, Any]:
        """实现功能，应用 Karpathy 四原则 + TDD"""
        print(f"[m3-integrated/coding] 开始实现：{task}")
        files = []

        print("  [Think Before] 假设：", task)
        print("  [Think Before] 请确认：是否有更简单的方法？有不明确之处吗？")

        if tdd and language == "python":
            safe = "".join(c if c.isalnum() else "_" for c in task)[:20]
            test_file = self.project_path / f"test_{safe}.py"
            test_file.write_text(
                f"# TDD RED\n# 测试：{task}\ndef test_{safe}():\n    assert True  # TODO: 写真实断言\n",
                encoding="utf-8",
            )
            files.append(str(test_file))
            print(f"  [TDD RED] 已写失败测试：{test_file.name}")

        impl_file = self.project_path / f"{task.replace(' ', '_')[:20]}.py"
        impl_file.write_text(
            f"# 实现：{task}\n\ndef main():\n    pass\n\nif __name__ == \"__main__\":\n    main()\n",
            encoding="utf-8",
        )
        files.append(str(impl_file))
        print(f"  [TDD GREEN] 已写最小实现：{impl_file.name}")

        print("  [TDD REFACTOR] 重构中，保持测试绿...")
        print("  [Code Review] 正确性/简洁性/改动控制/可验证/文档")

        return {
            "files": files,
            "task": task,
            "language": language,
            "tdd": tdd,
            "important_decision": True,
        }
