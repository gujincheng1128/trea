//! TXT 导出 —— 每行一个 `scheme://host:port`。

use crate::checker::{ProtocolHint, ProxyKey};

/// 把 `ProtocolHint` 映射成输出 scheme。
fn scheme_for(p: ProtocolHint) -> &'static str {
    match p {
        ProtocolHint::Http => "http",
        ProtocolHint::Https => "https",
        ProtocolHint::Socks4 => "socks4",
        ProtocolHint::Socks4a => "socks4a",
        ProtocolHint::Socks5 => "socks5",
    }
}

/// 把一条代理键格式化成单行字符串。
///
/// 格式：`scheme://host:port`，若带凭据则是
/// `scheme://user:pass@host:port`。
fn format_one(p: &ProxyKey) -> String {
    let scheme = scheme_for(p.protocol);
    let hostport = p.formatted_hostport();

    match (&p.username, &p.password) {
        (Some(u), Some(pass)) => {
            format!("{scheme}://{u}:{pass}@{hostport}")
        }
        (Some(u), None) => {
            format!("{scheme}://{u}@{hostport}")
        }
        _ => {
            format!("{scheme}://{hostport}")
        }
    }
}

/// 导出 TXT 格式：每行一个代理。
///
/// # 示例
/// ```
/// use proxyforge_lib::checker::{ProxyKey, ProtocolHint};
/// use proxyforge_lib::export::txt::export_txt;
///
/// let proxies = vec![
///     ProxyKey::new_http("1.2.3.4", 8080),
///     ProxyKey {
///         host: "5.6.7.8".into(),
///         port: 1080,
///         protocol: ProtocolHint::Socks5,
///         username: None,
///         password: None,
///     },
/// ];
/// let out = export_txt(&proxies);
/// assert_eq!(out.lines().count(), 2);
/// ```
pub fn export_txt(proxies: &[ProxyKey]) -> String {
    proxies
        .iter()
        .map(format_one)
        .collect::<Vec<_>>()
        .join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::checker::ProtocolHint;

    #[test]
    fn exports_three_protocols() {
        let list = vec![
            ProxyKey::new_http("1.1.1.1", 8080),
            ProxyKey {
                host: "2.2.2.2".into(),
                port: 8443,
                protocol: ProtocolHint::Https,
                username: None,
                password: None,
            },
            ProxyKey {
                host: "3.3.3.3".into(),
                port: 1080,
                protocol: ProtocolHint::Socks5,
                username: None,
                password: None,
            },
        ];
        let out = export_txt(&list);
        let lines: Vec<&str> = out.lines().collect();
        assert_eq!(lines.len(), 3);
        assert!(lines[0].starts_with("http://1.1.1.1:8080"));
        assert!(lines[1].starts_with("https://2.2.2.2:8443"));
        assert!(lines[2].starts_with("socks5://3.3.3.3:1080"));
    }

    #[test]
    fn empty_input_gives_empty_string() {
        let out = export_txt(&[]);
        assert!(out.is_empty());
    }

    #[test]
    fn proxies_with_credentials_are_embedded() {
        let list = vec![ProxyKey {
            host: "10.0.0.1".into(),
            port: 3128,
            protocol: ProtocolHint::Http,
            username: Some("admin".into()),
            password: Some("secret".into()),
        }];
        let out = export_txt(&list);
        assert_eq!(out, "http://admin:secret@10.0.0.1:3128");
    }

    #[test]
    fn socks4_gets_correct_scheme() {
        let list = vec![ProxyKey {
            host: "127.0.0.1".into(),
            port: 9999,
            protocol: ProtocolHint::Socks4,
            username: None,
            password: None,
        }];
        let out = export_txt(&list);
        assert!(out.starts_with("socks4://"));
    }
}
