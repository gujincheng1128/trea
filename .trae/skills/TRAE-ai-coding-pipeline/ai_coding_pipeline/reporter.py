"""reporter.py - 验收数据落盘：JSON 原始报告 + Markdown 可读报告。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


def write_json(data: dict[str, Any], path: str | Path) -> Path:
    """把数据写成 UTF-8 JSON，返回实际写入路径。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def export_markdown(data: dict[str, Any], output: str | Path) -> Path:
    """把验收结果导出为 Markdown 报告。"""
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)

    passed = bool(data.get("passed"))
    status = "通过" if passed else "未通过"
    checks: dict[str, Any] = data.get("checks", {})
    files: list[str] = data.get("files", [])
    task: str = data.get("task", "")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines = [
        "# AI 编码流水线 · 验收报告",
        "",
        f"- 生成时间：{now}",
        f"- 任务：{task or '(未指定)'}",
        f"- 总体结论：{'✅ ' if passed else '🔴 '}{status}",
        "",
        "## 门禁检查",
        "",
        "| 检查项 | 结果 | 输出摘要 |",
        "|--------|------|----------|",
    ]
    if checks:
        for name, detail in checks.items():
            ok = bool(detail.get("passed"))
            text = str(detail.get("output", "")).replace("\n", " ")
            if len(text) > 160:
                text = text[:160] + "..."
            lines.append(f"| {name} | {'✅ 通过' if ok else '🔴 失败'} | {text} |")
    else:
        lines.append("| (无) | - | 本次未启用任何门禁 |")

    lines.extend(["", "## 产出文件", ""])
    if files:
        lines.extend(f"- `{item}`" for item in files)
    else:
        lines.append("- (无)")

    lines.extend(
        [
            "",
            "## 变更摘要",
            "",
            f"本次流水线生成 {len(files)} 个文件，任务：{task or '(未指定)'}。",
            "",
            "---",
            "",
            "由 ai-coding-pipeline 自动生成。",
            "",
        ]
    )

    target.write_text("\n".join(lines), encoding="utf-8")
    return target


__all__ = ["export_markdown", "write_json"]
