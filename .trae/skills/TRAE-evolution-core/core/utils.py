"""Pure helpers: atomic IO, redaction, tokenisation, similarity, time.

No I/O side effects at import time. All functions are deterministic except `now()`.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

from .types import ConfigError

_SANITIZE_PATTERNS: Tuple[Tuple[str, str], ...] = (
    (r"\bsk-[A-Za-z0-9_-]{16,}\b", "sk-***"),
    (r"\bnvapi-[A-Za-z0-9_-]{16,}\b", "nvapi-***"),
    (r"\bBearer\s+[A-Za-z0-9._-]{12,}", "Bearer ***"),
)

_SENSITIVE_KEYS = frozenset({"api_key", "apikey", "token", "secret", "password", "authorization"})

_CJK = re.compile(r"[\u4e00-\u9fff]")
_WORD = re.compile(r"[a-zA-Z0-9]+")


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat()


def atomic_write_json(path: Path, payload: Any) -> None:
    """Write via temp file + os.replace so readers never see a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, str(path))
    except BaseException:
        # cleanup only our own temp file; re-raise so callers can react
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def read_json(path: Path, default: Any = None) -> Any:
    """Read JSON; return `default` only for a missing file (not for corruption)."""
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def sanitize_text(text: str) -> str:
    """Redact known secret shapes from free text."""
    out = text
    for pattern, replacement in _SANITIZE_PATTERNS:
        out = re.sub(pattern, replacement, out)
    return out


def sanitize_dict(data: Any) -> Any:
    """Recursively redact values under sensitive keys and secret-shaped strings."""
    if isinstance(data, dict):
        result: Dict[str, Any] = {}
        for key, value in data.items():
            if str(key).lower() in _SENSITIVE_KEYS:
                result[key] = "***"
            else:
                result[key] = sanitize_dict(value)
        return result
    if isinstance(data, list):
        return [sanitize_dict(item) for item in data]
    if isinstance(data, str):
        return sanitize_text(data)
    return data


def tokenize(text: str) -> List[str]:
    """Chinese per-character + English per-word (yanzi memory_manager)."""
    if not text:
        return []
    tokens: List[str] = list(_CJK.findall(text))
    tokens.extend(match.group(0).lower() for match in _WORD.finditer(text))
    return tokens


def jaccard(a: "Iterable[str]", b: "Iterable[str]") -> float:
    set_a, set_b = set(a), set(b)
    if not set_a and not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def tfidf_similarity(doc_a: str, doc_b: str) -> float:
    """Lightweight cosine TF-IDF over two documents (offline, stdlib-only)."""
    toks_a, toks_b = tokenize(doc_a), tokenize(doc_b)
    if not toks_a or not toks_b:
        return 0.0
    vocab = set(toks_a) | set(toks_b)
    idf = {term: math.log(2.0 / (1.0 + (term in toks_a) + (term in toks_b))) + 1.0 for term in vocab}

    def vector(tokens: List[str]) -> Dict[str, float]:
        counts: Dict[str, int] = {}
        for tok in tokens:
            counts[tok] = counts.get(tok, 0) + 1
        total = len(tokens)
        return {term: (count / total) * idf[term] for term, count in counts.items()}

    vec_a, vec_b = vector(toks_a), vector(toks_b)
    dot = sum(value * vec_b.get(term, 0.0) for term, value in vec_a.items())
    norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
    norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
    if not norm_a or not norm_b:
        return 0.0
    return min(1.0, dot / (norm_a * norm_b))


def classify_complexity(text: str, signal_count: int = 0) -> str:
    """Short task detection: <=60 chars AND <=8 words AND low signal count."""
    chars = len(text.strip())
    words = len(_WORD.findall(text))
    if chars <= 60 and words <= 8 and signal_count < 2:
        return "low"
    if signal_count >= 4 or chars > 1200:
        return "very_high"
    if signal_count >= 2:
        return "high"
    return "medium"


def clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def parse_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return default


def require(condition: bool, message: str) -> None:
    """Explicit precondition check (replaces silent `assert` in production paths)."""
    if not condition:
        raise ConfigError(message)


def iter_files(root: Path, suffix: str = ".py") -> Iterable[Path]:
    """Deterministic file walk; excludes caches and venv dirs."""
    skip = {"__pycache__", ".git", ".venv", "node_modules", ".pytest_cache"}
    for path in sorted(root.rglob(f"*{suffix}")):
        if any(part in skip for part in path.parts):
            continue
        yield path
