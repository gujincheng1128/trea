//! 安全相关工具：私网判断、凭据遮罩。

use std::net::IpAddr;

/// 判断一个 IP 字符串是否属于私网 / 保留地址。
///
/// # Errors
/// 当 `ip_str` 不是合法的 IPv4 / IPv6 字面量时返回错误。
pub fn is_private_ip(ip_str: &str) -> Result<bool, String> {
    let ip: IpAddr = ip_str
        .parse()
        .map_err(|e: std::net::AddrParseError| e.to_string())?;
    Ok(is_private_addr(&ip))
}

/// 判断一个 `IpAddr` 是否属于私网 / 保留地址。
///
/// 覆盖 MS-DOS 风格的完整保留范围：
///
/// **IPv4**
/// - `127.0.0.0/8` loopback
/// - `10.0.0.0/8` private
/// - `172.16.0.0/12` private (16–31)
/// - `192.168.0.0/16` private
/// - `0.0.0.0/8` "this network"
/// - `169.254.0.0/16` link-local
/// - `224.0.0.0/4` multicast
/// - `240.0.0.0/4` reserved
/// - `255.255.255.255` limited broadcast
/// - `192.0.2.0/24` TEST-NET (文档示例)
/// - `198.51.100.0/24` TEST-NET-2
/// - `203.0.113.0/24` TEST-NET-3
/// - `100.64.0.0/10` Carrier-Grade NAT (100.64–127)
/// - `192.88.99.0/24` 6to4 relay
/// - `198.18.0.0/15` benchmarking tests
pub fn is_private_addr(addr: &IpAddr) -> bool {
    match addr {
        IpAddr::V4(v4) => {
            let a = v4.octets();
            // 255.255.255.255
            if a == [255, 255, 255, 255] {
                return true;
            }
            // 127.0.0.0/8  loopback
            if a[0] == 127 {
                return true;
            }
            // 10.0.0.0/8
            if a[0] == 10 {
                return true;
            }
            // 172.16.0.0/12 (172.16 – 172.31)
            if a[0] == 172 && (16..=31).contains(&a[1]) {
                return true;
            }
            // 192.168.0.0/16
            if a[0] == 192 && a[1] == 168 {
                return true;
            }
            // 0.0.0.0/8
            if a[0] == 0 {
                return true;
            }
            // 169.254.0.0/16 link-local
            if a[0] == 169 && a[1] == 254 {
                return true;
            }
            // 224.0.0.0/4 multicast
            if (224..=239).contains(&a[0]) {
                return true;
            }
            // 240.0.0.0/4 reserved
            if (240..=254).contains(&a[0]) {
                return true;
            }
            // 192.0.2.0/24 TEST-NET
            if a == [192, 0, 2, 0] || a[0] == 192 && a[1] == 0 && a[2] == 2 {
                return true;
            }
            // 198.51.100.0/24 TEST-NET-2
            if a[0] == 198 && a[1] == 51 && a[2] == 100 {
                return true;
            }
            // 203.0.113.0/24 TEST-NET-3
            if a[0] == 203 && a[1] == 0 && a[2] == 113 {
                return true;
            }
            // 100.64.0.0/10 CGN (100.64 – 100.127)
            if a[0] == 100 && (64..=127).contains(&a[1]) {
                return true;
            }
            // 192.88.99.0/24 6to4 relay
            if a[0] == 192 && a[1] == 88 && a[2] == 99 {
                return true;
            }
            // 198.18.0.0/15 benchmarking (198.18.x.x – 198.19.x.x)
            if a[0] == 198 && (18..=19).contains(&a[1]) {
                return true;
            }
            false
        }
        IpAddr::V6(v6) => {
            let bytes = v6.octets();
            // ::1/128 loopback (16 bytes: last byte 1, rest zero)
            let is_loopback = bytes.iter().take(15).all(|&b| b == 0) && bytes[15] == 1;
            if is_loopback {
                return true;
            }
            // ::/128 unspecified
            if bytes.iter().all(|&b| b == 0) {
                return true;
            }
            // fe80::/10 link-local (first 10 bits 0xfe80 = binary 1111 1110 1000 0000)
            if bytes[0] == 0xfe && (bytes[1] & 0xc0) == 0x80 {
                return true;
            }
            // ff00::/8 multicast
            if bytes[0] == 0xff {
                return true;
            }
            // fc00::/7 unique-local (first 7 bits 1111 110, i.e. byte & 0xfe == 0xfc)
            if (bytes[0] & 0xfe) == 0xfc {
                return true;
            }
            false
        }
    }
}

