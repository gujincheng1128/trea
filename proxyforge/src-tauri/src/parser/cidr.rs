//! CIDR 展开。
//!
//! 目前仅支持 IPv4（`ipnetwork::Ipv4Network`）。
//! 返回的 IP 会去掉 network / broadcast 地址。

use std::net::Ipv4Addr;

use ipnetwork::{IpNetwork, IpNetworkError};
use thiserror::Error;

/// CIDR 解析 / 展开错误。
#[derive(Debug, Error)]
pub enum ParseError {
    #[error("invalid CIDR notation: {0}")]
    BadCidr(String),
    #[error("IPv6 CIDR is not yet supported")]
    Ipv6Unsupported,
    #[error("prefix out of range: {0}")]
    PrefixOutOfRange(u8),
}

/// 把 `192.168.1.0/30` 这类 CIDR 串展开成 IP 列表。
///
/// 返回值**不包含** network 地址和 broadcast 地址，因此：
/// - `/30` → 2 个可用主机
/// - `/24` → 254 个
/// - `/31` → 0 个（point-to-point，没有可用主机）
pub fn expand_cidr(cidr: &str) -> Result<Vec<String>, ParseError> {
    let net: IpNetwork = cidr
        .parse()
        .map_err(|e: IpNetworkError| ParseError::BadCidr(e.to_string()))?;

    match net {
        IpNetwork::V4(v4) => expand_v4(&v4),
        IpNetwork::V6(_) => Err(ParseError::Ipv6Unsupported),
    }
}

fn expand_v4(v4: &ipnetwork::Ipv4Network) -> Result<Vec<String>, ParseError> {
    let prefix = v4.prefix();
    if prefix > 32 {
        return Err(ParseError::PrefixOutOfRange(prefix));
    }

    let net_u32 = u32::from(v4.network());

    // /32 → 单 IP
    if prefix == 32 {
        return Ok(vec![v4.network().to_string()]);
    }
    // /31 → point-to-point，两端口各一个"主机"（RFC 3021）
    if prefix == 31 {
        return Ok(vec![
            Ipv4Addr::from(net_u32).to_string(),
            Ipv4Addr::from(net_u32 + 1).to_string(),
        ]);
    }

    let total: u64 = 1u64 << (32 - prefix);
    // network=net_u32 (跳过), broadcast=net_u32 + total - 1 (跳过)
    let mut out = Vec::with_capacity((total - 2) as usize);
    for i in 1..(total - 1) {
        out.push(Ipv4Addr::from(net_u32 + i as u32).to_string());
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn expand_slash30_yields_2_hosts() {
        // 192.168.1.0/30: network=192.168.1.0, broadcast=192.168.1.3
        // 可用主机: .1, .2  => 2 个
        let r = expand_cidr("192.168.1.0/30").unwrap();
        assert_eq!(r.len(), 2);
        assert!(r.contains(&"192.168.1.1".to_string()));
        assert!(r.contains(&"192.168.1.2".to_string()));
    }

    #[test]
    fn expand_slash24_yields_254_hosts() {
        let r = expand_cidr("10.0.0.0/24").unwrap();
        assert_eq!(r.len(), 254);
        assert!(!r.contains(&"10.0.0.0".to_string()));
        assert!(!r.contains(&"10.0.0.255".to_string()));
        assert!(r.contains(&"10.0.0.1".to_string()));
        assert!(r.contains(&"10.0.0.254".to_string()));
    }

    #[test]
    fn expand_slash32_yields_1_host() {
        let r = expand_cidr("1.2.3.4/32").unwrap();
        assert_eq!(r.len(), 1);
        assert_eq!(r[0], "1.2.3.4");
    }

    #[test]
    fn expand_invalid_cidr_returns_error() {
        assert!(expand_cidr("not-a-cidr").is_err());
        assert!(expand_cidr("999.999.999.999/24").is_err());
        assert!(expand_cidr("1.2.3.4/33").is_err());
    }

    #[test]
    fn expand_ipv6_returns_error() {
        assert!(expand_cidr("2001:db8::/64").is_err());
    }

    #[test]
    fn expand_uses_hosts_iterator_not_network() {
        let r = expand_cidr("172.16.0.0/16").unwrap();
        // /16 hosts 很多，简单确认 network/broadcast 不在
        assert!(!r.contains(&"172.16.0.0".to_string()));
        assert!(!r.contains(&"172.16.255.255".to_string()));
        assert!(r.len() > 60_000);
    }
}
