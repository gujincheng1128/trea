# -*- coding: utf-8 -*-
"""评分、触发、宪法、六层闭环、轨迹与三层进化测试。"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from unified_evo import Engine
from unified_evo.types import Complexity, Priority


# --------------------------------------------------------------------------
# 评分
# --------------------------------------------------------------------------
def test_scorer_empty_and_rich(engine, rich_output):
    empty = engine.scorer.score("", "任务")
    assert empty.total == 0 and empty.grade == "D"
    assert empty.improvements

    rich = engine.scorer.score(rich_output, "修复 Python 语法错误")
    assert rich.total >= 70
    assert rich.grade in {"S", "A", "B"}
    assert rich.strengths and isinstance(rich.dimensions, dict)


def test_scorer_judge_fusion_and_failure(tmp_path):
    calls = {"n": 0}

    def judge(task, text):
        calls["n"] += 1
        return {"depth": 100.0, "credibility": 100.0}

    good = Engine(home=tmp_path / "j1", judge=judge)
    try:
        report = good.scorer.score("内容", "任务")
        assert report.judge_used is True
        assert calls["n"] == 1
        assert report.dimensions["depth"] > 50
    finally:
        good.close()

    def broken(task, text):
        raise RuntimeError("judge down")

    bad = Engine(home=tmp_path / "j2", judge=broken)
    try:
        report = bad.scorer.score("内容", "任务")
        assert report.judge_used is False
        assert 0 <= report.total <= 100
    finally:
        bad.close()


def test_scorer_stats(engine, rich_output):
    stats = engine.scorer.stats(rich_output)
    assert stats["grade"] in {"S", "A", "B", "C", "D"}
    assert stats["tokens"] > 0


# --------------------------------------------------------------------------
# 触发
# --------------------------------------------------------------------------
def test_trigger_check_is_pure(engine):
    trigger = engine.trigger
    first = trigger.check()
    second = trigger.check()
    assert first.score == second.score
    assert trigger._state["last_check"] is None, "check 不得修改状态（修复源实现缺陷）"


def test_trigger_manual_and_errors(engine):
    trigger = engine.trigger
    manual = trigger.check(manual=True)
    assert manual.should_evolve and manual.priority == Priority.URGENT

    trigger.record_error("E1")
    assert trigger.check().score < 40
    trigger.record_error("E2")
    trigger.record_error("E3")
    decision = trigger.check()
    assert decision.should_evolve is True
    assert decision.priority in {Priority.MEDIUM, Priority.HIGH}


def test_trigger_gap_perf_and_status(engine):
    trigger = engine.trigger
    trigger.record_gap(3)
    trigger.resolve_gap(1)
    assert trigger.check().signals["knowledge_gap"]["detail"].endswith("2 个")

    trigger.update_performance(80.0, baseline=80.0)
    trigger.update_performance(40.0)
    decision = trigger.check()
    assert decision.signals["performance_drop"]["triggered"] is True
    assert decision.should_evolve is True

    status = trigger.status()
    for key in ("score", "should_evolve", "priority", "errors_in_window"):
        assert key in status


def test_trigger_cooldown_blocks_evolution(engine):
    trigger = engine.trigger
    trigger.mark_evolved()
    trigger.record_gap(2)
    trigger.record_error("x")
    trigger.record_error("y")
    trigger.record_error("z")
    decision = trigger.check()
    assert decision.cooldown_active is True
    assert decision.should_evolve is False
    assert any("冷却" in reason for reason in decision.reasons)


def test_trigger_state_persists(tmp_path):
    first = Engine(home=tmp_path / "state-home")
    first.trigger.record_gap(2)
    first.close()
    second = Engine(home=tmp_path / "state-home")
    try:
        assert second.trigger._state["unresolved"] == 2
    finally:
        second.close()


# --------------------------------------------------------------------------
# 宪法
# --------------------------------------------------------------------------
def test_constitution_dangerous_command(engine):
    guard = engine.constitution
    decision = guard.check("bash", "rm -rf /", "code")
    assert decision.allowed is False
    assert decision.rule == "dangerous_command"
    with pytest.raises(Exception):
        guard.require("bash", "rm -rf /", "code")
    assert guard.check("read", "README.md", "code").allowed is True


def test_constitution_domain_rules(engine):
    guard = engine.constitution
    denied = guard.check("drop_database", "prod", "ops")
    assert denied.allowed is False
    assert denied.rule.startswith("domain_deny")
    not_allowed = guard.check("delete_prod", "prod", "ops")
    assert not_allowed.allowed is False


def test_constitution_path_rules(tmp_path):
    eng = Engine(home=tmp_path / "guard1",
                 overrides={"constitution": {"allow_roots": [str(tmp_path), "~"]}})
    try:
        guard = eng.constitution
        protected = guard.check("write", "C:\\Windows\\system32\\a.txt", "code")
        assert protected.allowed is False and protected.rule == "protected_path"

        outside = guard.check("write", "D:\\outside\\a.txt", "code")
        assert outside.allowed is False and outside.needs_approval is True

        inside = guard.check("write", str(tmp_path / "ok.txt"), "code")
        assert inside.allowed is True
    finally:
        eng.close()


def test_constitution_guarded_write_and_rollback(tmp_path):
    eng = Engine(home=tmp_path / "guard2",
                 overrides={"constitution": {"allow_roots": [str(tmp_path), "~"]}})
    try:
        guard = eng.constitution
        target = tmp_path / "note.txt"
        token = guard.guarded_write(target, "v1", "code")
        assert token is None
        token = guard.guarded_write(target, "v2", "code")
        assert token and target.read_text(encoding="utf-8") == "v2"
        assert guard.rollback(token) is True
        assert target.read_text(encoding="utf-8") == "v1"
        assert guard.list_backups()
        assert guard.audit_tail(10)
        with pytest.raises(Exception):
            guard.rollback("missing-token")
    finally:
        eng.close()


def test_constitution_disabled(tmp_path):
    eng = Engine(home=tmp_path / "no-guard",
                 overrides={"constitution": {"enabled": False}})
    try:
        decision = eng.constitution.check("bash", "rm -rf /", "code")
        assert decision.allowed is True and decision.rule == "disabled"
    finally:
        eng.close()


# --------------------------------------------------------------------------
# 六层闭环
# --------------------------------------------------------------------------
def test_workflow_simple_task_and_second_run_reuse(engine):
    first = engine.run_task("修复 Python 语法错误")
    assert first.execution.success is True
    assert first.simplified is True, "短任务应走简化路径"
    assert first.deposit.created + first.deposit.updated >= 1
    assert first.total_ms >= 0 and first.timings_ms

    second = engine.run_task("修复 Python 语法错误")
    assert second.reuse.matched is True, "第二次应命中已沉淀的记忆"
    assert second.observation.scene.value == "debug"
    assert set(second.summary()) >= {"task_id", "score", "reused", "deposited"}


def test_workflow_empty_task_raises(engine):
    with pytest.raises(ValueError):
        engine.run_task("   ")


def test_workflow_complex_task_observe(engine):
    task = ("重构整个项目的架构并且统一多个模块的错误处理与日志，同时补充端到端测试，"
            "要求数据一致、性能不下降、部署可回滚，并输出迁移方案与验证清单。")
    report = engine.run_task(task)
    assert report.observation.complexity in {Complexity.HIGH, Complexity.VERY_HIGH}
    assert report.simplified is False


def test_workflow_executor_exception_and_bad_type(tmp_path):
    boom = Engine(home=tmp_path / "boom", executor=lambda task, ctx: 1 / 0)
    try:
        report = boom.run_task("修复 Python 语法错误")
        assert report.execution.success is False
        assert "ZeroDivisionError" in (report.execution.error or "")
        assert boom.trigger._state["errors"], "执行异常必须记录为触发信号"
    finally:
        boom.close()

    bad = Engine(home=tmp_path / "bad", executor=lambda task, ctx: 123)
    try:
        report = bad.run_task("修复 Python 语法错误")
        assert report.execution.success is False
        assert "TypeError" in (report.execution.error or "")
    finally:
        bad.close()


def test_workflow_deadline_and_tool_limits(tmp_path):
    dead = Engine(home=tmp_path / "dead",
                  overrides={"workflow": {"deadline_seconds": 0}})
    try:
        report = dead.run_task("修复 Python 语法错误")
        assert report.guarded is True
        assert report.execution.success is False
        assert "截止时间" in (report.execution.error or "")
    finally:
        dead.close()

    limited = Engine(home=tmp_path / "limited",
                     executor=lambda task, ctx: {"success": True, "output": "x" * 100,
                                                 "tool_calls": 999})
    try:
        report = limited.run_task("修复 Python 语法错误")
        assert report.guarded is True
        assert report.execution.metadata["tool_call_limit"] == 40
        assert len(report.execution.output) <= 8000
    finally:
        limited.close()


def test_workflow_evolution_callback_failure(engine):
    report = engine.run_task("修复 Python 语法错误")
    engine.workflow.on_evolve = lambda r: (_ for _ in ()).throw(RuntimeError("boom"))
    engine.workflow._last_evolve_at = 0.0
    out = engine.workflow._maybe_evolve(report, SimpleNamespace(should_evolve=True))
    assert out and "进化失败" in out[0]["reasons"][0]


# --------------------------------------------------------------------------
# 轨迹
# --------------------------------------------------------------------------
def test_trajectory_record_stats_redact_and_export(tmp_path, rich_output):
    secret = "sk-abcdefgh12345678"
    eng = Engine(home=tmp_path / "traj",
                 executor=lambda task, ctx: {"success": True, "output": f"{rich_output}\napi_key: {secret}",
                                             "tool_calls": 6, "steps": ["a", "b"]})
    try:
        report = eng.run_task("修复 Python 语法错误并给出方案")
        eng.trajectories.record(report)
        stats = eng.trajectories.stats()
        assert stats["records"] >= 2
        assert 0 <= stats["success_rate"] <= 1

        raw = "\n".join(p.read_text(encoding="utf-8")
                        for p in eng.trajectories.dir.glob("trajectory-*.jsonl"))
        assert secret not in raw, "轨迹落盘必须脱敏"

        exported = eng.trajectories.export_alpaca(min_score=0)
        rows = json.loads(exported.read_text(encoding="utf-8"))
        assert isinstance(rows, list) and rows
        assert eng.trajectories.clear() >= 1
        assert eng.trajectories.stats()["records"] == 0
    finally:
        eng.close()


# --------------------------------------------------------------------------
# 三层进化
# --------------------------------------------------------------------------
def test_evolver_disabled_and_lock(tmp_path):
    disabled = Engine(home=tmp_path / "d1", overrides={"evolution": {"enabled": False}})
    try:
        report = disabled.evolve("L2")
        assert report.triggered is False
        assert any("禁用" in reason for reason in report.reasons)
    finally:
        disabled.close()

    eng = Engine(home=tmp_path / "d2")
    try:
        eng.evolver.lock_path.write_text(
            json.dumps({"pid": 1, "ts": datetime.now().isoformat(timespec="seconds")}),
            encoding="utf-8")
        busy = eng.evolve("L2")
        assert any("运行中" in reason for reason in busy.reasons)
        assert eng.evolver.lock_path.exists()

        eng.evolver.lock_path.write_text(
            json.dumps({"pid": 1, "ts": (datetime.now() - timedelta(days=2)).isoformat(timespec="seconds")}),
            encoding="utf-8")
        stale = eng.evolve("L2")
        assert not any("运行中" in reason for reason in stale.reasons)
        assert not eng.evolver.lock_path.exists(), "陈旧锁应被回收并在结束时释放"
    finally:
        eng.close()


def test_evolver_l1_creates_skill_and_skips_duplicate(rich_engine):
    report = rich_engine.run_task("修复 Python 语法错误")
    result = rich_engine.evolver.evolve("L1", force=True, source=report)
    assert result.skills_created, result.reasons
    assert rich_engine.skills.exists(result.skills_created[0])

    again = rich_engine.evolver.evolve("L1", force=True, source=report)
    assert again.skills_created == []
    assert any("重复" in reason for reason in again.reasons)


def test_evolver_l2_proposal_without_evaluator(rich_engine):
    rich_engine.run_task("修复 Python 语法错误")
    report = rich_engine.evolver.evolve("L2", force=True)
    assert report.proposals, report.reasons
    assert any("无评估器" in reason for reason in report.reasons)
    assert rich_engine.evolver.status()["proposals"] >= 1


def test_evolver_l2_promote_and_rollback(tmp_path, rich_output):
    def evaluator(task, text):
        return 95.0 if "质量约束" in text else 80.0

    eng = Engine(home=tmp_path / "promo",
                 executor=lambda task, ctx: {"success": True, "output": rich_output,
                                             "tool_calls": 6, "steps": ["复现", "定位"]},
                 evaluator=evaluator)
    try:
        eng.run_task("修复 Python 语法错误")
        report = eng.evolve("L2", force=True)
        assert report.promoted, report.reasons
        assert report.triggered is True
        assert eng.evolver.status()["prompts"]["debug"]["version"] == 2

        rolled = eng.evolver.rollback("debug")
        assert rolled["ok"] is True and rolled["version"] == 1
        assert eng.evolver.rollback("missing")["ok"] is False
        assert eng.evolver.rollback("debug")["ok"] is False, "无历史版本时应拒绝"
    finally:
        eng.close()


def test_evolver_l3_export(rich_engine):
    disabled = rich_engine.evolve("L3")
    assert any("L3 已禁用" in reason for reason in disabled.reasons)

    rich_engine.run_task("修复 Python 语法错误")
    forced = rich_engine.evolve("L3", force=True)
    assert forced.triggered is True
    path = forced.metrics["export_path"]
    assert forced.metrics["samples"] >= 1
    assert path.endswith("export_alpaca.json")


def test_evolver_prompt_for(engine):
    assert "调试" in engine.prompt_for("debug")
    assert engine.prompt_for("unknown-scene")
