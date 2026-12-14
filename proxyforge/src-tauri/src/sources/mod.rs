//! 代理源模块：内置列表 + HTTP 抓取 + 来源管理。

pub mod builtin;
pub mod fetcher;
pub mod manager;

pub use builtin::{SourceDef, BUILTIN_SOURCES};
pub use fetcher::fetch_source;
pub use manager::SourceManager;
