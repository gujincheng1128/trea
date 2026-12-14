//! Clash YAML 导出。
//!
//! 生成标准 Clash/Mihomo 可识别的 `proxies:` 片段：
//!
//! ```yaml
//! proxies:
//!   - name: PROXY-http-001
//!     type: http
//!     server: 1.2.3.4
//!     port: 8080
//!     [username: xxx]
//!     [password: xxx]
//! ```

use crate::checker::{ProtocolHint, ProxyKey};

fn clash_type(p: ProtocolHint) -> &'static str {
    match p {
        ProtocolHint::Http => "http",
        ProtocolHint::Https => "http", // clash 里 https 代理 type 也是 http
        ProtocolHint::Socks4 | ProtocolHint::Socks4a => "socks4",
        ProtocolHint::Socks5 => "socks5",
    }
}

fn protocol_tag(p: ProtocolHint) -> &'static str {
    match p {
        ProtocolHint::Http => "http",
        ProtocolHint::Https => "https",
        ProtocolHint::Socks4 => "socks4",
        ProtocolHint::Socks4a => "socks4a",
        ProtocolHint::Socks5 => "socks5",
    }
}

/// 把 `ProtocolHint` 分组后再编号，保持每组从 001 开始。
fn grouped(proxies: &[ProxyKey]) -> Vec<(String, Vec<&ProxyKey>)> {
    let mut groups: Vec<(String, Vec<&ProxyKey>)> = Vec::new();
    for p in proxies {
        let tag = protocol_tag(p.protocol).to_string();
        if let Some(g) = groups.iter_mut().find(|(t, _)| t == &tag) {
            g.1.push(p);
        } else {
            groups.push((tag, vec![p]));
        }
    }
    groups
}

fn render_one(p: &ProxyKey, index: usize) -> String {
    let name_suffix = format!("{:03}", index);
    let tag = protocol_tag(p.protocol);
    let ctype = clash_type(p.protocol);

    let mut out = format!(
        "  - name: PROXY-{tag}-{idx}\n    type: {ctype}\n    server: {server}\n    port: {port}",
        idx = name_suffix,
        server = p.host,
        port = p.port,
    );

    if let Some(u) = &p.username {
        out.push_str(&format!("\n    username: {u}"));
    }
    if let Some(pw) = &p.password {
        out.push_str(&format!("\n    password: {pw}"));
    }

    out
}

/// 导出 Clash YAML 片段。
///
/// 输出以 `proxies:` 开头（不包含外层 `---` 文档分隔符和 proxy-groups）。
/// 协议分组后组内编号从 001 递增。
pub fn export_clash(proxies: &[ProxyKey]) -> String {
    if proxies.is_empty() {
        return "proxies: []".to_string();
    }

    let groups = grouped(proxies);
    let mut out = String::from("proxies:\n");

    for (_, items) in groups {
        for (i, p) in items.iter().enumerate() {
            out.push_str(&render_one(p, i + 1));
            out.push('\n');
        }
    }

    // 去掉末尾多余换行（但保留一个结尾换行更符合 YAML 惯例）
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::checker::ProtocolHint;

    #[test]
    fn output_starts_with_proxies_key() {
        let list = vec![ProxyKey::new_http("1.2.3.4", 8080)];
        let out = export_clash(&list);
        assert!(out.starts_with("proxies:"));
    }

    #[test]
    fn renders_proxy_block() {
        let list = vec![
            ProxyKey::new_http("1.2.3.4", 8080),
            ProxyKey {
                host: "5.6.7.8".into(),
                port: 1080,
                protocol: ProtocolHint::Socks5,
                username: None,
                password: None,
            },
        ];
        let out = export_clash(&list);
        assert!(out.contains("name: PROXY-http-001"));
        assert!(out.contains("name: PROXY-socks5-001"));
        assert!(out.contains("type: http"));
        assert!(out.contains("type: socks5"));
        assert!(out.contains("server: 1.2.3.4"));
        assert!(out.contains("port: 8080"));
    }

    #[test]
    fn empty_input_gives_empty_list() {
        let out = export_clash(&[]);
        assert_eq!(out.trim(), "proxies: []");
    }

    #[test]
    fn same_protocol_gets_incremental_numbering() {
        let list = vec![
            ProxyKey::new_http("1.1.1.1", 1),
            ProxyKey::new_http("2.2.2.2", 2),
            ProxyKey::new_http("3.3.3.3", 3),
        ];
        let out = export_clash(&list);
        assert!(out.contains("PROXY-http-001"));
        assert!(out.contains("PROXY-http-002"));
        assert!(out.contains("PROXY-http-003"));
    }

    #[test]
    fn proxies_with_credentials_include_auth_fields() {
        let list = vec![ProxyKey {
            host: "10.0.0.1".into(),
            port: 3128,
            protocol: ProtocolHint::Http,
            username: Some("admin".into()),
            password: Some("pass".into()),
        }];
        let out = export_clash(&list);
        assert!(out.contains("username: admin"));
        assert!(out.contains("password: pass"));
    }

    #[test]
    fn yaml_structure_is_well_formed() {
        // 不依赖 serde_yaml，直接做结构检查。
        let list = vec![
            ProxyKey::new_http("1.1.1.1", 80),
            ProxyKey {
                host: "2.2.2.2".into(),
                port: 1080,
                protocol: ProtocolHint::Socks5,
                username: None,
                password: None,
            },
        ];
        let out = export_clash(&list);

        // 顶层键 + 两个子块
        assert!(out.contains("proxies:"));
        assert_eq!(out.matches("  - name:").count(), 2);

        // 每行键都在合理位置（缩进 + 键名 + 冒号 + 值）
        for line in out.lines() {
            if line.trim().is_empty() {
                continue;
            }
            if line.starts_with("proxies:") {
                continue;
            }
            // 所有子键都至少缩进 2 格
            assert!(line.starts_with("  "), "line missing indent: {line}");
            assert!(
                line.contains(": "),
                "yaml kv line should contain ': ': {line}"
            );
        }
    }
}
