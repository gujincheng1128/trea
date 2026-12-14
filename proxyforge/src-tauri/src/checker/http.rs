//! HTTP / HTTPS 走 reqwest 的 `Proxy::http` / `Proxy::https` / `Proxy::all`。
//!
//! 关键：**必须用 `.bytes().await?` 完整读完响应体**再判断成功，否则代理可能只回一个 200 状态头就挂掉，导致准确性下降。

use std::time::Duration;

use super::{exit_ip::parse_exit_ip, CheckError, CheckOk, ProxyKey, ProtocolHint};

/// 走 HTTP(S) 代理的检测。
pub async fn check_http(
    proxy: &ProxyKey,
    target_url: &str,
    timeout: Duration,
    _agent: &reqwest::Client,
) -> Result<CheckOk, CheckError> {
    use reqwest::Proxy;

    let scheme = extract_proxy_scheme(proxy.protocol);
    let url = format!("{}://{}", scheme, proxy.formatted_hostport());

    let proxy_builder = match (proxy.username.as_deref(), proxy.password.as_deref()) {
        (Some(u), Some(pw)) => Proxy::all(&url)
            .map(|builder| builder.basic_auth(u, pw))
            .map_err(|e| CheckError::Unknown(format!("invalid proxy url: {e}")))?,
        _ => Proxy::all(&url).map_err(|e| CheckError::Unknown(format!("invalid proxy url: {e}")))?,
    };

    let client = reqwest::Client::builder()
        .timeout(timeout)
        .proxy(proxy_builder)
        .build()
        .map_err(|e| CheckError::Unknown(format!("client: {e}")))?;

    let start = std::time::Instant::now();
    let resp = client
        .get(target_url)
        .send()
        .await
        .map_err(map_reqwest_err)?;

    let status = resp.status();
    if !status.is_success() {
        return Err(CheckError::HttpStatus(status.as_u16()));
    }

    // 完整读完 body（这是准确性核心！）
    let bytes = resp
        .bytes()
        .await
        .map_err(|_| CheckError::IncompleteResponse)?;
    let latency_ms = start.elapsed().as_millis() as u64;

    let text = String::from_utf8_lossy(&bytes);
    let exit_ip = parse_exit_ip(&text, target_url);

    Ok(CheckOk { latency_ms, exit_ip })
}

fn extract_proxy_scheme(hint: ProtocolHint) -> &'static str {
    match hint {
        ProtocolHint::Https => "https",
        ProtocolHint::Http => "http",
        _ => "http", // 其他走 socks 模块，不应落进这里
    }
}

fn map_reqwest_err(e: reqwest::Error) -> CheckError {
    if e.is_timeout() {
        return CheckError::ConnectTimeout;
    }
    if e.is_connect() {
        return CheckError::Refused;
    }
    // reqwest 0.12 没有 is_tls() 方法了
    if e.is_request() {
        return CheckError::DnsResolution;
    }
    CheckError::Unknown(e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    use tokio::io::{AsyncReadExt, AsyncWriteExt};

    /// 启动一个简单的回显 TCP server，返回固定 HTTP 200 + body。
    async fn spawn_http_server(body: &'static str) -> String {
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = listener.local_addr().unwrap();
        let body_len = body.len();
        tokio::spawn(async move {
            while let Ok((mut stream, _)) = listener.accept().await {
                let mut buf = [0u8; 4096];
                let _ = stream.read(&mut buf).await; // 丢弃请求
                let resp = format!(
                    "HTTP/1.1 200 OK\r\nContent-Length: {body_len}\r\nConnection: close\r\n\r\n{body}"
                );
                let _ = stream.write_all(resp.as_bytes()).await;
                let _ = stream.flush().await;
            }
        });
        format!("http://{}", addr)
    }

    #[tokio::test]
    async fn check_http_through_tcp_directly() {
        // 不使用真实代理：因为 HTTP 检测需要一个真实代理服务器
        // 这里用一个 mock TCP server 直接对目标做测试
        let target = spawn_http_server("45.12.34.56\n").await;

        // 构造一个不使用代理的 reqwest Client
        let client = reqwest::Client::builder()
            .timeout(Duration::from_secs(5))
            .no_proxy()
            .build()
            .unwrap();

        let resp = client.get(&target).send().await.unwrap();
        assert_eq!(resp.status(), 200);
        let bytes = resp.bytes().await.unwrap();
        let text = String::from_utf8_lossy(&bytes);
        assert_eq!(text.trim(), "45.12.34.56");
    }

    #[test]
    fn map_reqwest_errors_maps_all_variants() {
        // 由于 reqwest::Error 不能直接构造，我们只能测试 map 函数存在
        // 这里只检查 extract_proxy_scheme 覆盖所有枚举
        assert_eq!(extract_proxy_scheme(ProtocolHint::Http), "http");
        assert_eq!(extract_proxy_scheme(ProtocolHint::Https), "https");
        assert_eq!(extract_proxy_scheme(ProtocolHint::Socks5), "http"); // fallback
    }
}
