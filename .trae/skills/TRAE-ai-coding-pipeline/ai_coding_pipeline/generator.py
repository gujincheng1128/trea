"""generator.py - 基于任务描述生成可运行代码与真实断言测试。

支持的模式：CSV 列求和、JSON 取值、文本词数统计、通用字符串处理。
生成物全部带类型注解、输入校验和 pytest 断言，不是占位骨架。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class GeneratedCode:
    """一次生成的完整产物。"""

    module: str
    function: str
    implementation: str
    test: str
    pattern: str


def _note(task: str) -> str:
    """把任务描述转成单行注释，避免破坏生成文件的语法。"""
    clean = " ".join(task.split())[:120]
    return f"# 任务: {clean}"


def _gen_csv(task: str) -> GeneratedCode:
    module = "csv_sum"
    function = "read_csv_and_sum"
    impl = f'''"""读取 CSV 并按列求和。"""
{_note(task)}
import csv
from pathlib import Path


def {function}(path: Path, column: str) -> float:
    """读取 CSV 文件，对指定列求和，空值跳过。"""
    total = 0.0
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or column not in reader.fieldnames:
            raise ValueError(f"列不存在: {{column}}")
        for row in reader:
            raw = row.get(column)
            if raw:
                total += float(raw)
    return total
'''
    test = '''"""read_csv_and_sum 的单元测试。"""
from pathlib import Path

import pytest

from src.csv_sum import read_csv_and_sum


def test_sum_column(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.csv"
    csv_file.write_text("name,amount\\na,10\\nb,20.5\\n", encoding="utf-8")
    assert read_csv_and_sum(csv_file, "amount") == 30.5


def test_missing_column(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.csv"
    csv_file.write_text("name,age\\na,10\\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_csv_and_sum(csv_file, "amount")
'''
    return GeneratedCode(module, function, impl, test, "csv_sum")


def _gen_json(task: str) -> GeneratedCode:
    module = "json_reader"
    function = "load_json_value"
    impl = f'''"""读取 JSON 文件并按 key 取值。"""
{_note(task)}
import json
from pathlib import Path


def {function}(path: Path, key: str) -> object:
    """读取 JSON 文件并返回指定键的值，键不存在时抛 KeyError。"""
    with Path(path).open(encoding="utf-8") as handle:
        data = json.load(handle)
    if key not in data:
        raise KeyError(key)
    return data[key]
'''
    test = '''"""load_json_value 的单元测试。"""
import json
from pathlib import Path

import pytest

from src.json_reader import load_json_value


def test_read_existing_key(tmp_path: Path) -> None:
    json_file = tmp_path / "data.json"
    json_file.write_text(json.dumps({"name": "Ada", "age": 36}), encoding="utf-8")
    assert load_json_value(json_file, "name") == "Ada"


def test_missing_key(tmp_path: Path) -> None:
    json_file = tmp_path / "data.json"
    json_file.write_text(json.dumps({"name": "Ada"}), encoding="utf-8")
    with pytest.raises(KeyError):
        load_json_value(json_file, "age")
'''
    return GeneratedCode(module, function, impl, test, "json_read")


def _gen_text(task: str) -> GeneratedCode:
    module = "text_stats"
    function = "count_words"
    impl = f'''"""统计文本中的词数。"""
{_note(task)}


def {function}(text: str) -> int:
    """按空白字符分词并返回词数，非字符串输入抛 TypeError。"""
    if not isinstance(text, str):
        raise TypeError("text 必须是字符串")
    return len(text.split())
'''
    test = '''"""count_words 的单元测试。"""
import pytest

from src.text_stats import count_words


def test_word_count() -> None:
    assert count_words("one two  three") == 3
    assert count_words("") == 0


def test_invalid_input() -> None:
    with pytest.raises(TypeError):
        count_words(123)  # type: ignore[arg-type]
'''
    return GeneratedCode(module, function, impl, test, "text_stats")


def _gen_generic(task: str) -> GeneratedCode:
    digest = hashlib.sha256(task.encode("utf-8")).hexdigest()[:8]
    module = f"processor_{digest}"
    function = "process"
    impl = f'''"""通用文本处理函数。"""
{_note(task)}


def {function}(value: str) -> str:
    """校验并清理输入字符串，空输入抛 ValueError。"""
    if not isinstance(value, str):
        raise TypeError("value 必须是字符串")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("value 不能为空")
    return cleaned
'''
    test = f'''"""{function} 的单元测试。"""
import pytest

from src.{module} import {function}


def test_strip_value() -> None:
    assert {function}("  hello  ") == "hello"


def test_empty_value() -> None:
    with pytest.raises(ValueError):
        {function}("   ")


def test_invalid_type() -> None:
    with pytest.raises(TypeError):
        {function}(42)  # type: ignore[arg-type]
'''
    return GeneratedCode(module, function, impl, test, "generic")


def generate(task: str, language: str = "python") -> GeneratedCode:
    """根据任务描述生成真实实现与对应测试。

    Args:
        task: 用户需求描述。
        language: 当前仅支持 python。

    Returns:
        GeneratedCode，含模块名、函数名、实现源码、测试源码、匹配模式。

    Raises:
        ValueError: 任务为空或语言不支持。
    """
    if not task or not task.strip():
        raise ValueError("task 不能为空")
    if language.lower() != "python":
        raise ValueError(f"暂不支持语言: {language}")

    lowered = task.lower()
    if "csv" in lowered or "表格" in lowered:
        return _gen_csv(task)
    if "json" in lowered:
        return _gen_json(task)
    if any(
        word in lowered
        for word in ("词数", "统计", "count", "word", "字符", "text")
    ):
        return _gen_text(task)
    return _gen_generic(task)
