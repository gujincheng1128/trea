//! 代理池导出命令。

use std::fs;
use std::path::Path;

use tauri::State;

use crate::checker::{ProtocolHint, ProxyKey};
use crate::commands::AppState;
use crate::error::AppError;
use crate::export::{clash::export_clash, csv::export_csv, json::export_json, txt::export_txt};
use crate::store::queries;

/// 支持的导出格式。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ExportFormat {
    /// 纯文本 `scheme://host:port` 列表。
    Txt,
    /// 带元数据的 CSV。
    Csv,
    /// 完整 JSON 数组。
    Json,
    /// Clash YAML 片段。
    Clash,
}

impl ExportFormat {
    pub fn from_str_safe(s: &str) -> Result<Self, AppError> {
        match s.to_ascii_lowercase().as_str() {
            "txt" => Ok(ExportFormat::Txt),
            "csv" => Ok(ExportFormat::Csv),
            "json" => Ok(ExportFormat::Json),
            "clash" | "yaml" => Ok(ExportFormat::Clash),
            other => Err(AppError::InvalidInput(format!(
                "unknown export format: {other} (supported: txt, csv, json, clash)"
            ))),
        }
    }
}

/// 把数据库里的代理导出为指定格式，并写入文件或返回内容。
///
/// - `format`：`txt` / `csv` / `json` / `clash`。
/// - `threshold`：最低分数过滤（可选，默认 0.0）。
/// - `output_path`：目标文件路径。为空时直接返回导出内容。
#[tauri::command]
pub fn export_proxies(
    state: State<'_, AppState>,
    format: String,
    threshold: Option<f32>,
    output_path: Option<String>,
) -> Result<String, AppError> {
    let fmt = ExportFormat::from_str_safe(&format)?;
    let t = threshold.unwrap_or(0.0);

    let rows = queries::list_proxies_with_score(&state.db, t, 0)?;

    let content = match fmt {
        ExportFormat::Txt | ExportFormat::Clash => {
            // 这两种格式需要 ProxyKey 列表
            let keys = rows
                .iter()
                .map(|(_, host, port, proto, _)| {
                    let hint = match proto.as_str() {
                        "https" => ProtocolHint::Https,
                        "socks4" => ProtocolHint::Socks4,
                        "socks4a" => ProtocolHint::Socks4a,
                        "socks5" => ProtocolHint::Socks5,
                        _ => ProtocolHint::Http,
                    };
                    ProxyKey {
                        host: host.clone(),
                        port: *port,
                        protocol: hint,
                        username: None,
                        password: None,
                    }
                })
                .collect::<Vec<_>>();

            match fmt {
                ExportFormat::Txt => export_txt(&keys),
                ExportFormat::Clash => export_clash(&keys),
                _ => unreachable!(),
            }
        }

        ExportFormat::Json => {
            use crate::export::json::Proxy;
            let proxies = rows
                .iter()
                .map(|(id, host, port, protocol, score)| Proxy {
                    id: *id,
                    host: host.clone(),
                    port: *port,
                    protocol: protocol.clone(),
                    latency_ms: None,
                    score: *score,
                    country: None,
                    source: String::new(),
                    created_at: None,
                    updated_at: None,
                })
                .collect::<Vec<_>>();
            export_json(&proxies)?
        }

        ExportFormat::Csv => {
            let csv_rows = rows
                .iter()
                .map(|(_, host, port, protocol, score)| {
                    (
                        host.clone(),
                        format!("{}:{}", port, protocol),
                        None::<u32>,
                        format!("{:.2}", score),
                        String::new(),
                        String::new(),
                    )
                })
                .collect::<Vec<_>>();
            export_csv(&csv_rows, "proxyforge")
        }
    };

    // 写入文件或直接返回
    if let Some(path) = output_path.as_deref().filter(|p| !p.is_empty()) {
        let p = Path::new(path);
        if let Some(parent) = p.parent() {
            fs::create_dir_all(parent)
                .map_err(|e| AppError::Other(format!("create dir: {e}")))?;
        }
        fs::write(p, &content).map_err(|e| AppError::Other(format!("write file: {e}")))?;
        Ok(format!("exported {} proxies to {}", rows.len(), path))
    } else {
        Ok(content)
    }
}
