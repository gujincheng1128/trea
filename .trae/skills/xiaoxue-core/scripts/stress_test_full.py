#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""xiaoxue-core 全量压力测试脚本。

绕过 __init__.py（其中 import yaml 会因缺少 pyyaml 导致整个技能无法加载），
直接 import 各核心子模块进行压测。

场景：
  压测0 基准预热
  压测1 大批量知识蒸馏
  压测2 高并发触发引擎 + 大批量知识蒸馏（混合）
  压测3 高频触发引擎（短任务高频轰炸）
  压测4 GEPA 大规模进化
  压测5 连续闭环流水线（蒸馏->GEPA->触发->再蒸馏循环）
"""
from __future__ import annotations

import gc
import hashlib
import json
import os
import shutil
import statistics
import sys
import threading
import time
import tracemalloc
from pathlib import Path

# ---- 关键：将 skill 根目录加入 sys.path，直接 import 子模块，绕过 __init__.py 的 import yaml ----
SKILL_ROOT = Path(__file__).resolve().parent.parent
if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))

# 直接 import 各子模块（不通过 core/__init__，避免 import yaml 失败）
from core.knowledge_distiller import KnowledgeDistiller, KnowledgeItem, KnowledgeCategory, DistillationResult  # noqa: E402
from core.learning_flywheel import LearningFlywheel  # noqa: E402
from core.unified_evolution import EvolutionEngine, EvolutionTrigger  # noqa: E402
from core.evolution_v3 import GEPAOptimizer, EvolutionFlywheel  # noqa: E402
from core.eight_dim_scorer import EightDimensionScorer  # noqa: E402
from core.constitution import Constitution, OperationType  # noqa: E402
from core.memory_v3 import UnifiedMemory, SemanticMemory  # noqa: E402
from core.reflection import Reflection  # noqa: E402

BASE = Path(__file__).resolve().parent.parent
WS = BASE / "workspace_stress"

REPORT = {
    "skill": "xiaoxue-core",
    "version": "3.0.0",
    "started_at": "",
    "platform": sys.platform,
    "python": sys.version,
    "suites": {},
}


def now_iso() -> str:
    from datetime import datetime
    return datetime.now().isoformat(timespec="seconds")


def clean_ws() -> None:
    if WS.exists():
        shutil.rmtree(WS, ignore_errors=True)
    WS.mkdir(parents=True, exist_ok=True)


def pctil(data: list[float], p: float) -> float:
    if not data:
        return 0.0
    s = sorted(data)
    k = (len(s) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(s) - 1)
    if f == c:
        return s[f]
    return s[f] + (s[c] - s[f]) * (k - f)


def mem_mb() -> float:
    try:
        import tracemalloc
        if tracemalloc.is_tracing():
            _, peak = tracemalloc.get_traced_memory()
            return peak / 1024 / 1024
    except Exception:
        pass
    return 0.0


def run_suite(name: str, fn) -> dict:
    gc.collect()
    tracemalloc.start()
    t0 = time.perf_counter()
    mem_before = mem_mb()
    try:
        result = fn()
    finally:
        t1 = time.perf_counter()
        mem_after = mem_mb()
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

    elapsed = t1 - t0
    suite = {
        "name": name,
        "started_at": now_iso(),
        "elapsed_s": round(elapsed, 4),
        "mem_before_mb": round(mem_before, 2),
        "mem_after_mb": round(mem_after, 2),
        "mem_delta_mb": round(mem_after - mem_before, 2),
        "tracemalloc_peak_mb": round(peak / 1024 / 1024, 4),
    }
    if isinstance(result, dict) and result.get("error"):
        suite["error"] = result["error"]
    suite.update(result)
    REPORT["suites"][name] = suite
    return suite


# ===========================================================================
# 压测0：基准预热
# ===========================================================================
def suite0_baseline() -> dict:
    # 单条蒸馏
    d = KnowledgeDistiller()
    r = d.distill([KnowledgeItem(
        id="k1", category=KnowledgeCategory.ANTI_PATTERN,
        content="避免硬编码密钥，使用环境变量", source="manual",
        quality_score=85.0,
    )])
    assert r.success

    # 小规模 GEPA
    gepa = GEPAOptimizer(str(WS / "gepa0"))
    variants = gepa.generate_prompt_variants("你是一个助手", num_variants=4)
    assert len(variants) == 4

    # 单次触发
    eng = EvolutionEngine()
    dec = eng.check_evolution_trigger()
    assert isinstance(dec.triggered, bool)

    # 单次评分
    scorer = EightDimensionScorer()
    rep = scorer.score("必须步骤清晰，包含示例与验证数据")
    assert 0 <= rep.total_score <= 100

    return {
        "distill_single": r.success,
        "gepa_variants": len(variants),
        "trigger_decision": dec.triggered,
        "scorer_quality": round(rep.total_score, 2),
    }


# ===========================================================================
# 压测1：大批量知识蒸馏（批量离线蒸馏）
# ===========================================================================
def suite1_batch_distill() -> dict:
    n_total = 5000
    d = KnowledgeDistiller()

    unique = 500
    items = []
    for i in range(unique):
        items.append(KnowledgeItem(
            id=f"know_{i}",
            category=KnowledgeCategory.METHOD,
            content=f"唯一知识项 {i}: 模块化设计原则，接口隔离，单一职责，场景 {i % 20}",
            source="batch", quality_score=80.0,
        ))
    # 4500 条高度重复内容
    dup_content = "避免硬编码密钥，请使用环境变量或配置文件管理敏感信息。"
    for i in range(n_total - unique):
        items.append(KnowledgeItem(
            id=f"dup_{i}",
            category=KnowledgeCategory.ANTI_PATTERN,
            content=dup_content,
            source="batch", quality_score=85.0,
        ))

    t0 = time.perf_counter()
    latencies = []
    batch = 200
    added_total = 0
    dup_total = 0
    for start in range(0, n_total, batch):
        bt = time.perf_counter()
        res = d.distill(items[start:start + batch])
        latencies.append(time.perf_counter() - bt)
        added_total += len(res.items)
        dup_total += res.duplicates_found
    t1 = time.perf_counter()

    stats = d.get_stats()
    latencies.sort()
    return {
        "input_total": n_total,
        "added_total": added_total,
        "dup_total": dup_total,
        "knowledge_base_total": stats["total"],
        "total_s": round(t1 - t0, 4),
        "throughput_per_s": round(n_total / (t1 - t0), 2),
        "p95_batch_ms": round(pctil(latencies, 95) * 1000, 2),
        "max_batch_ms": round(max(latencies) * 1000, 2),
    }


# ===========================================================================
# 压测2：高并发触发引擎 + 大批量知识蒸馏（混合）
# ===========================================================================
def suite2_mixed_concurrent() -> dict:
    import threading

    n_trigger_ops = 20000
    n_distill_items = 3000

    eng = EvolutionEngine()
    d = KnowledgeDistiller()

    errors = []
    latch = threading.Barrier(2)

    def trigger_worker():
        try:
            latch.wait()
            for i in range(n_trigger_ops // 2):
                eng.update_metric("error_rate", min(1.0, eng.metrics["error_rate"] + 0.001))
                if i % 5 == 0:
                    eng.update_metric("knowledge_gaps", eng.metrics["knowledge_gaps"] + 1)
                eng.update_metric("performance_score", max(0, eng.metrics["performance_score"] - 0.001))
        except Exception as e:  # noqa
            errors.append(f"trigger: {e}")

    def distill_worker():
        try:
            latch.wait()
            items = [
                KnowledgeItem(
                    id=f"mix_{j}",
                    category=KnowledgeCategory.EXPERIENCE,
                    content=f"混合知识项 {j}: 并发蒸馏压测内容，场景 {j % 30}",
                    source="mixed", quality_score=75.0,
                )
                for j in range(n_distill_items // 2)
            ]
            d.distill(items)
        except Exception as e:  # noqa
            errors.append(f"distill: {e}")

    th1 = threading.Thread(target=trigger_worker)
    th2 = threading.Thread(target=distill_worker)
    t0 = time.perf_counter()
    th1.start()
    th2.start()
    th1.join()
    th2.join()
    t1 = time.perf_counter()

    dec = eng.check_evolution_trigger()
    stats = d.get_stats()

    return {
        "trigger_ops": n_trigger_ops,
        "distill_items": n_distill_items,
        "elapsed_s": round(t1 - t0, 4),
        "throughput_ops_per_s": round((n_trigger_ops + n_distill_items) / (t1 - t0), 2),
        "errors": errors[:5],
        "error_count": len(errors),
        "trigger_should_evolve": dec.triggered,
        "trigger_score": round(dec.score, 2),
        "distill_index": stats["total"],
    }


# ===========================================================================
# 压测3：高频触发引擎（短任务高频轰炸）
# ===========================================================================
def suite3_high_freq_trigger() -> dict:
    n_ops = 100000
    eng = EvolutionEngine()

    latencies = []
    t0 = time.perf_counter()
    for i in range(n_ops):
        bt = time.perf_counter()
        eng.metrics["error_rate"] = min(1.0, eng.metrics["error_rate"] + 0.00001)
        if i % 7 == 0:
            eng.metrics["knowledge_gaps"] += 1
        if i % 13 == 0:
            eng.metrics["performance_score"] = max(0, eng.metrics["performance_score"] - 0.01)
        latencies.append(time.perf_counter() - bt)
    t1 = time.perf_counter()

    check_latencies = []
    decisions = []
    for _ in range(500):
        bt = time.perf_counter()
        dec = eng.check_evolution_trigger()
        check_latencies.append(time.perf_counter() - bt)
        decisions.append(dec.triggered)
    t2 = time.perf_counter()

    latencies.sort()
    check_latencies.sort()
    return {
        "ops": n_ops,
        "total_s": round(t1 - t0, 4),
        "throughput_ops_per_s": round(n_ops / (t1 - t0), 2),
        "op_p95_us": round(pctil(latencies, 95) * 1_000_000, 2),
        "op_max_us": round(max(latencies) * 1_000_000, 2),
        "check_all_count": 500,
        "check_all_total_s": round(t2 - t1, 4),
        "check_all_p95_us": round(pctil(check_latencies, 95) * 1_000_000, 2),
        "all_decisions_same": len(set(decisions)) <= 1,
        "final_decision": decisions[0] if decisions else None,
    }


# ===========================================================================
# 压测4：GEPA 大规模进化
# ===========================================================================
def suite4_gepa_scale() -> dict:
    cases = [
        ("pop_small", 4),
        ("pop_med", 8),
        ("pop_large", 16),
    ]
    results = []
    for name, num_variants in cases:
        gepa = GEPAOptimizer(str(WS / f"gepa_{name}"))
        t0 = time.perf_counter()
        variants = gepa.generate_prompt_variants("你是一个有帮助的编程助手，请逐步解答用户问题。", num_variants=num_variants)
        evaluated = gepa.evaluate_variants(variants, [{"id": i} for i in range(20)])
        t1 = time.perf_counter()
        approved = gepa.approve_variant(evaluated[0]) if evaluated else False
        results.append({
            "case": name,
            "num_variants": num_variants,
            "elapsed_s": round(t1 - t0, 4),
            "top_score": round(evaluated[0]["score"], 4) if evaluated else 0,
            "approved": approved,
        })
    return {"cases": results}


# ===========================================================================
# 压测5：连续闭环流水线（蒸馏->GEPA->触发->再蒸馏，循环闭环）
# ===========================================================================
def suite5_closed_loop() -> dict:
    cycles = 30
    d = KnowledgeDistiller()
    eng = EvolutionEngine()
    gepa = GEPAOptimizer(str(WS / "gepa5"))
    scorer = EightDimensionScorer()

    results = []
    cycle_latencies = []
    t_start = time.perf_counter()
    for c in range(cycles):
        bt = time.perf_counter()
        # 蒸馏
        task_content = f"闭环任务 {c}: 优化 Python 函数性能，场景 {c % 10}"
        rep = scorer.score(task_content + " 必须包含步骤与验证数据，避免硬编码密钥")
        items = [KnowledgeItem(
            id=f"loop_{c}",
            category=KnowledgeCategory.METHOD,
            content=task_content,
            source="loop", quality_score=rep.total_score,
        )]
        distill_res = d.distill(items)
        # GEPA 进化
        variants = gepa.generate_prompt_variants("优化提示词", num_variants=3)
        evaluated = gepa.evaluate_variants(variants, [{"id": i} for i in range(5)])
        # 触发引擎
        eng.metrics["error_rate"] = min(1.0, eng.metrics["error_rate"] + 0.01)
        dec = eng.check_evolution_trigger()
        t1 = time.perf_counter()
        cycle_latencies.append(t1 - bt)
        results.append({
            "cycle": c,
            "quality": round(rep.total_score, 2),
            "deposited": len(distill_res.items),
            "evolve": dec.triggered,
        })
    t_end = time.perf_counter()

    kb_stats = d.get_stats()
    cycle_latencies.sort()
    return {
        "cycles": cycles,
        "total_s": round(t_end - t_start, 4),
        "avg_cycle_ms": round(statistics.mean(cycle_latencies) * 1000, 2),
        "p95_cycle_ms": round(pctil(cycle_latencies, 95) * 1000, 2),
        "max_cycle_ms": round(max(cycle_latencies) * 1000, 2),
        "kb_total": kb_stats["total"],
        "all_quality_ge_0": all(r["quality"] >= 0 for r in results),
        "sample_cycles": results[:5],
    }


# ===========================================================================
# 主入口
# ===========================================================================
def main() -> int:
    REPORT["started_at"] = now_iso()
    clean_ws()

    suites = [
        ("suite0_baseline", suite0_baseline),
        ("suite1_batch_distill", suite1_batch_distill),
        ("suite2_mixed_concurrent", suite2_mixed_concurrent),
        ("suite3_high_freq_trigger", suite3_high_freq_trigger),
        ("suite4_gepa_scale", suite4_gepa_scale),
        ("suite5_closed_loop", suite5_closed_loop),
    ]

    for name, fn in suites:
        try:
            s = run_suite(name, fn)
            print(f"[OK] {name}: {s.get('elapsed_s', 0)}s, error={s.get('error') is not None}")
        except Exception as e:  # noqa
            import traceback
            REPORT["suites"][name] = {
                "name": name,
                "error": f"{type(e).__name__}: {e}",
                "traceback": traceback.format_exc(),
            }
            print(f"[FAIL] {name}: {e}")

    REPORT["finished_at"] = now_iso()
    report_path = WS / "stress_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n" + "=" * 60)
    print(" xiaoxue-core 压力测试报告摘要")
    print("=" * 60)
    for name, s in REPORT["suites"].items():
        if s.get("error"):
            print(f"  {name}: FAIL - {s['error']}")
            continue
        line = f"  {name}: {s['elapsed_s']}s | mem_delta={s['mem_delta_mb']}MB"
        if "throughput_per_s" in s:
            line += f" | throughput={s['throughput_per_s']}/s"
        if "p95_batch_ms" in s:
            line += f" | p95={s['p95_batch_ms']}ms"
        if "op_p95_us" in s:
            line += f" | op_p95={s['op_p95_us']}us"
        if "avg_cycle_ms" in s:
            line += f" | avg_cycle={s['avg_cycle_ms']}ms | kb={s.get('kb_total', '-')}"
        print(line)
    print(f"\n详细报告: {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
