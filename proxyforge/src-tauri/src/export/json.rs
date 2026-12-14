//! JSON 导出 —— 完整代理结构的 JSON 数组。

use crate::error::AppError;
use serde::Serialize;

/// 完整的代理 DTO，用于对外 JSON 序列化。
///
/// 命令层会把 `store::queries` 查出来的记录映射成这个结构再导出。
#[derive(Debug, Clone, Serialize)]
pub struct Proxy {
    pub id: i64,
    pub host: String,
    pub port: u16,
    pub protocol: String,
    pub latency_ms: Option<u32>,
    pub score: f32,
    pub country: Option<String>,
    pub source: String,
    pub created_at: Option<String>,
    pub updated_at: Option<String>,
}

/// 把完整代理列表序列化成 JSON 字符串。
pub fn export_json(proxies: &[Proxy]) -> Result<String, AppError> {
    // serde_json 失败是内部逻辑问题，包装成 AppError::Internal。
    serde_json::to_string_pretty(proxies)
        .map_err(|e| AppError::Internal(format!("json serialize: {e}")))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn serializes_correctly() {
        let proxies = vec![Proxy {
            id: 1,
            host: "1.2.3.4".to_string(),
            port: 8080,
            protocol: "http".to_string(),
            latency_ms: Some(123),
            score: 0.92,
            country: Some("US".to_string()),
            source: "free-proxy-list.net".to_string(),
            created_at: None,
            updated_at: None,
        }];
        let out = export_json(&proxies).unwrap();
        assert!(out.contains("\"id\""));
        assert!(out.contains("\"1.2.3.4\""));
        assert!(out.contains("0.92"));
    }

    #[test]
    fn empty_array_outputs_square_brackets() {
        let out = export_json(&[]).unwrap();
        assert_eq!(out.trim(), "[]");
    }
}
