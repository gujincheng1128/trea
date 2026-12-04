"""Boundary and exception tests: empty inputs, malformed data, concurrency, security."""

from __future__ import annotations

import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import __version__  # noqa: E402
from core.config import Config  # noqa: E402
from core.constitution import Constitution  # noqa: E402
from core.distiller import Distiller  # noqa: E402
from core.gate import Gate  # noqa: E402
from core.memory import Memory  # noqa: E402
from core.scorer import Scorer  # noqa: E402
from core.skills import SkillRegistry  # noqa: E402
from core.trigger import Trigger  # noqa: E402
from core.types import (  # noqa: E402
    Acceptance,
    ConstitutionViolation,
    MemoryItem,
    RiskLevel,
)


@pytest.fixture
def cfg():
    return Config()


@pytest.fixture
def ws(tmp_path):
    return tmp_path / "ws"


# ---------------- boundary inputs ---------------- #
@pytest.mark.parametrize("text", ["", "   ", "\n\t", "中文", "a" * 100000])
def test_scorer_extremes(cfg, text):
    result = Scorer(cfg).score(text)
    assert 0 <= result.score <= 100


@pytest.mark.parametrize("bad", ["NOT_A_TYPE", "", None])
def test_gate_bad_acceptance_type(ws, cfg, bad):
    g = Gate(ws, cfg)
    with pytest.raises(Exception):
        Acceptance.from_dict({"type": bad, "spec": "x"})


def test_config_empty_file(tmp_path):
    empty = tmp_path / "c.json"
    empty.write_text("{}", encoding="utf-8")
    c = Config.load(empty)
    assert c.get("version") == __version__


def test_config_simple_yaml_fallback(tmp_path):
    yml = tmp_path / "c.yaml"
    yml.write_text("version: '9.9.9'\ntrigger_threshold: 30\n", encoding="utf-8")
    c = Config.load(yml)
    assert c.get("trigger_threshold") == 30


# ---------------- security ---------------- #
def test_constitution_blocks_banned_commands(ws, cfg):
    c = Constitution(ws, cfg)
    for cmd in ["rm -rf /", "mkfs.ext4 /dev/sda", "diskpart", "format c:"]:
        with pytest.raises(ConstitutionViolation):
            c.check_command(cmd)


def test_constitution_protected_paths(ws, cfg):
    c = Constitution(ws, cfg)
    with pytest.raises(ConstitutionViolation):
        c.check_path("/etc/passwd", write=True)


def test_constitution_risk_levels(ws, cfg):
    c = Constitution(ws, cfg)
    assert c.classify_risk("rm -rf /") == RiskLevel.CRITICAL
    assert c.classify_risk("普通查询") == RiskLevel.SAFE
    with pytest.raises(ConstitutionViolation):
        c.enforce("rm -rf / 现在执行")


def test_guarded_write_rollback(ws, cfg):
    c = Constitution(ws, cfg)
    target = ws / "file.txt"
    target.write_text("original", encoding="utf-8")
    token = c.guarded_write(target, "modified")
    assert target.read_text(encoding="utf-8") == "modified"
    c.rollback(token)
    assert target.read_text(encoding="utf-8") == "original"


def test_secret_redaction_patterns(ws, cfg):
    c = Constitution(ws, cfg)
    c.enforce("api_key = sk-abcdefghijklmnopqrstuvwxyz and Bearer abcdefghijklmnopqrst")
    audit = (ws / "constitution.jsonl").read_text(encoding="utf-8")
    assert "sk-abcdef" not in audit
    assert "Bearer abcdef" not in audit


# ---------------- concurrency ---------------- #
def test_memory_concurrent_hot_writes(ws, cfg):
    m = Memory(ws, cfg)

    def writer(i):
        m.put_hot(MemoryItem(key=f"k{i}", content=f"c{i}", importance=i % 10))

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(writer, range(200)))
    assert m.stats()["hot"] <= int(cfg.get("memory.hot_capacity", 100))


def test_trigger_concurrent_marks(ws, cfg):
    t = Trigger(ws, cfg)

    def mark(i):
        t.mark_reuse(hit=(i % 2 == 0))

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(mark, range(100)))
    state = t.snapshot()
    assert state["reuse_total"] == 100
    assert 0 <= state["reuse_hits"] <= 100


def test_skills_concurrent_create(ws, cfg):
    r = SkillRegistry(ws, cfg)

    def create(i):
        r.create(f"skill{i}", f"content {i}", evidence=True)

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(create, range(50)))
    assert r.stats()["total"] == 50


# ---------------- corrupt data resilience ---------------- #
def test_memory_corrupt_warm_skipped(ws, cfg):
    m = Memory(ws, cfg)
    (ws / "memory" / "warm.json").write_text(
        '{"good": {"key":"good","content":"x","importance":5,"created_at":"BAD"}, "bad": "not-a-dict"}',
        encoding="utf-8",
    )
    items = m.load_warm()
    assert isinstance(items, list)  # does not raise


def test_trajectory_corrupt_line_skipped(ws, cfg):
    from core.trajectory import Trajectory

    t = Trajectory(ws, cfg)
    t.path.write_text('{"task":"ok"}\nCORRUPT LINE\n{"task":"ok2"}\n', encoding="utf-8")
    assert t.stats()["count"] == 2
