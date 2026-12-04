"""SOP hardening tests: logger levels/redaction, safety gates, preflight, doctor.

Added in v1.0.1 for release SOP items #7 (logging) / #8 (feature gates) /
#9 (monitoring entry). Regression-proof for the three gaps found in audit.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import Config  # noqa: E402
from core.engine import Engine  # noqa: E402
from core.logger import Logger  # noqa: E402
from core.types import ConfigError  # noqa: E402


class TestLogger:
    def test_four_levels_and_redaction(self):
        buf = io.StringIO()
        log = Logger(stream=buf)
        log.ok("done")
        log.info("progress")
        log.warn("careful sk-abcdefghijklmnopqrstuvwxyz flagged")
        log.fail("boom")
        out = buf.getvalue()
        assert "[OK]" in out and "[INFO]" in out and "[WARN]" in out and "[FAIL]" in out
        assert "sk-***" in out
        assert "abcdefghijklmnopqrstuvwxyz" not in out

    def test_min_level_filters_low_severity(self):
        buf = io.StringIO()
        log = Logger(stream=buf, min_level="WARN")
        log.ok("hidden")
        log.info("hidden")
        log.warn("shown")
        out = buf.getvalue()
        assert "[OK]" not in out and "[INFO]" not in out and "[WARN]" in out


class TestSafetyGate:
    def test_credits_unconfirmed_blocks_chat(self):
        cfg = Config({"safety": {"credits_confirmed": False}})
        engine = Engine("/tmp/lec_sop_gate_1", cfg)
        from core.types import LLMError

        with pytest.raises(ConfigError, match="credits not confirmed"):
            engine.llm.chat([{"role": "user", "content": "hi"}])

    def test_allow_live_llm_false_blocks_probe(self):
        cfg = Config({"safety": {"allow_live_llm": False, "credits_confirmed": True}})
        engine = Engine("/tmp/lec_sop_gate_2", cfg)
        with pytest.raises(ConfigError, match="live LLM disabled"):
            engine.llm.probe()

    def test_confirmed_allows_past_gate_even_without_key(self):
        cfg = Config({"safety": {"credits_confirmed": True}, "llm": {"providers": []}})
        engine = Engine("/tmp/lec_sop_gate_3", cfg)
        from core.types import LLMError

        # Gate passes, but no provider/key -> LLMError (not ConfigError).
        with pytest.raises(LLMError, match="no provider"):
            engine.llm.chat([{"role": "user", "content": "hi"}])


class TestPreflight:
    def test_preflight_pass_and_doctor_safety_fields(self, tmp_path):
        engine = Engine(tmp_path, Config())
        verdict = engine.preflight()
        assert verdict["ok"] is True
        assert verdict["exit_code"] == 0
        assert "safety" in verdict
        health = engine.doctor()
        assert "safety" in health
        assert health["safety"]["credits_confirmed"] is False

    def test_preflight_fails_on_disabled_live_llm(self, tmp_path):
        cfg = Config({"safety": {"allow_live_llm": False}})
        engine = Engine(tmp_path, cfg)
        verdict = engine.preflight()
        assert verdict["ok"] is False
        assert verdict["exit_code"] == 2
        assert any("live LLM disabled" in p for p in verdict["problems"])
