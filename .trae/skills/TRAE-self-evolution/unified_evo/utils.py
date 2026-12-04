# -*- coding: utf-8 -*-
"""无第三方依赖的通用工具：分词、相似度、原子写、脱敏、时间。"""
from __future__ import annotations

import hashlib
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Sequence, Set

_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
_ASCII_WORD = re.compile(r"[a-zA-Z0-9_]{2,}")
_SECRET_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9_\-]{8,})"),
    re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|secret|password)\b(\s*[:=]\s*)([^\s,;\"']+)"),
    re.compile(r"(?i)\bBearer\s+([A-Za-z0-9._\-]{8,})"),
]
_STOP = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was",
    "的", "了", "和", "与", "是", "在", "我", "你", "他", "它", "们",
}


def tokenize(text: str) -> List[str]:
    """中英混合分词。

    中文按二元组切分（无需词典，避免 jieba 依赖），英文/数字按词切分。
    输出保持首次出现顺序并去重，便于生成稳定的检索键。
    """
    if not text:
        return []
    lowered = text.lower()
    tokens: List[str] = []
    for run in _CJK_RUN.findall(lowered):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    tokens.extend(_ASCII_WORD.findall(lowered))
    seen: Set[str] = set()
    ordered: List[str] = []
    for tok in tokens:
        if tok in _STOP or tok in seen:
            continue
        seen.add(tok)
        ordered.append(tok)
    return ordered


def keyword_list(text: str, limit: int = 8) -> List[str]:
    """提炼关键词：优先较长的中文片段与英文词，长度短者降权。"""
    toks = tokenize(text)
    toks.sort(key=lambda t: (-len(t), t))
    return toks[:limit]


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "ignore")).hexdigest()


def clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, float(value)))


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def parse_iso(value: str) -> datetime:
    """宽松解析 ISO 时间；失败时返回当前时间，调用方无需 try/except。"""
    if not value:
        return datetime.now()
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except (TypeError, ValueError):
        return datetime.now()


def atomic_write(path: Path, text: str, encoding: str = "utf-8") -> None:
    """同目录临时文件 + os.replace，避免写入中断造成半截文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp_", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def redact(text: str) -> str:
    """对日志/轨迹中的密钥做最小化脱敏。"""
    if not text:
        return ""
    out = _SECRET_PATTERNS[0].sub("sk-***", text)
    out = _SECRET_PATTERNS[1].sub(lambda m: f"{m.group(1)}{m.group(2)}***", out)
    out = _SECRET_PATTERNS[2].sub(lambda m: f"Bearer ***", out)
    return out


def truncate(text: str, limit: int, suffix: str = "…") -> str:
    if text is None:
        return ""
    return text if len(text) <= limit else text[: max(0, limit - 1)] + suffix


def split_lines(text: str, max_items: int = 100) -> List[str]:
    """按行/分号切分，去空去重，保留原顺序。"""
    parts: Sequence[str] = re.split(r"[\r\n;；]+", text or "")
    seen, out = set(), []
    for part in parts:
        item = part.strip(" -•\t")
        if not item or item in seen:
            continue
        seen.add(item)
        out.append(item)
        if len(out) >= max_items:
            break
    return out


def ensure_text(value, default: str = "") -> str:
    if value is None:
        return default
    return value if isinstance(value, str) else str(value)
