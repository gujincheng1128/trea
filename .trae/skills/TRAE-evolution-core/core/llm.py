"""OpenAI-compatible LLM client: free-tier-first routing, health probe, 429/5xx backoff.

No key -> no request. Stdlib-only (urllib). Provider list comes from config.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .config import Config
from .types import ConfigError, LLMError
from .utils import sanitize_text

DEFAULT_PROVIDERS: List[Dict[str, Any]] = [
    {
        "name": "nvidia_nim",
        "url": "https://integrate.api.nvidia.com/v1/chat/completions",
        "model": "meta/llama-3.1-70b-instruct",
        "env_key": "NVIDIA_API_KEY",
        "free_tier": True,
        "tier": "official",
    }
]


@dataclass
class ProviderHealth:
    name: str
    url: str
    ok: bool
    latency_ms: float = 0.0
    error: str = ""


@dataclass
class ChatResult:
    content: str
    provider: str
    model: str
    latency_ms: float = 0.0
    usage: Dict[str, Any] = field(default_factory=dict)


class LLMClient:
    def __init__(self, config: Config, env: Optional[Dict[str, str]] = None):
        self.config = config
        import os

        self._env = dict(env) if env is not None else dict(os.environ)
        self._providers: List[Dict[str, Any]] = (
            list(config.get("llm.providers", [])) or DEFAULT_PROVIDERS
        )

    def _key_for(self, provider: Dict[str, Any]) -> str:
        return self._env.get(provider.get("env_key", ""), "") or provider.get("key", "")

    def _guard_live(self, *, require_credits: bool = True) -> None:
        """SOP #8 preflight: block outbound calls until risk gates are acknowledged.

        - allow_live_llm=false disables all outbound traffic regardless of keys.
        - credits_confirmed=false (default) blocks credit-consuming chat calls;
          health probes still work so doctor/monitoring stay functional.
        """
        if not bool(self.config.get("safety.allow_live_llm", True)):
            raise ConfigError("live LLM disabled (safety.allow_live_llm=false)")
        if require_credits and not bool(self.config.get("safety.credits_confirmed", False)):
            raise ConfigError(
                "credits not confirmed: set safety.credits_confirmed=true to allow "
                "credit-consuming LLM calls"
            )

    def ranked(self) -> List[Dict[str, Any]]:
        """Free-tier first, then explicit rank, then definition order."""
        prefer = bool(self.config.get("llm.prefer_free_tier", True))
        providers = [p for p in self._providers if p.get("url") and self._key_for(p)]
        return sorted(
            providers,
            key=lambda p: (not (prefer and p.get("free_tier")), int(p.get("rank", 0))),
        )

    def probe(self, timeout: Optional[float] = None) -> List[ProviderHealth]:
        """One tiny request per configured provider; no key -> skip (no request).

        Health probes are exempt from credits_confirmed (monitoring must work when
        idle) but obey the master allow_live_llm switch.
        """
        self._guard_live(require_credits=False)
        timeout = timeout or float(self.config.get("llm.timeout", 30))
        results: List[ProviderHealth] = []
        for provider in self._providers:
            name = str(provider.get("name", "unknown"))
            url = str(provider.get("url", ""))
            key = self._key_for(provider)
            if not url or not key:
                results.append(ProviderHealth(name, url, False, error="no_url_or_key"))
                continue
            start = time.monotonic()
            try:
                body = json.dumps(
                    {
                        "model": provider.get("model", "default"),
                        "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
                        "max_tokens": 10,
                        "temperature": 0,
                    }
                ).encode("utf-8")
                request = urllib.request.Request(
                    url,
                    data=body,
                    headers={
                        "Authorization": f"Bearer {key}",
                        "Content-Type": "application/json",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    payload = json.loads(response.read().decode("utf-8", errors="replace"))
                content = payload.get("choices", [{}])[0].get("message", {}).get("content", "")
                results.append(
                    ProviderHealth(
                        name,
                        url,
                        bool(str(content).strip()),
                        (time.monotonic() - start) * 1000,
                    )
                )
            except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError) as exc:
                results.append(
                    ProviderHealth(name, url, False, (time.monotonic() - start) * 1000, sanitize_text(str(exc))[:120])
                )
        return results

    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> ChatResult:
        """Try providers in ranked order; exponential backoff on 429/5xx."""
        self._guard_live(require_credits=True)
        providers = self.ranked()
        if not providers:
            raise LLMError("no provider with a usable key; refusing to send request")
        timeout = timeout or float(self.config.get("llm.timeout", 30))
        max_retries = int(self.config.get("llm.max_retries", 3))
        base_backoff = float(self.config.get("llm.base_backoff", 1.0))
        errors: List[str] = []

        for provider in providers:
            for attempt in range(max_retries + 1):
                try:
                    return self._call(provider, messages, model, timeout)
                except urllib.error.HTTPError as exc:
                    code = exc.code
                    errors.append(f"{provider.get('name')}:HTTP_{code}")
                    if code == 429 or 500 <= code < 600:
                        if attempt < max_retries:
                            time.sleep(min(8.0, base_backoff * (2 ** attempt)))
                            continue
                    break  # 4xx (except 429): do not retry, try next provider
                except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
                    errors.append(f"{provider.get('name')}:{sanitize_text(str(exc))[:80]}")
                    break
        raise LLMError("all providers failed: " + "; ".join(errors[-5:]))

    def _call(
        self,
        provider: Dict[str, Any],
        messages: List[Dict[str, str]],
        model: Optional[str],
        timeout: float,
    ) -> ChatResult:
        start = time.monotonic()
        payload = {
            "model": model or provider.get("model", "default"),
            "messages": messages,
            "temperature": 0.2,
        }
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            str(provider["url"]),
            data=body,
            headers={
                "Authorization": f"Bearer {self._key_for(provider)}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8", errors="replace"))
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        return ChatResult(
            content=str(content),
            provider=str(provider.get("name", "unknown")),
            model=str(payload["model"]),
            latency_ms=(time.monotonic() - start) * 1000,
            usage=data.get("usage", {}),
        )
