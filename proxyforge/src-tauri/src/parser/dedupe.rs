//! 代理候选去重。
//!
//! 规则：
//! - 按 `(host, port)` 作为唯一键。
//! - 相同 host+port 但 protocol / credentials 不同 → **保留一条**（protocol 优先保留有值的，credentials 也优先保留有值的）。
//! - 相同 host 不同 port → 都保留。
//! - 相同 IP 不同 host（同一台机器多个域名）→ 视 host 字符串不同而保留（调用方可自行再聚合）。

use std::collections::{HashMap, HashSet};

use super::regex::ProxyCandidate;

/// 对候选集去重，返回按出现顺序排列的唯一条目。
pub fn dedupe_proxies(candidates: Vec<ProxyCandidate>) -> Vec<ProxyCandidate> {
    let mut seen: HashSet<(String, u16)> = HashSet::new();
    let mut order: Vec<(String, u16)> = Vec::new();
    let mut merged: HashMap<(String, u16), ProxyCandidate> = HashMap::new();

    for c in candidates {
        let k = c.key();
        if seen.insert(k.clone()) {
            order.push(k.clone());
            merged.insert(k, c);
        } else {
            // 合并：保留 protocol_hint 非空的 / 保留 credentials 非空的
            merged.entry(k).and_modify(|exist| {
                if exist.protocol_hint.is_none() && c.protocol_hint.is_some() {
                    exist.protocol_hint = c.protocol_hint;
                }
                if exist.username.is_none() && c.username.is_some() {
                    exist.username = c.username;
                }
                if exist.password.is_none() && c.password.is_some() {
                    exist.password = c.password;
                }
            });
        }
    }

    order
        .into_iter()
        .map(|k| merged.remove(&k).unwrap())
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parser::regex::Protocol;

    fn mk(host: &str, port: u16) -> ProxyCandidate {
        ProxyCandidate {
            host: host.to_string(),
            port,
            protocol_hint: None,
            username: None,
            password: None,
        }
    }

    #[test]
    fn empty_input_returns_empty() {
        assert!(dedupe_proxies(vec![]).is_empty());
    }

    #[test]
    fn no_duplicates_preserved() {
        let inp = vec![mk("1.1.1.1", 80), mk("2.2.2.2", 80)];
        let out = dedupe_proxies(inp);
        assert_eq!(out.len(), 2);
    }

    #[test]
    fn identical_removed() {
        let inp = vec![mk("1.1.1.1", 80), mk("1.1.1.1", 80)];
        let out = dedupe_proxies(inp);
        assert_eq!(out.len(), 1);
    }

    #[test]
    fn same_host_different_port_both_kept() {
        let inp = vec![mk("1.1.1.1", 80), mk("1.1.1.1", 443)];
        let out = dedupe_proxies(inp);
        assert_eq!(out.len(), 2);
    }

    #[test]
    fn merge_preserves_protocol_hint() {
        let mut a = mk("1.1.1.1", 80);
        let mut b = mk("1.1.1.1", 80);
        b.protocol_hint = Some(Protocol::Http);
        let out = dedupe_proxies(vec![a, b]);
        assert_eq!(out.len(), 1);
        assert_eq!(out[0].protocol_hint, Some(Protocol::Http));
    }

    #[test]
    fn merge_preserves_credentials() {
        let mut a = mk("1.1.1.1", 80);
        a.username = Some("u".into());
        let mut b = mk("1.1.1.1", 80);
        b.password = Some("p".into());
        let out = dedupe_proxies(vec![a, b]);
        assert_eq!(out.len(), 1);
        assert_eq!(out[0].username.as_deref(), Some("u"));
        assert_eq!(out[0].password.as_deref(), Some("p"));
    }

    #[test]
    fn order_preserved_by_first_seen() {
        let inp = vec![mk("B", 1), mk("A", 1), mk("B", 1)];
        let out = dedupe_proxies(inp);
        assert_eq!(out.len(), 2);
        assert_eq!(out[0].host, "B");
        assert_eq!(out[1].host, "A");
    }
}
