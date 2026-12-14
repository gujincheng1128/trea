//! 内置精选代理源列表。
//!
//! 来源主要参考社区热门仓库（monosans/proxy-list、hookzof/proxy-daily-check、
//! proxyscrape 归档、proxifly 等）。
//! 由于第三方源随时可能下线，这里的列表只作为**默认值**，运行时用户可以在 GUI 里增减。

use serde::{Deserialize, Serialize};

use crate::parser::regex::Protocol;

/// 一条代理源定义。
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SourceDef {
    /// 唯一标识（用于状态管理 / 降权）。
    pub name: &'static str,
    /// 可访问的 URL（应当返回纯文本 host:port 或 HTML 表格）。
    pub url: &'static str,
    /// 可选的协议提示（让 checker 默认用哪种方式检测）。
    pub protocol_hint: Option<Protocol>,
    /// 分组（UI 分组显示）。
    pub group: &'static str,
    /// 是否内置（UI 中不可删除）。
    pub builtin: bool,
}

/// HTTP 代理源（含 HTTPS 分组区分）。
pub const BUILTIN_SOURCES: &[SourceDef] = &[
    // ========== HTTP ==========
    SourceDef {
        name: "proxifly-http",
        url: "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/http/data.txt",
        protocol_hint: Some(Protocol::Http),
        group: "HTTP",
        builtin: true,
    },
    SourceDef {
        name: "monosans-http",
        url: "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
        protocol_hint: Some(Protocol::Http),
        group: "HTTP",
        builtin: true,
    },
    SourceDef {
        name: "TheSpeedX-http",
        url: "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
        protocol_hint: Some(Protocol::Http),
        group: "HTTP",
        builtin: true,
    },
    SourceDef {
        name: "proxyscrape-http",
        url: "https://api.proxyscrape.com/v2/?request=getproxies&protocol=http",
        protocol_hint: Some(Protocol::Http),
        group: "HTTP",
        builtin: true,
    },
    SourceDef {
        name: "hookzof-http",
        url: "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt",
        protocol_hint: Some(Protocol::Http),
        group: "HTTP",
        builtin: true,
    },
    SourceDef {
        name: "ShiftyTR-http",
        url: "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/http.txt",
        protocol_hint: Some(Protocol::Http),
        group: "HTTP",
        builtin: true,
    },
    SourceDef {
        name: "roosterkid-http",
        url: "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTP_RAW.txt",
        protocol_hint: Some(Protocol::Http),
        group: "HTTP",
        builtin: true,
    },
    SourceDef {
        name: "junkboy-http",
        url: "https://raw.githubusercontent.com/junkboy0315/proxy/master/http.txt",
        protocol_hint: Some(Protocol::Http),
        group: "HTTP",
        builtin: true,
    },
    // ========== HTTPS ==========
    SourceDef {
        name: "proxyscrape-https",
        url: "https://api.proxyscrape.com/v2/?request=getproxies&protocol=https",
        protocol_hint: Some(Protocol::Https),
        group: "HTTPS",
        builtin: true,
    },
    SourceDef {
        name: "ShiftyTR-https",
        url: "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/https.txt",
        protocol_hint: Some(Protocol::Https),
        group: "HTTPS",
        builtin: true,
    },
    // ========== SOCKS4 ==========
    SourceDef {
        name: "monosans-socks4",
        url: "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks4.txt",
        protocol_hint: Some(Protocol::Socks4),
        group: "SOCKS4",
        builtin: true,
    },
    SourceDef {
        name: "free-proxy-list-socks4",
        url: "https://raw.githubusercontent.com/free-proxy-list/free-proxy-list/main/socks4.txt",
        protocol_hint: Some(Protocol::Socks4),
        group: "SOCKS4",
        builtin: true,
    },
    SourceDef {
        name: "proxyscrape-socks4",
        url: "https://api.proxyscrape.com/v2/?request=getproxies&protocol=socks4",
        protocol_hint: Some(Protocol::Socks4),
        group: "SOCKS4",
        builtin: true,
    },
    SourceDef {
        name: "TheSpeedX-socks4",
        url: "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/socks4.txt",
        protocol_hint: Some(Protocol::Socks4),
        group: "SOCKS4",
        builtin: true,
    },
    // ========== SOCKS4A ==========
    SourceDef {
        name: "monosans-socks4a",
        url: "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks4a.txt",
        protocol_hint: Some(Protocol::Socks4a),
        group: "SOCKS4A",
        builtin: true,
    },
    // ========== SOCKS5 ==========
    SourceDef {
        name: "monosans-socks5",
        url: "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt",
        protocol_hint: Some(Protocol::Socks5),
        group: "SOCKS5",
        builtin: true,
    },
    SourceDef {
        name: "hookzof-socks5",
        url: "https://raw.githubusercontent.com/hookzof/socks5_list/master/socks5.txt",
        protocol_hint: Some(Protocol::Socks5),
        group: "SOCKS5",
        builtin: true,
    },
    SourceDef {
        name: "proxyscrape-socks5",
        url: "https://api.proxyscrape.com/v2/?request=getproxies&protocol=socks5",
        protocol_hint: Some(Protocol::Socks5),
        group: "SOCKS5",
        builtin: true,
    },
    SourceDef {
        name: "free-proxy-list-socks5",
        url: "https://raw.githubusercontent.com/free-proxy-list/free-proxy-list/main/socks5.txt",
        protocol_hint: Some(Protocol::Socks5),
        group: "SOCKS5",
        builtin: true,
    },
    SourceDef {
        name: "proxifly-socks5",
        url: "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/socks5/data.txt",
        protocol_hint: Some(Protocol::Socks5),
        group: "SOCKS5",
        builtin: true,
    },
    SourceDef {
        name: "multiproxy-socks5",
        url: "https://raw.githubusercontent.com/multiproxy/socks5/master/socks5.txt",
        protocol_hint: Some(Protocol::Socks5),
        group: "SOCKS5",
        builtin: true,
    },
    SourceDef {
        name: "roosterkid-socks5",
        url: "https://raw.githubusercontent.com/roosterkid/openproxylist/main/SOCKS5_RAW.txt",
        protocol_hint: Some(Protocol::Socks5),
        group: "SOCKS5",
        builtin: true,
    },
    SourceDef {
        name: "TheSpeedX-socks5",
        url: "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/socks5.txt",
        protocol_hint: Some(Protocol::Socks5),
        group: "SOCKS5",
        builtin: true,
    },
    SourceDef {
        name: "junkboy-socks5",
        url: "https://raw.githubusercontent.com/junkboy0315/proxy/master/socks5.txt",
        protocol_hint: Some(Protocol::Socks5),
        group: "SOCKS5",
        builtin: true,
    },
];

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_source_has_non_empty_url() {
        for s in BUILTIN_SOURCES {
            assert!(!s.url.is_empty(), "{} url is empty", s.name);
            assert!(!s.name.is_empty());
            assert!(!s.group.is_empty());
        }
    }

    #[test]
    fn no_duplicate_names() {
        let mut names = std::collections::HashSet::new();
        for s in BUILTIN_SOURCES {
            assert!(names.insert(s.name), "duplicate source name: {}", s.name);
        }
    }

    #[test]
    fn has_all_groups() {
        let groups: std::collections::HashSet<&str> =
            BUILTIN_SOURCES.iter().map(|s| s.group).collect();
        assert!(groups.contains("HTTP"));
        assert!(groups.contains("HTTPS"));
        assert!(groups.contains("SOCKS4"));
        assert!(groups.contains("SOCKS4A"));
        assert!(groups.contains("SOCKS5"));
    }

    #[test]
    fn all_builtin_flag_true() {
        for s in BUILTIN_SOURCES {
            assert!(s.builtin, "{} is not marked builtin", s.name);
        }
    }
}
