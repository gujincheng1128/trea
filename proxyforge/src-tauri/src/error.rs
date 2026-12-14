use thiserror::Error;

/// 应用统一错误类型。
#[derive(Debug, Error)]
pub enum AppError {
    /// 数据库读写错误。
    #[error("database error: {0}")]
    Database(String),

    /// 拉取代理源失败。
    #[error("fetch error: {0}")]
    Fetch(String),

    /// 代理连通性 / 匿名性检查失败。
    #[error("check error: {0}")]
    Check(String),

    /// 查询的实体不存在。
    #[error("not found: {0}")]
    NotFound(String),

    /// 输入参数非法。
    #[error("invalid input: {0}")]
    InvalidInput(String),

    /// 内部逻辑错误（不应出现）。
    #[error("internal error: {0}")]
    Internal(String),

    /// 其他未分类错误。
    #[error("{0}")]
    Other(String),
}

// ---------- From impls ----------

impl From<rusqlite::Error> for AppError {
    fn from(err: rusqlite::Error) -> Self {
        AppError::Database(err.to_string())
    }
}

impl From<reqwest::Error> for AppError {
    fn from(err: reqwest::Error) -> Self {
        AppError::Fetch(err.to_string())
    }
}

impl From<anyhow::Error> for AppError {
    fn from(err: anyhow::Error) -> Self {
        AppError::Other(err.to_string())
    }
}

impl From<String> for AppError {
    fn from(s: String) -> Self {
        AppError::Other(s)
    }
}

impl From<&str> for AppError {
    fn from(s: &str) -> Self {
        AppError::Other(s.to_string())
    }
}

impl From<AppError> for tauri::ipc::InvokeError {
    fn from(err: AppError) -> Self {
        tauri::ipc::InvokeError::from_anyhow(anyhow::anyhow!(err.to_string()))
    }
}

impl AppError {
    /// 给前端返回的简洁可读字符串。
    pub fn user_message(&self) -> String {
        self.to_string()
    }

    /// 原始错误详情（用于日志）。
    pub fn debug_message(&self) -> String {
        format!("{self:?}")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn error_display_formats_all_variants() {
        let variants: Vec<Box<dyn std::fmt::Display>> = vec![
            Box::new(AppError::Database("locked".into())),
            Box::new(AppError::Fetch("timeout".into())),
            Box::new(AppError::Check("refused".into())),
            Box::new(AppError::NotFound("src #3".into())),
            Box::new(AppError::InvalidInput("bad url".into())),
            Box::new(AppError::Internal("boom".into())),
            Box::new(AppError::Other("misc".into())),
        ];
        for v in variants {
            assert!(!v.to_string().is_empty());
        }
    }

    #[test]
    fn from_string_produces_other() {
        let e: AppError = "hi".to_string().into();
        assert!(matches!(e, AppError::Other(_)));
    }
}
