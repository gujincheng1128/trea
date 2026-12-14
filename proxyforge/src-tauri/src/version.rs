//! 版本与应用名常量。

/// 应用版本号，取自 Cargo.toml。
pub const VERSION: &str = env!("CARGO_PKG_VERSION");

/// 应用显示名称。
pub const APP_NAME: &str = "ProxyForge";

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn constants_are_non_empty() {
        assert!(!VERSION.is_empty());
        assert_eq!(APP_NAME, "ProxyForge");
    }
}