/// 将 URL 中的 `user:password@` 替换为 `****:****@`。
///
/// 典型用途：避免代理源 URL 里的凭据被写入日志。
pub fn mask_credentials(input: &str) -> String {
    use regex::Regex;
    // 允许包含 scheme 或不包含的 user:pass@ 形式
    let re = Regex::new(r#"(?i)([a-zA-Z0-9+.\-]*://)?([^\s:/@#]+):([^\s/@#]+)@"#).unwrap();
    re.replace_all(input, |caps: &regex::Captures| {
        let scheme = caps.get(1).map(|m| m.as_str()).unwrap_or("");
        format!("{scheme}****:****@")
    })
    .into_owned()
}

#[cfg(test)]
mod tests {
    use super::*;

    // ---------- IPv4 private cases ----------

    #[test]
    fn loopback_is_private() {
        assert!(is_private_ip("127.0.0.1").unwrap());
        assert!(is_private_ip("127.255.255.255").unwrap());
    }

    #[test]
    fn private_ranges_10_172_192() {
        assert!(is_private_ip("10.0.0.1").unwrap());
        assert!(is_private_ip("10.255.255.254").unwrap());
        assert!(is_private_ip("172.16.0.1").unwrap());
        assert!(is_private_ip("172.31.255.254").unwrap());
        assert!(!is_private_ip("172.32.0.1").unwrap());
        assert!(is_private_ip("192.168.0.1").unwrap());
        assert!(is_private_ip("192.168.255.254").unwrap());
    }

    #[test]
    fn link_local_and_zero_net() {
        assert!(is_private_ip("169.254.1.1").unwrap());
        assert!(is_private_ip("0.0.0.1").unwrap());
        assert!(is_private_ip("255.255.255.255").unwrap());
    }

    #[test]
    fn multicast_and_reserved() {
        assert!(is_private_ip("224.0.0.1").unwrap());
        assert!(is_private_ip("239.255.255.255").unwrap());
        assert!(is_private_ip("240.0.0.1").unwrap());
        assert!(is_private_ip("254.255.255.254").unwrap());
    }

    #[test]
    fn reserved_doc_nets() {
        assert!(is_private_ip("192.0.2.10").unwrap());
        assert!(is_private_ip("198.51.100.5").unwrap());
        assert!(is_private_ip("203.0.113.99").unwrap());
    }

    #[test]
    fn cgn_and_6to4_and_benchmark() {
        assert!(is_private_ip("100.64.0.1").unwrap());
        assert!(is_private_ip("100.127.255.254").unwrap());
        assert!(!is_private_ip("100.63.255.255").unwrap());
        assert!(!is_private_ip("100.128.0.0").unwrap());
        assert!(is_private_ip("192.88.99.1").unwrap());
        assert!(is_private_ip("198.18.0.1").unwrap());
        assert!(is_private_ip("198.19.255.254").unwrap());
        assert!(!is_private_ip("198.20.0.1").unwrap());
    }

    #[test]
    fn public_ips_are_not_private() {
        assert!(!is_private_ip("8.8.8.8").unwrap());
        assert!(!is_private_ip("1.1.1.1").unwrap());
        assert!(!is_private_ip("172.32.0.1").unwrap());
        assert!(!is_private_ip("192.0.0.1").unwrap()); // 192.0.0.0/24 不在我们屏蔽范围
    }

    #[test]
    fn malformed_ip_returns_err() {
        assert!(is_private_ip("not-an-ip").is_err());
        assert!(is_private_ip("").is_err());
    }

    // ---------- IPv6 ----------

    #[test]
    fn ipv6_loopback_and_unspecified() {
        assert!(is_private_ip("::1").unwrap());
        assert!(is_private_ip("::").unwrap());
    }

    #[test]
    fn ipv6_link_local() {
        assert!(is_private_ip("fe80::1").unwrap());
        assert!(is_private_ip("febf::ffff:ffff").unwrap());
    }

    #[test]
    fn ipv6_multicast() {
        assert!(is_private_ip("ff00::1").unwrap());
        assert!(is_private_ip("ffff::1").unwrap());
    }

    #[test]
    fn ipv6_unique_local() {
        assert!(is_private_ip("fc00::1").unwrap());
        assert!(is_private_ip("fdff:ffff:ffff:ffff:ffff:ffff:ffff:ffff").unwrap());
    }

    #[test]
    fn ipv6_global_not_private() {
        assert!(!is_private_ip("2001:4860:4860::8888").unwrap()); // Google DNS
        assert!(!is_private_ip("2003:dead:beef::1").unwrap());
    }

    // ---------- mask_credentials ----------

    #[test]
    fn mask_basic_auth() {
        assert_eq!(
            mask_credentials("http://user:pass@example.com:8080/proxy"),
            "http://****:****@example.com:8080/proxy"
        );
    }

    #[test]
    fn mask_no_scheme() {
        assert_eq!(
            mask_credentials("user:p%40ss@example.com"),
            "****:****@example.com"
        );
    }

    #[test]
    fn mask_no_credentials_unchanged() {
        let s = "https://example.com/path";
        assert_eq!(mask_credentials(s), s);
    }

    #[test]
    fn mask_empty() {
        assert_eq!(mask_credentials(""), "");
    }

    #[test]
    fn mask_log_line_preserves_rest() {
        let log = "[INFO] fetching https://admin:secret123@proxys.io/list";
        assert_eq!(
            mask_credentials(log),
            "[INFO] fetching https://****:****@proxys.io/list"
        );
    }
}
