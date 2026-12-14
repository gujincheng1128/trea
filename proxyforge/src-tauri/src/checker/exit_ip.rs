//! 从检测目标的响应体里解析代理的出口 IP。
//!
//! 检测目标分三类：
//!
//! 1. **纯 IP 文本**：`ipv4.icanhazip.com`、`ifconfig.me`、`api.ipify.org`、
//!    `api.ip.sb/ipify` —— 直接返回形如 `45.12.34.56` 的字符串。
//!    策略：先匹配 IPv4 / IPv6 正则，命中就返回。
//!
//! 2. **JSON 响应**：`httpbin.org/ip` 返回 `{"origin": "45.12.34.56", ...}`，
//!    `ip-api.com/json`、`ipinfo.io/json` 类似。
//!    策略：尝试 `serde_json::from_str::<serde_json::Value>`，然后取常见字段。
//!
//! 3. **其它**：直接走第 1 步的 IP 正则兜底，最后尝试第 2 步 JSON。

use regex::Regex;
use std::sync::OnceLock;

fn ipv4_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"\b(?:\d{1,3}\.){3}\d{1,3}\b").unwrap())
}

fn ipv6_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"\b(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{1,4}\b").unwrap())
}

/// 常见的 JSON 出口 IP 字段名（按优先级排序）。
const JSON_FIELDS: &[&str] = &[
    "origin",   // httpbin.org
    "ip",       // ipinfo.io, ipify, ip-api.com
    "query",    // ip-api.com
    "client_ip",
    "your_ip",
];

/// 从响应体中提取出口 IP。
///
/// `url` 参数是为了将来能根据不同站点做定制（现在实现里没用到，但保留接口）。
pub fn parse_exit_ip(response_text: &str, _url: &str) -> Option<String> {
    let trimmed = response_text.trim();
    if trimmed.is_empty() {
        return None;
    }

    // 1. 先试纯文本 IP 正则
    if let Some(m) = ipv4_re().find(trimmed) {
        return Some(m.as_str().to_string());
    }
    if let Some(m) = ipv6_re().find(trimmed) {
        return Some(m.as_str().to_string());
    }

    // 2. 再试 JSON
    if trimmed.starts_with('{') {
        if let Ok(val) = serde_json::from_str::<serde_json::Value>(trimmed) {
            for field in JSON_FIELDS {
                if let Some(s) = val.get(field).and_then(|v| v.as_str()) {
                    return Some(s.to_string());
                }
            }
        }
    }

    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn icanhazip_plain_ipv4() {
        assert_eq!(
            parse_exit_ip("45.12.34.56\n", "https://ipv4.icanhazip.com"),
            Some("45.12.34.56".to_string())
        );
    }

    #[test]
    fn plain_ipv6_text() {
        let body = "Your IP is: 2001:db8::100";
        assert_eq!(
            parse_exit_ip(body, ""),
            Some("2001:db8::100".to_string())
        );
    }

    #[test]
    fn empty_body_returns_none() {
        assert!(parse_exit_ip("", "").is_none());
        assert!(parse_exit_ip("   \n\t  ", "").is_none());
    }

    #[test]
    fn httpbin_json_origin() {
        let j = r#"{"origin":"45.12.34.56","method":"GET"}"#;
        assert_eq!(parse_exit_ip(j, ""), Some("45.12.34.56".to_string()));
    }

    #[test]
    fn ipinfo_json() {
        let j = r#"{"ip":"45.12.34.56","city":"..."}"#;
        assert_eq!(parse_exit_ip(j, ""), Some("45.12.34.56".to_string()));
    }

    #[test]
    fn ipapi_json_query() {
        let j = r#"{"query":"45.12.34.56","status":"success"}"#;
        assert_eq!(parse_exit_ip(j, ""), Some("45.12.34.56".to_string()));
    }

    #[test]
    fn json_without_ip_field_falls_back_to_regex() {
        // {"foo":"bar"} 里没有 ip 字段，但也没有 IP 文本 → None
        let j = r#"{"foo":"bar"}"#;
        assert!(parse_exit_ip(j, "").is_none());
    }

    #[test]
    fn json_with_ip_field_present() {
        // {"foo":"bar","query":"9.9.9.9"} → 走 query 字段
        let j = r#"{"foo":"bar","query":"9.9.9.9"}"#;
        assert_eq!(parse_exit_ip(j, ""), Some("9.9.9.9".to_string()));
    }

    #[test]
    fn plain_text_without_ip_returns_none() {
        assert!(parse_exit_ip("Hello world", "").is_none());
    }
}
