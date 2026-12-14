//! 设置管理命令。

use serde::Serialize;
use tauri::State;

use crate::commands::AppState;
use crate::config::AppConfig;
use crate::error::AppError;

/// 配置 DTO（直接暴露 AppConfig 的所有字段）。
#[derive(Debug, Clone, Serialize)]
pub struct SettingsDto {
    pub config: AppConfig,
}

/// 读取当前全局配置。
#[tauri::command]
pub fn get_settings(state: State<'_, AppState>) -> Result<SettingsDto, AppError> {
    let config = state
        .config
        .lock()
        .map_err(|_| AppError::Internal("config mutex poisoned".into()))?
        .clone();
    Ok(SettingsDto { config })
}

/// 保存一份新的配置。
///
/// 接收完整的 AppConfig 序列化结构，替换内存中的配置。
/// 注：当前版本只更新内存中的 AppState.config，持久化到磁盘可在后续扩展。
#[tauri::command]
pub fn save_settings(
    state: State<'_, AppState>,
    config: AppConfig,
) -> Result<SettingsDto, AppError> {
    let mut guard = state
        .config
        .lock()
        .map_err(|_| AppError::Internal("config mutex poisoned".into()))?;
    *guard = config.clone();
    Ok(SettingsDto { config })
}

/// 把配置重置为默认值。
#[tauri::command]
pub fn reset_settings(state: State<'_, AppState>) -> Result<SettingsDto, AppError> {
    let mut guard = state
        .config
        .lock()
        .map_err(|_| AppError::Internal("config mutex poisoned".into()))?;
    *guard = AppConfig::default();
    Ok(SettingsDto {
        config: guard.clone(),
    })
}
