//! 代理源管理命令。

use serde::Serialize;
use tauri::State;

use crate::commands::AppState;
use crate::error::AppError;
use crate::store::queries;

/// 前端 DTO。
#[derive(Debug, Clone, Serialize)]
pub struct SourceDto {
    pub id: i64,
    pub url: String,
    pub kind: String,
    pub enabled: bool,
}

/// 列出所有代理源。
#[tauri::command]
pub fn list_sources(state: State<'_, AppState>) -> Result<Vec<SourceDto>, AppError> {
    let rows = queries::list_sources(&state.db)?;
    Ok(rows
        .into_iter()
        .map(|(id, url, kind, enabled)| SourceDto {
            id,
            url,
            kind,
            enabled,
        })
        .collect())
}

/// 新增或更新一个代理源。
///
/// - `url`：源的抓取地址。若已存在则 `kind` 会被更新。
/// - `kind`：`text` / `json` / `html` / `api`。
///
/// 返回 upsert 后的行 id。
#[tauri::command]
pub fn upsert_source(
    state: State<'_, AppState>,
    url: String,
    kind: String,
) -> Result<i64, AppError> {
    if url.trim().is_empty() {
        return Err(AppError::InvalidInput("url must not be empty".into()));
    }
    let id = queries::upsert_source(&state.db, &url, &kind)?;
    Ok(id)
}

/// 切换一个代理源的启用状态。
#[tauri::command]
pub fn toggle_source(
    state: State<'_, AppState>,
    id: i64,
    enabled: bool,
) -> Result<(), AppError> {
    queries::set_source_enabled(&state.db, id, enabled)
}

/// 删除一个代理源。
#[tauri::command]
pub fn delete_source(state: State<'_, AppState>, id: i64) -> Result<(), AppError> {
    queries::delete_source(&state.db, id)
}
