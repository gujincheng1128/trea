//! 代理连通性与匿名性检查。
//!
//! 子模块：
//! - `health` 目标健康度 + 故障保护（熔断）。
//! - `exit_ip` 从响应体解析出口 IP。
//! - `http` 走 `reqwest::Proxy` 的 HTTP(S) 检测。
//! - `socks` 走 `fast-socks5` 的 SOCKS4/4a/5 检测。
//! - `engine` 并发调度器。

pub mod engine;
pub mod exit_ip;
pub mod health;
pub mod http;
pub mod socks;

use serde::{Deserialize, Serialize};

// ---------- 公共类型 ----------

/// 代理键。
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct ProxyKey {
    pub host: String,
    pub port: u16,
    pub protocol: ProtocolHint,
    pub username: Option<String>,
    pub password: Option<String>,
}

impl ProxyKey {
    pub fn new_http(host: impl Into<String>, port: u16) -> Self {
        Self {
            host: host.into(),
            port,
            protocol: ProtocolHint::Http,
            username: None,
            password: None,
        }
    }

    pub fn new_socks5(host: impl Into<String>, port: u16) -> Self {
        Self {
            host: host.into(),
            port,
            protocol: ProtocolHint::Socks5,
            username: None,
            password: None,
        }
    }

    pub fn formatted_hostport(&self) -> String {
        // IPv6 需要方括号
        if self.host.contains(':') {
            format!("[{}]:{}", self.host, self.port)
        } else {
            format!("{}:{}", self.host, self.port)
        }
    }
}

/// 检测时的协议提示。
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum ProtocolHint {
    Http,
    Https,
    Socks4,
    Socks4a,
    Socks5,
}

/// 成功的检测结果。
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CheckOk {
    /// 总耗时（毫秒）。
    pub latency_ms: u64,
    /// 代理出口 IP（从目标站解析来的）。
    pub exit_ip: Option<String>,
}

/// 检测失败分类。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum CheckError {
    ConnectTimeout,
    TlsHandshake,
    HttpStatus(u16),
    DnsResolution,
    IncompleteResponse,
    ProtocolMismatch,
    Refused,
    Unknown(String),
}

impl std::fmt::Display for CheckError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            CheckError::ConnectTimeout => write!(f, "connect timeout"),
            CheckError::TlsHandshake => write!(f, "tls handshake failed"),
            CheckError::HttpStatus(c) => write!(f, "HTTP {}", c),
            CheckError::DnsResolution => write!(f, "dns resolution failed"),
            CheckError::IncompleteResponse => write!(f, "incomplete response"),
            CheckError::ProtocolMismatch => write!(f, "protocol mismatch"),
            CheckError::Refused => write!(f, "connection refused"),
            CheckError::Unknown(s) => write!(f, "unknown: {s}"),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn proxy_key_formatted_hostport_ipv4() {
        let k = ProxyKey::new_http("1.2.3.4", 80);
        assert_eq!(k.formatted_hostport(), "1.2.3.4:80");
    }

    #[test]
    fn proxy_key_formatted_hostport_ipv6() {
        let k = ProxyKey::new_http("::1", 80);
        assert_eq!(k.formatted_hostport(), "[::1]:80");
    }

    #[test]
    fn check_error_display_all_variants() {
        let variants: Vec<Box<dyn std::fmt::Display>> = vec![
            Box::new(CheckError::ConnectTimeout),
            Box::new(CheckError::TlsHandshake),
            Box::new(CheckError::HttpStatus(403)),
            Box::new(CheckError::DnsResolution),
            Box::new(CheckError::IncompleteResponse),
            Box::new(CheckError::ProtocolMismatch),
            Box::new(CheckError::Refused),
            Box::new(CheckError::Unknown("boom".into())),
        ];
        for v in variants {
            assert!(!v.to_string().is_empty());
        }
    }
}
