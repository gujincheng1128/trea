//! ProxyForge – 代理池采集、验证与导出。
//!
//! 本 crate 暴露 GUI 命令与后台服务的公共 API。

pub mod checker;
pub mod commands;
pub mod config;
pub mod error;
pub mod events;
pub mod export;
pub mod parser;
pub mod scheduler;
pub mod security;
pub mod sources;
pub mod store;
pub mod version;
