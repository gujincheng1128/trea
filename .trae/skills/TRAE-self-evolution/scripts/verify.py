# -*- coding: utf-8 -*-
"""独立自检脚本：无需安装，直接运行即可验证内核九项关键能力。

用法::

    python scripts/verify.py [--json]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cli import main  # noqa: E402  （需要在加入 sys.path 后导入）

if __name__ == "__main__":
    args = sys.argv[1:] or ["--json"]
    raise SystemExit(main(["verify", *args]))
