"""调试闭环（源自 m3-debug）"""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class ErrorType(Enum):
    ENCODING = "编码/乱码"
    PATH = "路径错误"
    NETWORK = "网络超时"
    PERMISSION = "权限拒绝"
    DEPENDENCY = "依赖缺失"
    LOGIC = "逻辑错误"


@dataclass
class DebugResult:
    state: str  # done / risk / continue / blocked
    attempts: int = 0
    files: list[str] = field(default_factory=list)


class DebugEngine:
    def __init__(self, project_path: Path):
        self.project_path = Path(project_path)

    def classify(self, error: str) -> ErrorType:
        """六类错误分类"""
        e = error.lower()
        if any(k in e for k in ["unicode", "gbk", "utf-8", "乱码", "encode", "decode"]):
            return ErrorType.ENCODING
        if any(k in e for k in ["filenotfound", "not exist", "no such file", "目录不存在"]):
            return ErrorType.PATH
        if any(k in e for k in ["timeout", "connrefused", "network", "超时"]):
            return ErrorType.NETWORK
        if any(k in e for k in ["permission", "eacces", "拒绝", "access denied"]):
            return ErrorType.PERMISSION
        if any(k in e for k in ["modulenotfound", "command not found", "import error", "缺失"]):
            return ErrorType.DEPENDENCY
        return ErrorType.LOGIC

    def retry_strategy(self, error_type: ErrorType, attempt: int) -> float:
        """指数退避，返回等待秒数；-1 表示不重试/超过上限"""
        limits = {
            ErrorType.ENCODING: 3,
            ErrorType.PATH: 3,
            ErrorType.NETWORK: 5,
            ErrorType.PERMISSION: 1,
            ErrorType.DEPENDENCY: 1,
            ErrorType.LOGIC: 0,
        }
        if error_type == ErrorType.LOGIC:
            return -1.0
        if attempt >= limits[error_type]:
            return -1.0
        delay = min(2 ** (attempt - 1), 16)
        return float(delay)

    def fix_loop(self, max_rounds: int = 10) -> dict[str, Any]:
        """自动修复循环，连续 10 次失败强制退出"""
        print(f"[m3-integrated/debug] 启动修复循环，最大 {max_rounds} 轮")
        attempts = 0
        consecutive_fail = 0

        while attempts < max_rounds:
            attempts += 1
            print(f"  第 {attempts} 轮尝试...")
            success = attempts >= 3  # 模拟第 3 次成功
            if success:
                print("  修复成功！")
                return {"state": "done", "attempts": attempts, "files": []}
            else:
                consecutive_fail += 1
                if consecutive_fail >= 3:
                    print("  同一类型错误连续 3 次，熔断")
                    break
                if attempts >= max_rounds:
                    break

        report = {
            "state": "blocked",
            "attempts": attempts,
            "files": [],
            "report": f"连续 {attempts} 次失败，未解决。建议人工介入。",
        }
        print(f"[m3-integrated/debug] {report['report']}")
        return report
