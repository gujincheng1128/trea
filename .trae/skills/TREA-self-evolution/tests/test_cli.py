# -*- coding: utf-8 -*-
"""CLI 冒烟测试：所有子命令可执行，错误路径返回码正确。"""
from __future__ import annotations

import json

import pytest

from cli import main


def test_cli_status_and_config(tmp_path, capsys):
    home = str(tmp_path / "cli-home")
    assert main(["status", "--home", home, "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["version"] == "5.0.0"

    assert main(["config", "--home", home, "--json"]) == 0
    config = json.loads(capsys.readouterr().out)
    assert config["version"] == "5.0.0"


def test_cli_run(tmp_path, capsys):
    home = str(tmp_path / "cli-home")
    assert main(["run", "修复 Python 语法错误", "--home", home]) == 0
    out = capsys.readouterr().out
    assert "质量分" in out and "--- 输出 ---" in out


def test_cli_memory_and_trigger(tmp_path):
    home = str(tmp_path / "cli-home")
    assert main(["memory", "add", "这是用于测试的长期记忆内容", "--home", home]) == 0
    assert main(["memory", "search", "--query", "长期记忆", "--home", home, "--json"]) == 0
    assert main(["memory", "stats", "--home", home, "--json"]) == 0
    assert main(["memory", "consolidate", "--home", home]) == 0

    assert main(["trigger", "--record-error", "demo", "--home", home, "--json"]) == 0
    assert main(["trigger", "--add-gap", "2", "--home", home]) == 0
    assert main(["trigger", "--check", "--home", home]) == 0


def test_cli_skills_lifecycle(tmp_path):
    home = str(tmp_path / "cli-home")
    assert main(["skills", "create", "cli-demo", "--description", "命令行创建技能的测试描述",
                 "--step", "第一步", "--home", home, "--json"]) == 0
    assert main(["skills", "list", "--home", home, "--json"]) == 0
    assert main(["skills", "show", "cli-demo", "--home", home]) == 0
    assert main(["skills", "search", "--query", "cli-demo", "--home", home]) == 0
    assert main(["skills", "patch", "cli-demo", "--old", "## 执行步骤",
                 "--new", "## 执行步骤\n\n0. 预检", "--home", home, "--json"]) == 0
    assert main(["skills", "delete", "cli-demo", "--home", home, "--json"]) == 0
    assert main(["skills", "stats", "--home", home]) == 0


def test_cli_evolve_and_llm(tmp_path):
    home = str(tmp_path / "cli-home")
    assert main(["evolve", "--level", "L2", "--home", home, "--json"]) == 0
    assert main(["evolve", "--level", "L1", "--force", "--home", home]) == 0
    assert main(["llm", "probe", "--home", home, "--json"]) == 0
    assert main(["llm", "stats", "--home", home]) == 0


def test_cli_error_paths(tmp_path):
    home = str(tmp_path / "cli-home")
    assert main(["skills", "show", "missing", "--home", home]) == 2
    with pytest.raises(SystemExit):
        main([])


def test_cli_verify_end_to_end(capsys):
    code = main(["verify", "--json"])
    output = capsys.readouterr().out
    payload = json.loads(output)
    assert code == 0, payload
    assert payload["failed"] == 0
    assert payload["checks"]
