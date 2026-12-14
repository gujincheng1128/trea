//! 异步 HTTP 抓取 + 超时 + 重试。
//!
//! reqwest 已启用 gzip / brotli / deflate 自动解压，这里只负责业务层面的
//! 超时与 retry 逻辑（网络错误、5xx 会重试；4xx 直接返回）。

use std::time::Duration;

use crate::error::AppError;

/// 拉取单个 URL 的响应体（文本）。
///
/// - `timeout_secs`：整个请求（含重试前的每次尝试）的超时。
/// - `retry`：重试次数（0 = 只试 1 次）。
pub async fn fetch_source(
    url: &str,
    timeout_secs: u64,
    retry: u8,
) -> Result<String, AppError> {
    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(timeout_secs))
        .user_agent("ProxyForge/1.0")
        .build()
        .map_err(|e| AppError::Fetch(format!("client build: {e}")))?;

    let mut last_err: Option<AppError> = None;
    let attempts = retry as u32 + 1;

    for attempt in 0..attempts {
        match fetch_once(&client, url).await {
            Ok(text) => return Ok(text),
            Err(e) => {
                let is_retryable = matches!(
                    &e,
                    AppError::Fetch(s)
                        if s.contains("timed out") || s.contains("5")
                ) || matches!(&e, AppError::Fetch(s) if s.contains("TLS") || s.contains("dns"));

                if is_retryable && attempt + 1 < attempts {
                    // 指数退避：100ms / 200ms / 400ms
                    let backoff_ms = 100 * (1u64 << attempt);
                    tokio::time::sleep(Duration::from_millis(backoff_ms)).await;
                    last_err = Some(e);
                    continue;
                }
                return Err(e);
            }
        }
    }
    Err(last_err.unwrap_or_else(|| AppError::Fetch("unknown".into())))
}

async fn fetch_once(client: &reqwest::Client, url: &str) -> Result<String, AppError> {
    let resp = client
        .get(url)
        .send()
        .await
        .map_err(|e| AppError::Fetch(format!("send: {e}")))?;

    let status = resp.status();
    if !status.is_success() {
        return Err(AppError::Fetch(format!("HTTP {}", status.as_u16())));
    }

    let text = resp
        .text()
        .await
        .map_err(|e| AppError::Fetch(format!("body: {e}")))?;
    Ok(text)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 启动一个本地 TCPListener，返回固定响应。
    async fn spawn_echo_server(payload: &'static str) -> String {
        use tokio::net::TcpListener;
        use tokio::io::{AsyncReadExt, AsyncWriteExt};

        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = listener.local_addr().unwrap();

        let payload_len = payload.as_bytes().len();
        tokio::spawn(async move {
            while let Ok((mut stream, _)) = listener.accept().await {
                let mut buf = [0u8; 2048];
                let _ = stream.read(&mut buf).await;
                let resp = format!(
                    "HTTP/1.1 200 OK\r\nContent-Length: {payload_len}\r\nConnection: close\r\n\r\n{payload}"
                );
                let _ = stream.write_all(resp.as_bytes()).await;
                let _ = stream.flush().await;
            }
        });

        format!("http://{}", addr)
    }

    #[tokio::test]
    async fn fetch_local_echo_works() {
        let url = spawn_echo_server("1.2.3.4:8080\n5.6.7.8:3128").await;
        let body = fetch_source(&url, 5, 0).await.unwrap();
        assert!(body.contains("1.2.3.4:8080"));
        assert!(body.contains("5.6.7.8:3128"));
    }

    #[tokio::test]
    async fn fetch_timeout_returns_error() {
        // 未监听端口 -> 连接失败
        let r = fetch_source("http://127.0.0.1:1/never", 2, 0).await;
        assert!(r.is_err());
    }

    #[tokio::test]
    async fn fetch_invalid_url_returns_error() {
        let r = fetch_source("not a url", 2, 0).await;
        assert!(r.is_err());
    }
}
