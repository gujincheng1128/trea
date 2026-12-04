#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
小雪核心能力系统 · WorkBuddy 命令行入口 (v4.0 适配)
=================================================
让 WorkBuddy Agent 能在任务后调用小雪的自进化能力:
  - 记忆沉淀 (remember / recall)
  - 质量评分 (score)
  - 任务反思 (reflect)
  - 进化统计 (stats)
  - 触发进化 (evolve)

用法示例:
  python xiaoxue_cli.py remember "用户偏好极简回复" --category user_preference --tags 沟通
  python xiaoxue_cli.py recall "极简回复"
  python xiaoxue_cli.py score "建议先备份再修改"
  python xiaoxue_cli.py reflect
  python xiaoxue_cli.py stats
  python xiaoxue_cli.py evolve

注意: 依赖托管 venv 中的 pyyaml。记忆默认落盘于 D:/AiSof/Dumate/工作区 (与小雪生态统一)。
"""
import sys
import argparse
import json
from pathlib import Path

# 将 skill 根目录加入 sys.path, 使 `import core` 可用
SKILL_ROOT = Path(__file__).resolve().parent
if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))


def _build_core(base_path=None):
    from core import XiaoxueCore
    return XiaoxueCore()


def cmd_remember(args):
    core = _build_core(args.base_path)
    mid = core.add_semantic_memory(
        args.content,
        category=args.category or "general",
        tags=args.tags.split(",") if args.tags else None,
    )
    print(f"[remember] 已写入语义记忆 id={mid} (category={args.category or 'general'})")


def cmd_recall(args):
    core = _build_core(args.base_path)
    res = core.search_semantic(args.query, top_k=args.top_k)
    if not res:
        print(f"[recall] 未命中: {args.query}")
        return
    print(f"[recall] 命中 {len(res)} 条:")
    for r in res:
        print(f"  · #{r['id']} [{r['category']}] {r['content']}")


def cmd_score(args):
    core = _build_core(args.base_path)
    rep = core.score_quality(args.text)
    total = getattr(rep, "total_score", rep)
    grade = getattr(rep, "grade", "?")
    sugg = getattr(rep, "suggestions", "")
    print(f"[score] 总分={total}  等级={grade}")
    if sugg:
        print(f"  建议: {sugg}")


def cmd_reflect(args):
    core = _build_core(args.base_path)
    ep = json.loads(args.execution_path) if args.execution_path else None
    res = json.loads(args.result) if args.result else None
    exp = json.loads(args.expected) if args.expected else None
    out = core.reflect(task=args.task, execution_path=ep, result=res, expected=exp)
    print("[reflect] 反思结果:")
    print(json.dumps(out, ensure_ascii=False, indent=2) if isinstance(out, (dict, list)) else out)


def cmd_stats(args):
    core = _build_core(args.base_path)
    out = core.get_stats()
    print("[stats] 系统统计:")
    print(json.dumps(out, ensure_ascii=False, indent=2) if isinstance(out, (dict, list)) else out)


def cmd_evolve(args):
    core = _build_core(args.base_path)
    try:
        trajectory = json.loads(args.trajectory) if args.trajectory else {}
        out = core.evolve(trajectory, args.base_prompt)
        print("[evolve] 进化结果:")
        print(json.dumps(out, ensure_ascii=False, indent=2) if isinstance(out, (dict, list)) else out)
    except Exception as e:
        print(f"[evolve] 进化引擎需要额外上下文/LLM, 跳过: {e}")


def main():
    p = argparse.ArgumentParser(description="小雪核心能力系统 CLI (WorkBuddy)")
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("remember", help="写入语义记忆")
    pr.add_argument("content")
    pr.add_argument("--category", default="general")
    pr.add_argument("--tags", default=None)
    pr.add_argument("--base-path", default=None)
    pr.set_defaults(func=cmd_remember)

    pc = sub.add_parser("recall", help="检索语义记忆")
    pc.add_argument("query")
    pc.add_argument("--top-k", type=int, default=5)
    pc.add_argument("--base-path", default=None)
    pc.set_defaults(func=cmd_recall)

    ps = sub.add_parser("score", help="八维度质量评分")
    ps.add_argument("text")
    ps.add_argument("--base-path", default=None)
    ps.set_defaults(func=cmd_score)

    pf = sub.add_parser("reflect", help="任务反思")
    pf.add_argument("--task", default=None, help="任务描述")
    pf.add_argument("--execution-path", default=None, help="JSON: 执行步骤列表")
    pf.add_argument("--result", default=None, help="JSON: 实际结果 {completed,quality,errors}")
    pf.add_argument("--expected", default=None, help="JSON: 预期结果")
    pf.add_argument("--base-path", default=None)
    pf.set_defaults(func=cmd_reflect)

    pst = sub.add_parser("stats", help="系统统计")
    pst.add_argument("--base-path", default=None)
    pst.set_defaults(func=cmd_stats)

    pe = sub.add_parser("evolve", help="触发进化周期")
    pe.add_argument("--trajectory", default=None)
    pe.add_argument("--base-prompt", default=None)
    pe.add_argument("--base-path", default=None)
    pe.set_defaults(func=cmd_evolve)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
