//! Tauri 命令层。
//!
//! 每个子模块对应一组前端可调用的命令，通过 `#[tauri::command]` 暴露。
//! 所有命令通过 `tauri::State<'_, AppState>` 注入共享的数据库句柄和配置。

pub mod check;
pub mod export;
pub mod proxies;
pub mod scrape;
pub mod settings;
pub mod sources;
pub mod tasks;

// ---------- 共享应用状态 ----------

use std::sync::Arc;
use std::sync::Mutex;

use crate::config::AppConfig;
use crate::store::db::AppDb;

/// Tauri 全局应用状态。
///
/// 通过 `tauri::Manager::manage` 注入，在各 command 中以
/// `tauri::State<'_, AppState>` 形式获取。
pub struct AppState {
    /// SQLite 数据库句柄（Arc 包装，便于 async 闭包共享）。
    pub db: Arc<AppDb>,
    /// 全局配置（Mutex 保护，允许命令读/写）。
    pub config: Mutex<AppConfig>,
}

// ---------- 公共重导出 ----------

pub use check::*;
pub use export::*;
pub use proxies::*;
pub use scrape::*;
pub use settings::*;
pub use sources::*;
pub use tasks::*;
