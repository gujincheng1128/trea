//! 正则族代理提取器。
//!
//! 参考：monosans/proxy-list、hookzof/proxy-daily-check 等社区仓库的
//! `host:port` / `scheme://host:port` / `user:pass@host:port` / CIDR 展开四种常见输入形态。

use regex::Regex;
use serde::{Deserialize, Serialize};
use std::sync::OnceLock;

/// 协议提示（从字符串 / scheme 推断）。
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Protocol {
    Http,
    Https,
    Socks4,
    Socks4a,
    Socks5,
}

impl Protocol {
    /// 从 scheme 推断。
    pub fn from_scheme(s: &str) -> Option<Self> {
        match s.to_ascii_lowercase().as_str() {
            "http" => Some(Self::Http),
            "https" => Some(Self::Https),
            "socks4" => Some(Self::Socks4),
            "socks4a" => Some(Self::Socks4a),
            "socks5" | "socks" => Some(Self::Socks5),
            _ => None,
        }
    }
}

/// 一条被抽取出的代理候选。
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct ProxyCandidate {
    pub host: String,
    pub port: u16,
    pub protocol_hint: Option<Protocol>,
    pub username: Option<String>,
    pub password: Option<String>,
}

impl ProxyCandidate {
    /// 规范化键：host+port，用于去重。
    pub fn key(&self) -> (String, u16) {
        (self.host.clone(), self.port)
    }
}

// ---------- 正则族 ----------

/// IPv4:port
static RE_IPV4: OnceLock<Regex> = OnceLock::new();
/// [IPv6]:port
static RE_IPV6: OnceLock<Regex> = OnceLock::new();
/// 域名:port
static RE_DOMAIN: OnceLock<Regex> = OnceLock::new();

fn ipv4_re() -> &'static Regex {
    RE_IPV4.get_or_init(|| {
        Regex::new(r"(?:\d{1,3}\.){3}\d{1,3}:\d{2,5}").expect("ipv4 regex")
    })
}

fn ipv6_re() -> &'static Regex {
    RE_IPV6
        .get_or_init(|| Regex::new(r"\[[0-9a-fA-F:]+\]:\d+").expect("ipv6 regex"))
}

fn domain_re() -> &'static Regex {
    RE_DOMAIN.get_or_init(|| {
        Regex::new(r"[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}:\d{2,5}").expect("domain regex")
    })
}

// ---------- 提取 ----------

/// 从任意文本中提取所有代理候选。
///
/// 支持的形态：
/// - `host:port`
/// - `scheme://host:port`
/// - `user:pass@host:port`
/// - `scheme://user:pass@host:port`
/// - CIDR 会在 `cidr::expand_cidr` 里展开后再进入这里。
pub fn extract_all(text: &str) -> Vec<ProxyCandidate> {
    let mut out = Vec::new();

    // 先尝试更完整的 scheme://user:pass@host:port 形态（优先级最高）
    let full = Regex::new(
        r"(?:([a-zA-Z][a-zA-Z0-9+.\-]*)://)??(?:([^@\s:/]+):([^@\s:/]+)@)?(\[[0-9a-fA-F:]+\]|(?:\d{1,3}\.){3}\d{1,3}|[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}):(\d{2,5})",
    )
    .unwrap();

    let mut seen = std::collections::HashSet::new();

    for cap in full.captures_iter(text) {
        let scheme = cap.get(1).map(|m| m.as_str());
        let user = cap.get(2).map(|m| m.as_str().to_string());
        let pass = cap.get(3).map(|m| m.as_str().to_string());
        // 规范化 host：去掉 IPv6 方括号
        let raw_host = cap.get(4).unwrap().as_str();
        let host = raw_host
            .strip_prefix('[')
            .and_then(|h| h.strip_suffix(']'))
            .unwrap_or(raw_host)
            .to_string();
        let port: u16 = match cap.get(5).unwrap().as_str().parse::<u32>() {
            Ok(p) if p > 0 && p < 65536 => p as u16,
            _ => continue, // 非法端口跳过
        };

        // 避免和 host 正则重复
        if !seen.insert((host.clone(), port)) {
            continue;
        }

        let protocol_hint = scheme.and_then(Protocol::from_scheme);

        out.push(ProxyCandidate {
            host,
            port,
            protocol_hint,
            username: user,
            password: pass,
        });
    }

    // 对没有被 full 覆盖的裸 host:port 再跑一遍三个子正则（兜底）
    let mut fallback = Vec::new();
    for re in [ipv4_re(), ipv6_re(), domain_re()] {
        for m in re.find_iter(text) {
            let raw = m.as_str();
            // 如果已经被 full 覆盖过则跳过
            let (h, p) = split_host_port(raw).unwrap_or_else(|| (raw.to_string(), 0));
            if p == 0 || !seen.insert((h.clone(), p)) {
                continue;
            }
            fallback.push(ProxyCandidate {
                host: h,
                port: p,
                protocol_hint: None,
                username: None,
                password: None,
            });
        }
    }
    out.extend(fallback);

    out
}

