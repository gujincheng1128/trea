"""Unit tests for core capability modules."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import __version__  # noqa: E402
from core.config import Config  # noqa: E402
from core.distiller import Distiller  # noqa: E402
from core.errors import ErrorRecovery, classify_error  # noqa: E402
from core.gate import Gate  # noqa: E402
from core.memory import Memory  # noqa: E402
from core.scorer import Scorer, grade_of  # noqa: E402
from core.skills import SkillRegistry  # noqa: E402
from core.trajectory import Trajectory  # noqa: E402
from core.trigger import Trigger  # noqa: E402
from core.types import (  # noqa: E402
    ConstitutionViolation,
    ErrorKind,
    GateType,
    KnowledgeStatus,
    MemoryItem,
    RiskLevel,
)


@pytest.fixture
def cfg():
    return Config()


@pytest.fixture
def ws(tmp_path):
    return tmp_path / "ws"


# ---------------- config ---------------- #
def test_config_defaults(cfg):
    assert cfg.get("version") == __version__
    assert cfg.get("trigger_threshold") == 40
    assert cfg.get("gepa.population_size") == 10
    assert cfg.get("nonexistent", "fallback") == "fallback"


def test_config_merge():
    merged = Config({"trigger_weights": {"error": 50}})
    assert merged.get("trigger_weights.error") == 50
    assert merged.get("trigger_weights.gap") == 30  # default retained


def test_config_validation_rejects_bad_threshold():
    with pytest.raises(Exception):
        Config({"trigger_threshold": 90, "deposit_threshold": 60})


# ---------------- scorer ---------------- #
def test_scorer_grades(cfg):
    s = Scorer(cfg)
    assert grade_of(95, cfg.get("score_grade")) == "S"
    assert grade_of(40, cfg.get("score_grade")) == "C"
    assert grade_of(10, cfg.get("score_grade")) == "D"
    empty = s.score("")
    assert empty.score == 0.0 and empty.grade == "D"


def test_scorer_reviewer_fusion(cfg):
    s = Scorer(cfg)
    text = "步骤1 验证来源 http://example.com 参考 1. 检查 2. 修复 -> 完成"
    pure = s.score(text)
    fused = s.score(text, reviewer_score=100)
    assert 0 <= fused.score <= 100
    assert set(pure.dimensions) == {
        "depth", "breadth", "novelty", "credibility", "density", "diversity", "actionability", "analysis"
    }


# ---------------- trigger ---------------- #
def test_trigger_pure_readonly(ws, cfg):
    t = Trigger(ws, cfg)
    before = t.snapshot()
    t.check()
    assert t.snapshot() == before  # check() never mutates


def test_trigger_normalisation(ws, cfg):
    t = Trigger(ws, cfg)
    t.mark_error(100000)
    t.mark_gap(100)
    result = t.check()
    assert 0 <= result["score"] <= 100, "score must be normalised / never overflow"


def test_trigger_cooldown(ws, cfg):
    t = Trigger(ws, cfg)
    t.mark_evolution_done()
    assert t.check()["level"] == "cooldown"


def test_trigger_no_baseline_no_perf(ws, cfg):
    t = Trigger(ws, cfg)
    t.mark_perf(0.9, has_baseline=False)
    assert t.snapshot()["perf_drop"] == 0.0


# ---------------- distiller ---------------- #
def test_distiller_quality_gate(ws, cfg):
    d = Distiller(ws, cfg)
    assert d.deposit("短", score=10) is None
    item = d.deposit("这是一个足够长的可复用知识点，包含具体步骤和来源说明。", score=80)
    assert item is not None
    assert d.deposit("这是一个足够长的可复用知识点，包含具体步骤和来源说明。", score=80) is None


def test_distiller_knowledge_state_machine(ws, cfg):
    d = Distiller(ws, cfg)
    item = d.deposit("确认的知识条目内容足够长以通过门禁测试", score=85)
    key = item.key
    assert d.set_status(key, KnowledgeStatus.CONFIRMED)
    assert d.verification_score(key) == 1.0
    assert not d.set_status(key, KnowledgeStatus.UNVERIFIED)  # invalid transition rejected


# ---------------- memory ---------------- #
def test_memory_layers_and_dream(ws, cfg):
    m = Memory(ws, cfg)
    m.freeze("identity", "龙儿")
    assert "龙儿" in m.get_frozen()
    for i in range(5):
        m.put_hot(MemoryItem(key=f"k{i}", content=f"内容{i}", importance=8.0, emotion=4.0))
        m.put_warm(MemoryItem(key=f"k{i}", content=f"内容{i} 关键词", importance=8.0, emotion=4.0, access_count=3))
    report = m.dream_consolidate()
    assert report["replayed"] == 5
    assert report["kept"] >= 1
    assert m.stats()["frozen"] == 1


def test_memory_redaction(ws, cfg):
    m = Memory(ws, cfg)
    m.freeze("secret", "sk-abcdefghijklmnopqrstuvwxyz123456")
    assert "sk-abcdef" not in m.get_frozen()
    assert "***" in m.get_frozen()


# ---------------- gate ---------------- #
def test_gate_dual_evidence(ws, cfg):
    g = Gate(ws, cfg)
    criteria = [
        {"type": "text_matches", "spec": "OK", "required": True},
        {"type": "metric", "spec": "coverage>=80", "required": True},
    ]
    result = g.evaluate(criteria, text="OK", metrics={"coverage": 90})
    assert result.exit_code == 0
    assert result.state.value == "done"


def test_gate_required_fail_is_continue(ws, cfg):
    g = Gate(ws, cfg)
    result = g.evaluate([{"type": "text_matches", "spec": "NEVER", "required": True}], text="hello")
    assert result.state.value == "continue"
    assert result.exit_code == 20


def test_gate_dangerous_command_blocked(ws, cfg):
    g = Gate(ws, cfg, constitution=__import__("core.constitution", fromlist=["Constitution"]).Constitution(ws, cfg))
    result = g.evaluate([{"type": "command", "spec": "rm -rf /", "required": True}])
    assert result.state.value == "continue"
    assert any("blocked" in c.detail for c in result.checks)


# ---------------- skills ---------------- #
def test_skills_patch_rollback(ws, cfg):
    r = SkillRegistry(ws, cfg)
    r.create("demo", "初始内容", evidence=True)
    r.patch("demo", "带证据的改进", evidence=True)
    assert r._skills["demo"]["version"] == 2
    r.patch("demo", "无证据的改进", evidence=False)
    assert r._skills["demo"]["state"] == "proposed"
    assert r.rollback("demo") is True


def test_skills_index_selfheal(ws, cfg):
    r = SkillRegistry(ws, cfg)
    r.index_path.write_text("CORRUPT", encoding="utf-8")
    r2 = SkillRegistry(ws, cfg)
    assert isinstance(r2._skills, dict)


# ---------------- trajectory ---------------- #
def test_trajectory_redaction_and_alpaca(ws, cfg):
    t = Trajectory(ws, cfg)
    tid = t.append({"task": "测试任务", "output": "sk-abcdefghijklmnopqrstuvwxyz", "context": "c", "state": "done"})
    assert tid
    records = t.read_all()
    assert "sk-abcdef" not in str(records)
    out = t.export_alpaca()
    assert out.exists()
    assert t.stats()["count"] == 1


# ---------------- errors ---------------- #
def test_error_classification():
    assert classify_error(TimeoutError()) == ErrorKind.TIMEOUT
    assert classify_error(PermissionError()) == ErrorKind.PERMISSION
    assert classify_error(FileNotFoundError()) == ErrorKind.NOT_FOUND
    assert classify_error(ValueError("bad")) == ErrorKind.UNKNOWN


def test_error_retry_backoff(cfg):
    er = ErrorRecovery(cfg)
    assert er.backoff(1) <= er.backoff(4)
    assert er.backoff(99) == 16.0
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise TimeoutError()
        return "ok"

    assert er.run_with_retry(flaky, sleep=lambda _: None) == "ok"
    assert calls["n"] == 3
