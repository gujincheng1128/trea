"""Integration tests: engine assembly, closed loop, resume, GEPA, packaging, CLI."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import Config, Engine, __version__  # noqa: E402
from core.evolver import GEPAEngine  # noqa: E402
from core.packaging import CompilePipeline  # noqa: E402
from core.types import TaskState  # noqa: E402


@pytest.fixture
def engine(tmp_path):
    return Engine(tmp_path / "ws", Config())


def test_engine_doctor(engine):
    report = engine.doctor()
    assert report["version"] == __version__
    assert "memory" in report and "skills" in report and "toolchain" in report


def test_engine_run_task_done(engine):
    result = engine.run_task(
        task="修复登录 bug 并验证",
        criteria=[
            {"type": "text_matches", "spec": "pass", "required": True},
            {"type": "metric", "spec": "coverage>=80", "required": True},
        ],
        execute=lambda task: "all tests pass",
        metrics={"coverage": 92},
    )
    assert result.state == TaskState.DONE
    assert result.score > 0
    assert result.trajectory_id
    assert result.phases_completed == ["observe", "reuse", "execute", "reflect", "deposit", "flow"]


def test_engine_run_task_resume(engine):
    criteria = [
        {"type": "text_matches", "spec": "OK", "required": True},
        {"type": "metric", "spec": "x>=1", "required": True},
    ]
    engine.run_task("断点续跑测试", criteria, lambda t: "OK", task_id="resume1", metrics={"x": 1})
    result = engine.run_task("断点续跑测试", criteria, lambda t: "OK", task_id="resume1", metrics={"x": 1})
    assert result.state == TaskState.DONE
    state = json.loads((engine.workspace / "pipeline_state.json").read_text(encoding="utf-8"))
    assert state["verdict"] == "DONE"


def test_engine_gate_failure_no_deposit(engine):
    result = engine.run_task(
        task="无法验收的任务",
        criteria=[{"type": "text_matches", "spec": "NEVER_MATCH", "required": True}],
        execute=lambda t: "output",
    )
    assert result.state != TaskState.DONE
    assert not result.deposited


def test_engine_guard(engine):
    verdict = engine.guard("普通文本")
    assert verdict["risk"] == "safe"
    with pytest.raises(Exception):
        engine.guard("rm -rf /")


def test_engine_dream(engine):
    for i in range(3):
        engine.memory.put_warm(
            __import__("core.types", fromlist=["MemoryItem"]).MemoryItem(
                key=f"d{i}", content=f"dream content {i}", importance=8.0, emotion=4.0, access_count=3
            )
        )
    report = engine.dream()
    assert report["replayed"] == 3


# ---------------- GEPA ---------------- #
def test_gepa_converges():
    engine = GEPAEngine(Config(), seed=7)
    best = engine.optimise("你是一个助手", lambda text: 0.9)
    assert 0 <= best.score <= 1.0
    assert best.version >= 1


def test_gepa_approval_gate():
    engine = GEPAEngine(Config())
    assert engine.approve(0.9) is True
    assert engine.approve(0.5) is False


def test_gepa_deterministic_with_seed():
    a = GEPAEngine(Config(), seed=123).optimise("prompt", lambda t: 0.5)
    b = GEPAEngine(Config(), seed=123).optimise("prompt", lambda t: 0.5)
    assert a.text == b.text


# ---------------- flywheel L2 gate ---------------- #
def test_flywheel_l2_without_evaluator_only_proposal(engine):
    candidate = __import__("core.evolver", fromlist=["Candidate"]).Candidate("prompt v2", 0.9, 2, True)
    status = engine.flywheel.propose_l2(candidate, evaluator=None, gain=2.0)
    assert status == "proposal_only"
    assert list((engine.workspace / "flywheel" / "proposals").glob("*.md"))


# ---------------- packaging ---------------- #
def test_packaging_toolchain_probe():
    pipeline = CompilePipeline(Config())
    tools = pipeline.check_toolchain()
    assert "python" in tools and tools["python"] is True


def test_packaging_bytecode(tmp_path):
    source = tmp_path / "app.py"
    source.write_text("def main():\n    return 1\n", encoding="utf-8")
    report = CompilePipeline(Config()).run_all(source, tmp_path / "dist", ["bytecode"])
    assert report.ok
    assert report.results[0].name == "bytecode"


def test_packaging_missing_source(tmp_path):
    with pytest.raises(Exception):
        CompilePipeline(Config()).run_all(tmp_path / "none.py", tmp_path / "dist")


# ---------------- CLI ---------------- #
def test_cli_doctor(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "entry.py"), "--workspace", str(tmp_path / "ws"), "doctor"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["version"] == __version__


def test_cli_guard_dangerous(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "entry.py"), "--workspace", str(tmp_path / "ws"), "guard", "--text", "rm -rf /"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 1
    assert "error" in json.loads(proc.stderr)


def test_cli_selfcheck():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "entry.py"), "check"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    data = json.loads(proc.stdout)
    assert data["failed"] == 0
