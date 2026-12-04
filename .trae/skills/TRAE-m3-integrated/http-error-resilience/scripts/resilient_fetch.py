"""
HTTP Error Resilience — resilient fetch with logging, retry, and continuation.

Handles: 429 (rate limit), 404 (not found), 500/502/503/504 (server errors).
Logs errors and continues instead of aborting the entire query flow.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResilientConfig:
    """Configuration for resilient HTTP requests."""
    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    backoff_factor: float = 2.0
    log_errors: bool = True
    retryable_codes: frozenset[int] = frozenset({429, 500, 502, 503, 504})
    continue_on_codes: frozenset[int] = frozenset({404})


@dataclass(frozen=True)
class ResilientResult:
    """Result of a resilient fetch operation."""
    success: bool
    data: Any
    error: Optional[str]
    status_code: Optional[int]
    attempts: int


def _should_retry(status_code: int, config: ResilientConfig) -> bool:
    return status_code in config.retryable_codes


def _should_continue(status_code: int, config: ResilientConfig) -> bool:
    return status_code in config.continue_on_codes


def _calculate_delay(attempt: int, config: ResilientConfig) -> float:
    delay = config.base_delay * (config.backoff_factor ** attempt)
    return min(delay, config.max_delay)


def _log_error(config: ResilientConfig, message: str) -> None:
    if config.log_errors:
        logger.warning(message)


def resilient_fetch_sync(
    fetch_fn: Callable[[], tuple[int, Any]],
    config: Optional[ResilientConfig] = None
) -> ResilientResult:
    """
    Execute a synchronous fetch with retry/continuation logic.

    Args:
        fetch_fn: Callable that returns (status_code, data).
                  Should raise on network/transport errors.
        config: ResilientConfig instance (uses defaults if None).

    Returns:
        ResilientResult with success flag, data, error info, status code, and attempt count.
    """
    config = config or ResilientConfig()
    last_error: Optional[str] = None
    last_status: Optional[int] = None

    for attempt in range(config.max_retries + 1):
        try:
            status_code, data = fetch_fn()
            last_status = status_code

            if 200 <= status_code < 300:
                return ResilientResult(
                    success=True,
                    data=data,
                    error=None,
                    status_code=status_code,
                    attempts=attempt + 1
                )

            if _should_continue(status_code, config):
                _log_error(config, f"HTTP {status_code}: continuing without retry (attempt {attempt + 1})")
                return ResilientResult(
                    success=False,
                    data=None,
                    error=f"HTTP {status_code}",
                    status_code=status_code,
                    attempts=attempt + 1
                )

            if _should_retry(status_code, config) and attempt < config.max_retries:
                delay = _calculate_delay(attempt, config)
                _log_error(config, f"HTTP {status_code}: retrying in {delay:.1f}s (attempt {attempt + 1}/{config.max_retries + 1})")
                time.sleep(delay)
                continue

            # Non-retryable error or max retries exceeded
            _log_error(config, f"HTTP {status_code}: failed after {attempt + 1} attempts")
            return ResilientResult(
                success=False,
                data=None,
                error=f"HTTP {status_code}",
                status_code=status_code,
                attempts=attempt + 1
            )

        except Exception as e:
            last_error = str(e)
            if attempt < config.max_retries:
                delay = _calculate_delay(attempt, config)
                _log_error(config, f"Exception: {e}, retrying in {delay:.1f}s (attempt {attempt + 1}/{config.max_retries + 1})")
                time.sleep(delay)
                continue

            _log_error(config, f"Exception after {attempt + 1} attempts: {e}")
            return ResilientResult(
                success=False,
                data=None,
                error=last_error,
                status_code=last_status,
                attempts=attempt + 1
            )

    # Should not reach here, but safety fallback
    return ResilientResult(
        success=False,
        data=None,
        error=last_error or "Unknown error",
        status_code=last_status,
        attempts=config.max_retries + 1
    )


async def resilient_fetch_async(
    fetch_fn: Callable[[], Any],  # awaitable returning (status_code, data)
    config: Optional[ResilientConfig] = None
) -> ResilientResult:
    """
    Execute an asynchronous fetch with retry/continuation logic.

    Args:
        fetch_fn: Async callable that returns (status_code, data).
        config: ResilientConfig instance (uses defaults if None).

    Returns:
        ResilientResult with success flag, data, error info, status code, and attempt count.
    """
    import asyncio

    config = config or ResilientConfig()
    last_error: Optional[str] = None
    last_status: Optional[int] = None

    for attempt in range(config.max_retries + 1):
        try:
            status_code, data = await fetch_fn()
            last_status = status_code

            if 200 <= status_code < 300:
                return ResilientResult(
                    success=True,
                    data=data,
                    error=None,
                    status_code=status_code,
                    attempts=attempt + 1
                )

            if _should_continue(status_code, config):
                _log_error(config, f"HTTP {status_code}: continuing without retry (attempt {attempt + 1})")
                return ResilientResult(
                    success=False,
                    data=None,
                    error=f"HTTP {status_code}",
                    status_code=status_code,
                    attempts=attempt + 1
                )

            if _should_retry(status_code, config) and attempt < config.max_retries:
                delay = _calculate_delay(attempt, config)
                _log_error(config, f"HTTP {status_code}: retrying in {delay:.1f}s (attempt {attempt + 1}/{config.max_retries + 1})")
                await asyncio.sleep(delay)
                continue

            _log_error(config, f"HTTP {status_code}: failed after {attempt + 1} attempts")
            return ResilientResult(
                success=False,
                data=None,
                error=f"HTTP {status_code}",
                status_code=status_code,
                attempts=attempt + 1
            )

        except Exception as e:
            last_error = str(e)
            if attempt < config.max_retries:
                delay = _calculate_delay(attempt, config)
                _log_error(config, f"Exception: {e}, retrying in {delay:.1f}s (attempt {attempt + 1}/{config.max_retries + 1})")
                await asyncio.sleep(delay)
                continue

            _log_error(config, f"Exception after {attempt + 1} attempts: {e}")
            return ResilientResult(
                success=False,
                data=None,
                error=last_error,
                status_code=last_status,
                attempts=attempt + 1
            )

    return ResilientResult(
        success=False,
        data=None,
        error=last_error or "Unknown error",
        status_code=last_status,
        attempts=config.max_retries + 1
    )


# Convenience adapters for popular HTTP libraries

def make_httpx_fetch(client) -> Callable[[str], tuple[int, Any]]:
    """Create a fetch function for httpx.Client."""
    def fetch(url: str) -> tuple[int, Any]:
        resp = client.get(url)
        return resp.status_code, resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text
    return fetch


def make_requests_fetch(session) -> Callable[[str], tuple[int, Any]]:
    """Create a fetch function for requests.Session."""
    def fetch(url: str) -> tuple[int, Any]:
        resp = session.get(url)
        return resp.status_code, resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text
    return fetch


async def make_httpx_async_fetch(client) -> Callable[[str], Any]:
    """Create an async fetch function for httpx.AsyncClient."""
    async def fetch(url: str) -> tuple[int, Any]:
        resp = await client.get(url)
        return resp.status_code, resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text
    return fetch


async def make_aiohttp_fetch(session) -> Callable[[str], Any]:
    """Create an async fetch function for aiohttp.ClientSession."""
    async def fetch(url: str) -> tuple[int, Any]:
        async with session.get(url) as resp:
            text = await resp.text()
            if resp.headers.get("content-type", "").startswith("application/json"):
                import json
                return resp.status, json.loads(text)
            return resp.status, text
    return fetch