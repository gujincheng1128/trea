# -*- coding: utf-8 -*-
"""OpenAI 兼容 LLM 客户端（urllib 实现，零第三方依赖）。

只承担“可选增强”：未配置 api_key 时不发起任何网络请求，
所有上层能力都有离线降级路径，保证技能可离线运行。
"""
from __future__ import annotations

import json
import socket
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .config import Config
from .types import EvoError


class LLMError(EvoError):
    """LLM 调用失败（网络、鉴权、响应格式）。"""


@dataclass
class LLMStats:
    calls: int = 0
    failures: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    last_error: str = ""
    last_latency_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "calls": self.calls, "failures": self.failures,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.prompt_tokens + self.completion_tokens,
            "last_error": self.last_error,
            "last_latency_ms": round(self.last_latency_ms, 1),
        }


@dataclass
class LLMResponse:
    content: str
    model: str
    usage: Dict[str, int] = field(default_factory=dict)
    latency_ms: float = 0.0
    raw: Dict[str, Any] = field(default_factory=dict)


class LLMClient:
    RETRYABLE_HTTP = {408, 409, 425, 429, 500, 502, 503, 504}

    def __init__(self, config: Config):
        self.config = config
        section = config.section("llm")
        self.enabled = bool(section.get("enabled", False))
        self.base_url = str(section.get("base_url", "")).rstrip("/")
        self.api_key = str(section.get("api_key", "") or "")
        self.model = str(section.get("model", "gpt-4o-mini"))
        self.timeout = float(section.get("timeout_seconds", 30))
        self.max_retries = max(0, int(section.get("max_retries", 3)))
        self.temperature = float(section.get("temperature", 0.3))
        self.stats = LLMStats()
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        if not self.enabled or not self.base_url:
            return False
        if "localhost" in self.base_url or "127.0.0.1" in self.base_url:
            return True
        return bool(self.api_key)

    # ------------------------------------------------------------------
    def chat(self, messages: List[Dict[str, str]], model: Optional[str] = None,
             temperature: Optional[float] = None, timeout: Optional[float] = None) -> LLMResponse:
        if not messages:
            raise LLMError("messages 不能为空")
        if not self.available:
            raise LLMError("LLM 未启用或缺少 api_key")
        for msg in messages:
            if not isinstance(msg, dict) or "role" not in msg or "content" not in msg:
                raise LLMError("messages 元素必须包含 role/content")

        payload = {
            "model": model or self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else float(temperature),
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        url = f"{self.base_url}/chat/completions"
        last_error = ""
        for attempt in range(self.max_retries + 1):
            started = time.perf_counter()
            request = urllib.request.Request(url, data=body, method="POST")
            request.add_header("Content-Type", "application/json")
            if self.api_key:
                request.add_header("Authorization", f"Bearer {self.api_key}")
            try:
                with urllib.request.urlopen(request, timeout=timeout or self.timeout) as response:
                    raw = response.read().decode("utf-8", "replace")
                data = json.loads(raw)
                content = self._extract_content(data)
                usage = data.get("usage") or {}
                latency = (time.perf_counter() - started) * 1000
                with self._lock:
                    self.stats.calls += 1
                    self.stats.prompt_tokens += int(usage.get("prompt_tokens", 0) or 0)
                    self.stats.completion_tokens += int(usage.get("completion_tokens", 0) or 0)
                    self.stats.last_latency_ms = latency
                return LLMResponse(content, str(data.get("model", payload["model"])),
                                   {k: int(v) for k, v in usage.items() if isinstance(v, int)},
                                   latency, data)
            except urllib.error.HTTPError as exc:
                last_error = f"HTTP {exc.code}: {exc.reason}"
                if exc.code in self.RETRYABLE_HTTP and attempt < self.max_retries:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                break
            except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
                last_error = f"网络错误: {exc}"
                if attempt < self.max_retries:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                break
            except json.JSONDecodeError as exc:
                last_error = f"响应不是合法 JSON: {exc}"
                break
            except LLMError as exc:
                # 响应结构不合法属于不可重试错误，直接失败
                last_error = str(exc)
                break
        with self._lock:
            self.stats.failures += 1
            self.stats.last_error = last_error
        raise LLMError(last_error)

    @staticmethod
    def _extract_content(data: Dict[str, Any]) -> str:
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMError("响应缺少 choices")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if not isinstance(content, str):
            raise LLMError("响应缺少 message.content")
        return content

    def complete(self, prompt: str, system: Optional[str] = None) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return self.chat(messages).content

    def probe(self) -> Dict[str, Any]:
        """健康检查：/models 或一次最小对话，返回可读结果而不抛异常。"""
        if not self.available:
            return {"ok": False, "reason": "disabled_or_no_key", "base_url": self.base_url}
        url = f"{self.base_url}/models"
        request = urllib.request.Request(url, method="GET")
        if self.api_key:
            request.add_header("Authorization", f"Bearer {self.api_key}")
        try:
            with urllib.request.urlopen(request, timeout=min(10.0, self.timeout)) as response:
                data = json.loads(response.read().decode("utf-8", "replace"))
            models = [m.get("id") for m in data.get("data", []) if isinstance(m, dict)]
            return {"ok": True, "endpoint": "/models", "models": models[:20],
                    "count": len(models), "model": self.model}
        except Exception as exc:
            try:
                reply = self.complete("ping", system="只回复 pong")
                return {"ok": True, "endpoint": "/chat/completions", "sample": reply[:60]}
            except LLMError as inner:
                return {"ok": False, "reason": str(inner), "probe_error": str(exc)}
