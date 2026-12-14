//! 代理检查命令。

use std::sync::Arc;
use tauri::State;
use uuid::Uuid;

use crate::checker::{engine::CheckEngine, ProtocolHint, ProxyKey};
use crate::commands::AppState;
use crate::config::AppConfig;
use crate::error::AppError;
use crate::store::db::AppDb;
use crate::store::queries;

/// 检查核心（调度器也调用这里）。
pub async fn run_check(
    db: Arc<AppDb>,
    config: AppConfig,
    threshold: f32,
    limit: usize,
) -> Result<(), AppError> {
    let lim = if limit == 0 { usize::MAX } else { limit };
    let rows = queries::list_proxies_with_score(&db, threshold, lim)?;

    if rows.is_empty() {
        tracing::info!("check skipped: no proxies at score >= {threshold}");
        return Ok(());
    }

    let mut proxies: Vec<ProxyKey> = Vec::with_capacity(rows.len());
    for (_, host, port, proto, _) in &rows {
        let hint = match proto.as_str() {
            "https" => ProtocolHint::Https,
            "socks4" => ProtocolHint::Socks4,
            "socks4a" => ProtocolHint::Socks4a,
            "socks5" => ProtocolHint::Socks5,
            _ => ProtocolHint::Http,
        };
        proxies.push(ProxyKey {
            host: host.clone(),
            port: *port,
            protocol: hint,
            username: None,
            password: None,
        });
    }

    let mut engine = CheckEngine::with_db(config.clone(), db);
    let stats = engine.run(proxies).await?;

    tracing::info!(
        "check complete: total={} passed={} failed={} skipped={} throughput={:.2}/s",
        stats.total,
        stats.passed,
        stats.failed,
        stats.skipped,
        stats.throughput,
    );

    Ok(())
}

/// Tauri 命令入口：启动一次代理检查任务。
#[tauri::command]
pub async fn start_check(
    state: State<'_, AppState>,
    threshold: Option<f32>,
    limit: Option<usize>,
) -> Result<String, AppError> {
    let task_id = Uuid::new_v4().to_string();
    let config = state
        .config
        .lock()
        .map_err(|_| AppError::Internal("config mutex poisoned".into()))?
        .clone();

    let t = threshold.unwrap_or(config.checking.min_score);
    let lim = limit.unwrap_or(0);
    let db = state.db.clone();

    run_check(db, config, t, lim).await?;
    Ok(task_id)
}
