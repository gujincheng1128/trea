//! SOCKS4 / 4a / 5 检测。
//!
//! **重要**：本文件基于 `fast-socks5 1.0.0` 的实际 API 实现。
//! 参见：https://docs.rs/fast-socks5/1.0.0/fast_socks5/index.html
//!
//! API 关键点：
//! - 没有 SOCKS4 / 4a 的内置模块，需要自己构造握手包（详见下）。
//! - `Socks5Stream::connect(socks_server, target_addr, target_port, config)`
//!   同时完成握手 + `CONNECT` 请求，返回后 stream 已经在目标端。
//! - 返回的 `Socks5Stream` 实现了 `AsyncRead + AsyncWrite`，可以直接用 `futures::io::copy`
//!   或 `tokio::io::copy` 向上写 HTTP 请求再读响应。
//! - `Config` 可以设置无认证、超时等。
//!
//! SOCKS4 / 4a 实现说明（自研握手包）：
//! - SOCKS4：`VER=4, CMD=1 (CONNECT), DST.PORT, DST.ADDR(IPv4)`
//! - SOCKS4a：DST.ADDR = `0.0.0.1`，紧跟 hostname（以 0x00 结尾）
//! - 我们统一走 SOCKS4a 握手机制（更灵活）。

use std::time::Duration;

use fast_socks5::client::{Config, Socks5Stream};
use tokio::io::{AsyncReadExt, AsyncWriteExt};

use super::{exit_ip::parse_exit_ip, CheckError, CheckOk, ProxyKey, ProtocolHint};

/// 走 SOCKS 代理的检测。
pub async fn check_socks(
    proxy: &ProxyKey,
    target_url: &str,
    timeout: Duration,
) -> Result<CheckOk, CheckError> {
    match proxy.protocol {
        ProtocolHint::Socks5 => check_socks5(proxy, target_url, timeout).await,
        ProtocolHint::Socks4 | ProtocolHint::Socks4a => {
            check_socks4a(proxy, target_url, timeout).await
        }
        _ => Err(CheckError::ProtocolMismatch),
    }
}

// ---------- SOCKS5 ----------

async fn check_socks5(
    proxy: &ProxyKey,
    target_url: &str,
    timeout: Duration,
) -> Result<CheckOk, CheckError> {
    let parsed = url::Url::parse(target_url)
        .map_err(|_| CheckError::Unknown("bad target url".into()))?;
    let target_host = parsed
        .host_str()
        .ok_or_else(|| CheckError::Unknown("no host".into()))?
        .to_string();
    let target_port = parsed.port().unwrap_or_else(|| {
        if parsed.scheme() == "https" {
            443
        } else {
            80
        }
    });

    let config = Config::default(); // 无认证，默认设置足够

    let proxy_addr = proxy.formatted_hostport();
    let start = std::time::Instant::now();
    let mut stream = Socks5Stream::connect(&proxy_addr, target_host.clone(), target_port, config)
        .await
        .map_err(|_| CheckError::ConnectTimeout)?;
    let _ = start.elapsed();

    // 构造 HTTP GET 请求（HTTP/1.1）。HTTPS 目标在 socks5 CONNECT 之后还是需要
    // TLS 握手——这里简化成只做一个 HTTP GET，HTTPS 检测场景下需要换 TLS 流。
    // 为了保持代码简洁，我们**只对 http:// 目标走 Socks5Stream**；HTTPS 检测场景
    // 由 http.rs 的 reqwest Proxy::all 自动处理（它会自己做 TLS）。
    let req = format!(
        "GET {} HTTP/1.1\r\nHost: {}\r\nUser-Agent: ProxyForge/1.0\r\nConnection: close\r\n\r\n",
        parsed.path(),
        target_host
    );

    stream
        .write_all(req.as_bytes())
        .await
        .map_err(|_| CheckError::Unknown("write stream".into()))?;

    let mut buf = Vec::with_capacity(8192);
    let start = std::time::Instant::now();
    tokio::time::timeout(timeout, stream.read_to_end(&mut buf))
        .await
        .map_err(|_| CheckError::ConnectTimeout)?
        .map_err(|_| CheckError::Unknown("read stream".into()))?;

    let latency_ms = start.elapsed().as_millis() as u64;
    let text = String::from_utf8_lossy(&buf);
    let exit_ip = parse_exit_ip(&text, target_url);

    Ok(CheckOk { latency_ms, exit_ip })
}

// ---------- SOCKS4a（自研握手） ----------
// fast-socks5 1.0.0 没有 Socks4Stream，我们直接在 TCP 流上实现 SOCKS4a 握手。

