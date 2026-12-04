# -*- coding: utf-8 -*-
"""pytest 共享夹具：全部使用临时 home，避免污染真实数据。"""
from __future__ import annotations

import pytest

from unified_evo import Engine

RICH_OUTPUT = """# 修复方案

## 结论

根因是参数未判空导致空指针异常，因此需要在解析入口先做校验，避免异常向上传播。

## 步骤

1. 复现问题并记录日志
2. 定位到 parse 函数缺少判空
3. 增加校验并运行测试
4. 回归验证并对比历史数据

## 证据

- 测试通过：pytest 12 passed
- 来源：issue #42 的复现记录
- 复现步骤已写入回归用例

## 对比

| 方案 | 成本 | 风险 |
| --- | --- | --- |
| 局部修补 | 低 | 低 |
| 重构解析层 | 高 | 中 |

```python
def parse(value):
    if value is None:
        return None
    return value.strip()
```

## 性能与安全

架构层面保留扩展点，数据流单向，性能开销可忽略，安全边界明确。
"""


@pytest.fixture
def engine(tmp_path):
    eng = Engine(home=tmp_path / "home")
    yield eng
    eng.close()


@pytest.fixture
def rich_output():
    return RICH_OUTPUT


@pytest.fixture
def rich_engine(tmp_path):
    def executor(task, context):
        return {
            "success": True,
            "output": RICH_OUTPUT,
            "steps": ["复现问题", "定位根因", "实施修复", "回归验证"],
            "tools_used": ["shell", "pytest"],
            "tool_calls": 6,
        }

    eng = Engine(home=tmp_path / "rich-home", executor=executor)
    yield eng
    eng.close()
