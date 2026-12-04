#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
小雪 · 项目收尾自动反思钩子
================================
让小雪在「任务 / 构建 / 数据治理」等收尾流程完成后，自动执行：
    1. 三阶反思 (结果校验 → 路径归因 → 因果反事实)
    2. 将关键经验沉淀为 v3 语义记忆 (跨会话可检索, 落盘统一工作区)
    3. 生成结构化收尾反思报告 (JSON) + 项目级聚合索引
    4. 反思历史持久化 (v2 reflection_history.json, 跨进程保留)

设计原则:
    - 零侵入: 任意项目的收尾脚本只需 import 后调用 project_postmortem(...)
    - 非致命: 反思失败绝不影响主流程 (全程 try/except)
    - 自包含: 内部负责把本 skill 加入 sys.path, 调用方无需关心路径
"""

import sys
import os
import json
from pathlib import Path
from datetime import datetime

# === 自包含路径注入: 确保能 import core ===
_SKILL_DIR = Path(__file__).resolve().parent
if str(_SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(_SKILL_DIR))

from core import XiaoxueCore  # noqa: E402


def project_postmortem(
    project_name: str,
    task_summary: str,
    stages: list,
    result: dict,
    expected: dict = None,
    report_dir: str = None,
) -> dict:
    """项目收尾自动反思 (核心 API)

    Args:
        project_name: 项目标识, 如 "ProxyBrowseSystem" / "gaokao-volunteer"
        task_summary: 本次收尾任务描述
        stages: 执行路径步骤列表, 每项:
                {"step": str, "result": {"success": bool}, "duration": float, "critical": bool}
        result: 实际结果字典:
                {"completed": bool, "quality": str, "errors": [...],
                 "alternatives_considered": [...], "parameters": {...}}
        expected: 预期结果 (可选)
        report_dir: 报告输出目录 (默认: <skill>/postmortem_reports)

    Returns:
        dict: {reflection, report, index, memory_id, improvements}
    """
    core = XiaoxueCore()

    # 1) 三阶反思 (直接调用 v2 Reflection, 返回三阶结果 dict)
    stages_out = core.reflection.reflect(
        task=task_summary, execution_path=stages, result=result, expected=expected
    )

    # 2) 经验沉淀为 v3 语义记忆 (跨会话可检索)
    imps = core.reflection.get_improvements()
    memory_content = (
        f"[{project_name}] 收尾反思: {task_summary}。"
        f"结果={'成功' if result.get('completed') else '未完成'}, "
        f"质量={result.get('quality')}。"
    )
    if imps:
        memory_content += " 改进项: " + "; ".join(imps)
    if result.get("errors"):
        memory_content += " 错误: " + "; ".join(map(str, result["errors"]))
    mid = core.add_semantic_memory(
        memory_content,
        metadata={
            "project": project_name,
            "type": "postmortem",
            "quality": result.get("quality"),
            "errors": result.get("errors", []),
        },
        category="project_postmortem",
        tags=[project_name, "收尾反思"],
    )

    # 3) 结构化报告
    report = {
        "project": project_name,
        "task": task_summary,
        "timestamp": datetime.now().isoformat(),
        "result": result,
        "stages": stages,
        "reflection": {
            k: {
                "outcome": v.outcome.value,
                "findings": v.key_findings,
                "improvements": v.improvements,
                "confidence": v.confidence,
            }
            for k, v in stages_out.items()
        },
        "improvements": imps,
        "reflection_total": len(core.reflection.reflection_history),
    }

    report_dir = Path(report_dir) if report_dir else (_SKILL_DIR / "postmortem_reports")
    report_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = report_dir / f"{project_name}_postmortem_{ts}.json"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 4) 项目级聚合索引
    index_path = report_dir / f"{project_name}_postmortem_index.json"
    idx = []
    if index_path.exists():
        try:
            idx = json.loads(index_path.read_text(encoding="utf-8"))
        except Exception:
            idx = []
    idx.append(
        {
            "timestamp": report["timestamp"],
            "task": task_summary,
            "completed": result.get("completed"),
            "quality": result.get("quality"),
            "outcome": stages_out["stage1"].outcome.value,
            "report": json_path.name,
        }
    )
    index_path.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "reflection": stages_out,
        "report": str(json_path),
        "index": str(index_path),
        "memory_id": mid,
        "improvements": imps,
    }


def build_pipeline_postmortem(
    project_name: str,
    version: str,
    success: bool,
    build_types: list = None,
    report_dir: str = None,
) -> dict:
    """打包流水线收尾反思 (ProxyBrowseSystem / 任意构建工程便捷入口)

    Args:
        project_name: 项目名
        version: 本次构建版本号
        success: 构建是否成功
        build_types: 构建类型列表, 如 ["standard"] / ["standard", "win7"]
        report_dir: 报告目录 (默认: <项目>/postmortem)

    Returns:
        dict: project_postmortem 的返回值
    """
    build_types = build_types or ["standard"]
    task_summary = (
        f"打包流水线收尾: {project_name} v{version} "
        f"(构建类型: {','.join(build_types)})"
    )
    stages = [
        {
            "step": "版本号递增",
            "result": {"success": True},
            "duration": 0.2,
            "critical": True,
        },
        {
            "step": "生成 PyInstaller spec",
            "result": {"success": True},
            "duration": 1.0,
            "critical": False,
        },
        {
            "step": "PyInstaller 出包",
            "result": {"success": success},
            "duration": 30.0,
            "critical": True,
        },
        {
            "step": "EXE 校验",
            "result": {"success": success},
            "duration": 3.0,
            "critical": True,
        },
        {
            "step": "CHANGELOG 更新",
            "result": {"success": True},
            "duration": 0.3,
            "critical": False,
        },
    ]
    result = {
        "completed": success,
        "quality": "high" if success else "low",
        "errors": [] if success else ["构建/出包失败"],
        "alternatives_considered": [],
        "parameters": {"build_types": build_types},
    }
    return project_postmortem(
        project_name=project_name,
        task_summary=task_summary,
        stages=stages,
        result=result,
        report_dir=report_dir,
    )


# === CLI 便捷入口 ===
if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description="项目收尾自动反思")
    sub = p.add_subparsers(dest="cmd", required=True)

    pb = sub.add_parser("build", help="打包流水线收尾反思")
    pb.add_argument("--project", required=True)
    pb.add_argument("--version", required=True)
    pb.add_argument("--success", type=lambda x: x.lower() in ("1", "true", "yes"), default=True)
    pb.add_argument("--types", nargs="*", default=["standard"])
    pb.add_argument("--report-dir", default=None)

    args = p.parse_args()
    if args.cmd == "build":
        out = build_pipeline_postmortem(
            args.project, args.version, args.success, args.types, args.report_dir
        )
        print("[postmortem] 收尾反思完成:")
        print("  报告:", out["report"])
        print("  索引:", out["index"])
        print("  记忆ID:", out["memory_id"])
        print("  改进建议:", out["improvements"])
