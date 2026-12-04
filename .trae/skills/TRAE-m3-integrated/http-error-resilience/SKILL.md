---
name: http-error-resilience
description: Handle HTTP errors (429, 404, 5xx) with logging and continuation instead of aborting the query flow. Use when building scrapers, API clients, or batch queries that must tolerate transient failures.
---

# HTTP Error Resilience

This skill provides a reusable pattern for handling specific HTTP error codes without interrupting the overall query/process flow.

## Error Codes Handled

| Code | Meaning | Default Action |
|------|---------|----------------|
| 429 | Too Many Requests (rate limited) | Log, wait with exponential backoff, retry |
| 404 | Not Found | Log as warning, continue to next item |
| 500 | Internal Server Error | Log, retry with backoff |
| 502 | Bad Gateway | Log, retry with backoff |
| 503 | Service Unavailable | Log, retry with backoff |
| 504 | Gateway Timeout | Log, retry with backoff |

## Core Principle

**Never let a single failed request stop the entire batch.** Log the error, optionally retry, then continue processing remaining items.

## Usage

Import and use the `resilient_fetch` function from `scripts/resilient_fetch.py`:

```python
from scripts.resilient_fetch import resilient_fetch, ResilientConfig

config = ResilientConfig(
    max_retries=3,
    base_delay=1.0,
    max_delay=60.0,
    backoff_factor=2.0,
    log_errors=True
)

results = []
for url in urls:
    result = resilient_fetch(url, config)
    if result.success:
        results.append(result.data)
    else:
        # Error already logged, continue to next URL
        pass
```

## Configuration Options

`ResilientConfig` parameters:
- `max_retries`: Maximum retry attempts for retryable errors (default: 3)
- `base_delay`: Initial delay between retries in seconds (default: 1.0)
- `max_delay`: Maximum delay cap in seconds (default: 60.0)
- `backoff_factor`: Exponential backoff multiplier (default: 2.0)
- `log_errors`: Whether to log errors (default: True)
- `retryable_codes`: Set of HTTP codes to retry (default: {429, 500, 502, 503, 504})
- `continue_on_codes`: Set of HTTP codes to log and continue without retry (default: {404})

## Return Value

`ResilientResult` named tuple:
- `success`: bool — whether the request ultimately succeeded
- `data`: Any — response data on success, None on failure
- `error`: str | None — error message if failed
- `status_code`: int | None — HTTP status code
- `attempts`: int — number of attempts made

## Integration

For `httpx`, `requests`, or `aiohttp` — the script provides adapter functions:
- `resilient_fetch_sync(client, url, config)` — sync version
- `resilient_fetch_async(client, url, config)` — async version