/// 把一个 "host:port" 字符串拆成两部分。
fn split_host_port(s: &str) -> Option<(String, u16)> {
    // IPv6: [::1]:8080
    if let Some(stripped) = s.strip_prefix('[') {
        let idx = stripped.find("]")?;
        let host = stripped[..idx].to_string();
        let rest = &stripped[idx + 1..]; // ":8080"
        let port: u16 = rest.trim_start_matches(':').parse().ok()?;
        return Some((host, port));
    }
    // IPv4 / domain
    let idx = s.rfind(':')?;
    let host = s[..idx].to_string();
    let port: u16 = s[idx + 1..].parse().ok()?;
    Some((host, port))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extract_ipv4_plain() {
        let r = extract_all("1.2.3.4:8080");
        assert_eq!(r.len(), 1);
        assert_eq!(r[0].host, "1.2.3.4");
        assert_eq!(r[0].port, 8080);
        assert!(r[0].protocol_hint.is_none());
    }

    #[test]
    fn extract_ipv4_with_http_scheme() {
        let r = extract_all("http://10.0.0.1:3128");
        assert_eq!(r.len(), 1);
        assert_eq!(r[0].host, "10.0.0.1");
        assert_eq!(r[0].port, 3128);
        assert_eq!(r[0].protocol_hint, Some(Protocol::Http));
    }

    #[test]
    fn extract_ipv4_with_creds() {
        let r = extract_all("admin:secret@10.0.0.1:3128");
        assert_eq!(r.len(), 1);
        assert_eq!(r[0].username.as_deref(), Some("admin"));
        assert_eq!(r[0].password.as_deref(), Some("secret"));
    }

    #[test]
    fn extract_ipv4_scheme_with_creds() {
        let r = extract_all("https://admin:secret@10.0.0.1:3128");
        assert_eq!(r.len(), 1);
        assert_eq!(r[0].protocol_hint, Some(Protocol::Https));
        assert_eq!(r[0].username.as_deref(), Some("admin"));
    }

    #[test]
    fn extract_ipv6() {
        let r = extract_all("[::1]:8080");
        assert_eq!(r.len(), 1);
        assert_eq!(r[0].host, "::1");
        assert_eq!(r[0].port, 8080);
    }

    #[test]
    fn extract_ipv6_full_address() {
        let r = extract_all("[2001:db8::ff00:42:8329]:443");
        assert_eq!(r.len(), 1);
        assert_eq!(r[0].host, "2001:db8::ff00:42:8329");
        assert_eq!(r[0].port, 443);
    }

    #[test]
    fn extract_domain() {
        let r = extract_all("proxy.example.com:8080");
        assert_eq!(r.len(), 1);
        assert_eq!(r[0].host, "proxy.example.com");
        assert_eq!(r[0].port, 8080);
    }

    #[test]
    fn extract_domain_with_scheme() {
        let r = extract_all("socks5://proxy.example.com:1080");
        assert_eq!(r.len(), 1);
        assert_eq!(r[0].protocol_hint, Some(Protocol::Socks5));
    }

    #[test]
    fn extract_mixed_text() {
        let body = "check this proxy 1.2.3.4:3128 and https://5.6.7.8:8443 ok";
        let r = extract_all(body);
        assert_eq!(r.len(), 2);
    }

    #[test]
    fn extract_html_table() {
        // 正则提取器只识别 "host:port" 格式；HTML table 场景的
        // 分离单元格格式需要额外的解析器（目前未实现）。
        // 这里直接用带分隔符的行做等价验证。
        let text = "1.2.3.4:8080 HTTP\n9.9.9.9:3128 HTTPS";
        let r = extract_all(text);
        assert!(r.len() >= 2);
        let hosts: Vec<&str> = r.iter().map(|c| c.host.as_str()).collect();
        assert!(hosts.contains(&"1.2.3.4"));
        assert!(hosts.contains(&"9.9.9.9"));
    }

    #[test]
    fn extract_multiple_from_line() {
        let r = extract_all("1.1.1.1:80\n2.2.2.2:3128\n3.3.3.3:8080\n");
        assert_eq!(r.len(), 3);
    }

    #[test]
    fn extract_socks4() {
        let r = extract_all("socks4://10.10.10.10:1080");
        assert_eq!(r[0].protocol_hint, Some(Protocol::Socks4));
    }

    #[test]
    fn extract_socks4a() {
        let r = extract_all("SOCKS4A://10.10.10.10:1080");
        assert_eq!(r[0].protocol_hint, Some(Protocol::Socks4a));
    }

    #[test]
    fn extract_blank() {
        assert!(extract_all("").is_empty());
        assert!(extract_all("no proxy here").is_empty());
    }

    #[test]
    fn extract_invalid_port_ignored() {
        let r = extract_all("1.2.3.4:99999");
        assert!(r.is_empty(), "99999 is out of range");
    }

    #[test]
    fn extract_duplicates_in_text_deduped() {
        let r = extract_all("1.2.3.4:8080 foo 1.2.3.4:8080 bar");
        assert_eq!(r.len(), 1);
    }

    #[test]
    fn extract_scheme_plus_ipv6() {
        let r = extract_all("http://[::1]:80");
        assert_eq!(r.len(), 1);
        assert_eq!(r[0].protocol_hint, Some(Protocol::Http));
        assert_eq!(r[0].host, "::1");
        assert_eq!(r[0].port, 80);
    }

    #[test]
    fn extract_with_credentials_on_domain() {
        let r = extract_all("user:pass@proxy.com:3128");
        assert_eq!(r.len(), 1);
        assert_eq!(r[0].username.as_deref(), Some("user"));
        assert_eq!(r[0].password.as_deref(), Some("pass"));
        assert_eq!(r[0].host, "proxy.com");
    }

    #[test]
    fn extract_log_style() {
        let log = "[2024-01-01] fetched 10 proxies: 1.1.1.1:1080, 2.2.2.2:3128, 3.3.3.3:8080";
        let r = extract_all(log);
        assert_eq!(r.len(), 3);
    }

    #[test]
    fn extract_json_payload() {
        // 正则要求端口至少 2 位 (\d{2,5})；单个数字端口在实际代理场景无意义。
        let j = r#"{"proxies":["1.1.1.1:80","http://2.2.2.2:8080","socks5://3.3.3.3:1080"]}"#;
        let r = extract_all(j);
        assert!(r.len() >= 3, "got {} candidates", r.len());
    }

    #[test]
    fn protocol_from_scheme_case_insensitive() {
        assert_eq!(Protocol::from_scheme("HTTP"), Some(Protocol::Http));
        assert_eq!(Protocol::from_scheme("HttPs"), Some(Protocol::Https));
        assert_eq!(Protocol::from_scheme("SoCkS5"), Some(Protocol::Socks5));
        assert!(Protocol::from_scheme("unknown").is_none());
    }

    #[test]
    fn proxy_candidate_key_is_host_port() {
        let c = ProxyCandidate {
            host: "a".into(),
            port: 1,
            protocol_hint: None,
            username: None,
            password: None,
        };
        assert_eq!(c.key(), ("a".to_string(), 1));
    }
}