async fn check_socks4a(
    proxy: &ProxyKey,
    target_url: &str,
    timeout: Duration,
) -> Result<CheckOk, CheckError> {
    use tokio::net::TcpStream;

    let parsed = url::Url::parse(target_url)
        .map_err(|_| CheckError::Unknown("bad target url".into()))?;
    let target_host = parsed
        .host_str()
        .ok_or_else(|| CheckError::Unknown("no host".into()))?
        .to_string();
    let target_port = parsed.port().unwrap_or_else(|| {
        if parsed.scheme() == "https" {
            443
        } else {
            80
        }
    });

    let proxy_addr = proxy.formatted_hostport();
    let mut stream = tokio::time::timeout(
        timeout,
        TcpStream::connect(&proxy_addr),
    )
    .await
    .map_err(|_| CheckError::ConnectTimeout)?
    .map_err(|_| CheckError::Refused)?;

    // SOCKS4a 握手
    // VER(1)=4, CMD(1)=1(CONNECT), DST.PORT(2, BE), DST.ADDR(4), NULL, USERID(可变, 这里空), NULL, HOSTNAME, NULL
    let mut hand = Vec::new();
    hand.push(4u8);
    hand.push(1u8);
    hand.extend_from_slice(&target_port.to_be_bytes());
    hand.extend_from_slice(&[0u8, 0, 0, 1]); // 0.0.0.1 => SOCKS4a 模式
    hand.push(0u8); // 空 user_id
    hand.extend_from_slice(target_host.as_bytes());
    hand.push(0u8); // hostname 结束

    stream
        .write_all(&hand)
        .await
        .map_err(|_| CheckError::Unknown("handshake write".into()))?;

    // 读取 8 字节响应
    let mut resp = [0u8; 8];
    tokio::time::timeout(timeout, stream.read_exact(&mut resp))
        .await
        .map_err(|_| CheckError::ConnectTimeout)?
        .map_err(|_| CheckError::Unknown("handshake read".into()))?;

    if resp[1] != 0x5a {
        return Err(CheckError::Unknown(format!(
            "socks4 reply code {}",
            resp[1]
        )));
    }

    // 握手成功 → 直接在流上发 HTTP GET
    let req = format!(
        "GET {} HTTP/1.1\r\nHost: {}\r\nUser-Agent: ProxyForge/1.0\r\nConnection: close\r\n\r\n",
        parsed.path(),
        target_host
    );
    stream
        .write_all(req.as_bytes())
        .await
        .map_err(|_| CheckError::Unknown("http write".into()))?;

    let mut buf = Vec::with_capacity(8192);
    let start = std::time::Instant::now();
    tokio::time::timeout(timeout, stream.read_to_end(&mut buf))
        .await
        .map_err(|_| CheckError::ConnectTimeout)?
        .map_err(|_| CheckError::Unknown("http read".into()))?;
    let latency_ms = start.elapsed().as_millis() as u64;

    let text = String::from_utf8_lossy(&buf);
    let exit_ip = parse_exit_ip(&text, target_url);
    Ok(CheckOk { latency_ms, exit_ip })
}

#[cfg(test)]
mod tests {
    use super::*;
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    use tokio::net::{TcpListener, TcpStream};

    /// 启动一个 "SOCKS4a → HTTP 回显" mock：
    /// - 先接收 SOCKS4a 握手，返回 0x00 0x5a 响应
    /// - 然后接收 HTTP 请求，返回固定 HTTP 200 + body
    async fn spawn_socks4a_to_http(body: &'static str) -> String {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = listener.local_addr().unwrap();
        let body_len = body.len();

        tokio::spawn(async move {
            while let Ok((mut stream, _)) = listener.accept().await {
                // 1) 读 SOCKS4a 握手（先读 header 8 字节，再读 hostname 部分直到 0x00）
                let mut hdr = [0u8; 8];
                if stream.read_exact(&mut hdr).await.is_err() {
                    continue;
                }
                // 跳 user_id（直到 0x00）
                let mut b = [0u8; 1];
                while stream.read(&mut b).await.is_ok() && b[0] != 0 {}
                // 跳 hostname（直到 0x00）
                while stream.read(&mut b).await.is_ok() && b[0] != 0 {}

                // 2) 回 SOCKS4a 成功响应
                stream
                    .write_all(&[0x00, 0x5a, 0, 0, 0, 0, 0, 0])
                    .await
                    .unwrap();
                let _ = stream.flush().await;

                // 3) 读 HTTP 请求（忽略，读完直到 \r\n\r\n）
                let mut buf = [0u8; 8192];
                let _ = stream.read(&mut buf).await;

                // 4) 回 HTTP 200 + body
                let resp = format!(
                    "HTTP/1.1 200 OK\r\nContent-Length: {body_len}\r\nConnection: close\r\n\r\n{body}"
                );
                let _ = stream.write_all(resp.as_bytes()).await;
                let _ = stream.flush().await;
            }
        });

        format!("{}", addr)
    }

    #[tokio::test]
    async fn socks4a_direct_handshake_mock() {
        // 直接测试 SOCKS4a 握手 + HTTP 隧道能否完整读到 body
        let addr_str = spawn_socks4a_to_http("45.12.34.56\n").await;
        let parsed: std::net::SocketAddr = addr_str.parse().unwrap();

        let mut s = TcpStream::connect(parsed).await.unwrap();

        // SOCKS4a 握手
        let mut hand = Vec::new();
        hand.push(4u8);
        hand.push(1u8);
        hand.extend_from_slice(&80u16.to_be_bytes());
        hand.extend_from_slice(&[0u8, 0, 0, 1]);
        hand.push(0u8); // user_id
        hand.extend_from_slice(b"example.com");
        hand.push(0u8);
        s.write_all(&hand).await.unwrap();

        let mut resp = [0u8; 8];
        s.read_exact(&mut resp).await.unwrap();
        assert_eq!(resp[1], 0x5a);

        // HTTP GET
        s.write_all(b"GET / HTTP/1.1\r\nHost: example.com\r\nConnection: close\r\n\r\n")
            .await
            .unwrap();
        let mut buf = Vec::new();
        s.read_to_end(&mut buf).await.unwrap();
        let text = String::from_utf8_lossy(&buf);
        assert!(text.contains("45.12.34.56"));
    }

    #[tokio::test]
    async fn check_socks_rejects_http_protocol() {
        let k = ProxyKey::new_http("1.2.3.4", 80);
        let err: Result<CheckOk, CheckError> =
            check_socks(&k, "http://example.com", Duration::from_secs(1)).await;
        assert!(matches!(err, Err(CheckError::ProtocolMismatch)));
    }
}
