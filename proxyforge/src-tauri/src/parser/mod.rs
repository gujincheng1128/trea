//! 解析器模块：从原始文本 / 日志 / 表格中抽取代理条目。

pub mod cidr;
pub mod dedupe;
pub mod regex;

// 公共类型重导出，方便上层使用。
pub use cidr::expand_cidr;
pub use dedupe::dedupe_proxies;
pub use regex::{extract_all, Protocol, ProxyCandidate};
