# -*- coding: utf-8 -*-
"""基础层测试：工具函数、配置加载/校验、LLM 离线行为。"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from unified_evo import Config, LLMClient, LLMError
from unified_evo.config import DEFAULTS, deep_merge
from unified_evo.types import ConfigError
from unified_evo.utils import (atomic_write, clamp, ensure_text, jaccard,
                               keyword_list, now_iso, parse_iso, redact,
                               sha_text, split_lines, tokenize, truncate)


# --------------------------------------------------------------------------
# utils
# --------------------------------------------------------------------------
def test_tokenize_mixed_language():
    tokens = tokenize("修复 Python 语法错误，然后运行测试")
    for expected in ("修复", "语法", "python", "测试"):
        assert expected in tokens
    assert len(tokens) == len(set(tokens)), "分词结果必须去重"


def test_tokenize_empty_and_stopwords():
    assert tokenize("") == []
    assert tokenize("的 了 the and") == []


def test_jaccard_bounds():
    assert jaccard(["a", "b"], ["a", "b"]) == 1.0
    assert jaccard(["a"], ["b"]) == 0.0
    assert jaccard([], ["a"]) == 0.0
    assert 0 < jaccard(["a", "b"], ["b", "c"]) < 1


def test_clamp_and_truncate():
    assert clamp(-5) == 0.0
    assert clamp(150) == 100.0
    assert truncate("abcdef", 4) == "abc…"
    assert truncate(None, 10) == ""
    assert truncate("abc", 10) == "abc"


def test_sha_text_stable():
    assert sha_text("你好") == sha_text("你好")
    assert len(sha_text("你好")) == 64


def test_parse_iso_fallback():
    parsed = parse_iso("2026-01-01T00:00:00")
    assert parsed.year == 2026 and parsed.hour == 0
    assert isinstance(parse_iso("not-a-date"), datetime)
    assert isinstance(parse_iso(""), datetime)


def test_atomic_write_creates_parent_and_overwrites(tmp_path):
    target = tmp_path / "nested" / "a.txt"
    atomic_write(target, "第一版")
    assert target.read_text(encoding="utf-8") == "第一版"
    atomic_write(target, "第二版")
    assert target.read_text(encoding="utf-8") == "第二版"
    assert not list(target.parent.glob(".tmp_*")), "临时文件必须清理"


def test_redact_secrets():
    text = "api_key: sk-abcdefgh12345678\nBearer abcdefgh12345678\npassword=p@ssw0rd!"
    out = redact(text)
    assert "abcdefgh12345678" not in out
    assert "p@ssw0rd" not in out
    assert "Bearer ***" in out
    assert redact("") == ""


def test_split_lines_and_misc():
    assert split_lines("a;b\n\nc;a") == ["a", "b", "c"]
    assert split_lines("", 5) == []
    assert ensure_text(None) == ""
    assert ensure_text(12) == "12"
    assert now_iso()[:2] == "20"
    assert len(keyword_list("修复 Python 语法错误")) <= 8


# --------------------------------------------------------------------------
# config
# --------------------------------------------------------------------------
def test_default_config_loads_skill_yaml():
    cfg = Config.load()
    assert cfg.get("version") == "5.0.0"
    assert cfg.get("memory.recall_top_k") == 5
    weights = cfg.normalized_weights("scorer")
    assert abs(sum(weights.values()) - 1.0) < 1e-9


def test_deep_merge_ignores_none():
    merged = deep_merge({"a": {"b": 1}, "c": 2}, {"a": {"b": None, "d": 3}, "c": None})
    assert merged == {"a": {"b": 1, "d": 3}, "c": 2}


def test_config_missing_file_raises(tmp_path):
    with pytest.raises(ConfigError):
        Config.load(tmp_path / "nope.yaml")


def test_config_invalid_json_raises(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigError):
        Config.load(bad)


def test_config_non_object_root_raises(tmp_path):
    bad = tmp_path / "list.json"
    bad.write_text("[1,2,3]", encoding="utf-8")
    with pytest.raises(ConfigError):
        Config.load(bad)


def test_config_zero_weights_rejected(tmp_path):
    bad = tmp_path / "weights.json"
    bad.write_text(json.dumps({"scorer": {"weights": {k: 0 for k in DEFAULTS["scorer"]["weights"]}}}),
                   encoding="utf-8")
    with pytest.raises(ConfigError):
        Config.load(bad)


def test_config_home_override_and_dump(tmp_path):
    cfg = Config.load(None, {"home": str(tmp_path / "h")})
    assert cfg.home == (tmp_path / "h").resolve()
    dumped = cfg.dump(tmp_path / "out.json")
    reloaded = Config.load(dumped)
    assert reloaded.get("version") == "5.0.0"
    assert cfg.path is not None
    assert isinstance(cfg.to_dict(), dict)


def test_config_get_and_section_defaults():
    cfg = Config.load()
    assert cfg.get("不存在的键", "fallback") == "fallback"
    assert isinstance(cfg.section("memory"), dict)
    assert cfg.section("不存在") == {}


# --------------------------------------------------------------------------
# LLM（不联网）
# --------------------------------------------------------------------------
def test_llm_disabled_by_default(engine):
    llm = engine.llm
    assert llm.available is False
    assert llm.probe()["ok"] is False
    with pytest.raises(LLMError):
        llm.chat([{"role": "user", "content": "hi"}])


def test_llm_message_validation(tmp_path):
    cfg = Config.load(None, {"home": str(tmp_path / "h"),
                             "llm": {"enabled": True, "base_url": "http://localhost:1234/v1"}})
    llm = LLMClient(cfg)
    assert llm.available is True
    with pytest.raises(LLMError):
        llm.chat([])
    with pytest.raises(LLMError):
        llm.chat([{"role": "user"}])


def test_llm_extract_content():
    with pytest.raises(LLMError):
        LLMClient._extract_content({})
    with pytest.raises(LLMError):
        LLMClient._extract_content({"choices": [{"message": {}}]})
    assert LLMClient._extract_content({"choices": [{"message": {"content": "ok"}}]}) == "ok"


def test_llm_stats_shape(tmp_path):
    cfg = Config.load(None, {"home": str(tmp_path / "h")})
    stats = LLMClient(cfg).stats.to_dict()
    assert stats["calls"] == 0 and stats["total_tokens"] == 0
