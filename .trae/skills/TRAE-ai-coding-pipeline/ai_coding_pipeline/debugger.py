"""debugger.py - 六类错误分类 + 指数退避重试。

把错误文本映射到编码/路径/网络/权限/依赖/逻辑六类，给出对应修复策略，
并按指数退避重试命令；超过阈值输出结构化诊断报告。
"""
from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

CATEGORIES: dict[str, tuple[tuple[str, ...], str]] = {
    "encoding": (
        ("unicode", "decode", "encode", "gbk", "codec", "乱码"),
        "统一使用 UTF-8：open(..., encoding='utf-8')，Windows 控制台 reconfigure。",
    ),
    "path": (
        ("filenotfound", "no such file", "not a directory", "path", "目录", "路径"),
        "检查相对路径基准目录；用 pathlib.Path 拼接；先确认父目录存在。",
    ),
    "network": (
        ("connection", "timeout", "timed out", "socket", "http", "dns", "网络"),
        "增加超时与重试；检查代理/DNS；对 4xx/5xx 分别处理。",
    ),
    "permission": (
        ("permission", "access denied", "readonly", "eacces", "权限", "只读"),
        "检查文件权限与占用；以管理员身份运行或改写到用户目录。",
    ),
    "dependency": (
        ("importerror", "module not found", "nomodule", "missing", "依赖", "package"),
        "确认解释器环境；pip install 缺失包；用 sys.executable -m 调用。",
    ),
    "logic": (
        ("assertion", "typeerror", "valueerror", "keyerror", "indexerror", "断言"),
        "定位最小复现；检查边界条件与类型；补真实断言测试。",
    ),
}


def classify(error: str) -> str:
    """把错误文本归入六类之一，无法匹配时归为 logic。"""
    lowered = error.lower()
    for category, (patterns, _suggestion) in CATEGORIES.items():
        if any(pattern in lowered for pattern in patterns):
            return category
    return "logic"


def suggest(category: str) -> str:
    """返回该错误类别的修复建议。"""
    entry = CATEGORIES.get(category)
    return entry[1] if entry else CATEGORIES["logic"][1]


def retry(
    command: list[str],
    cwd: str | Path | None = None,
    max_retries: int = 5,
    base_delay: float = 0.5,
    sleep_fn: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """指数退避重试命令。

    Args:
        command: 要执行的命令及参数。
        cwd: 工作目录。
        max_retries: 最大尝试次数（含首次）。
        base_delay: 首次失败后的等待基数，后续按 2^n 增长。
        sleep_fn: 可注入的等待函数，便于测试时不真实 sleep。

    Returns:
        含 success/attempts/category/suggestion/errors/diagnostic 的字典。
    """
    sleeper = sleep_fn or time.sleep
    errors: list[str] = []
    attempts = 0
    success = False
    final_output = ""

    for attempt in range(max(1, max_retries)):
        attempts = attempt + 1
        try:
            result = subprocess.run(
                command,
                cwd=str(cwd) if cwd else None,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
                check=False,
            )
            final_output = (result.stdout or "") + (result.stderr or "")
            if result.returncode == 0:
                success = True
                break
            errors.append(final_output.strip()[-800:])
        except (OSError, subprocess.SubprocessError) as exc:
            errors.append(str(exc)[-800:])

        if attempts < max_retries:
            sleeper(base_delay * (2**attempt))

    combined = " ".join(errors)
    category = classify(combined) if errors else "logic"
    report: dict[str, Any] = {
        "success": success,
        "attempts": attempts,
        "category": category,
        "suggestion": suggest(category),
        "errors": errors,
        "diagnostic": "",
    }
    if not success and attempts >= max_retries:
        report["diagnostic"] = (
            f"连续 {attempts} 次失败，判定为 {category} 类错误。\n"
            f"建议：{report['suggestion']}\n"
            f"最后输出：{errors[-1] if errors else '(无)'}"
        )
    return report


def debug_text(error: str, max_retries: int = 5) -> dict[str, Any]:
    """对一段错误文本做分类诊断（不执行命令）。"""
    category = classify(error)
    return {
        "success": False,
        "attempts": 0,
        "category": category,
        "suggestion": suggest(category),
        "diagnostic": (
            f"错误分类：{category}\n"
            f"修复建议：{suggest(category)}\n"
            f"原始错误：{' '.join(error.split())[:800]}"
        ),
        "errors": [error],
        "max_retries": max_retries,
    }


__all__ = ["CATEGORIES", "classify", "debug_text", "retry", "suggest"]
