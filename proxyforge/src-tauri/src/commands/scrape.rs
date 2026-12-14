//! 代理源抓取命令。

use futures::StreamExt;
use std::sync::Arc;
use tauri::State;
use uuid::Uuid;

use crate::commands::AppState;
use crate::config::AppConfig;
use crate::error::AppError;
use crate::parser::{extract_all, Protocol};
use crate::sources::fetcher::fetch_source;
use crate::store::db::AppDb;
use crate::store::queries;

/// 抓取核心（调度器也调用这里）。
pub async fn run_scrape(db: Arc<AppDb>, config: AppConfig) -> Result<usize, AppError> {
    let sources: Vec<String> = db.with_conn(|c| {
        let mut stmt = c.prepare(
            "SELECT url FROM sources WHERE enabled=1 ORDER BY id ASC",
        )?;
        let rows = stmt
            .query_map([], |r| r.get::<_, String>(0))?
            .collect::<Result<Vec<_>, _>>()?;
        Ok(rows)
    })?;

    if sources.is_empty() {
        tracing::info!("scrape skipped: no enabled sources");
        return Ok(0);
    }

    let timeout = config.scraping.timeout_secs;
    let retries = config.scraping.retries as u8;
    let concurrency = config.scraping.concurrency.max(1);

    let source_iter = futures::stream::iter(sources.into_iter().map(|url| {
        let db = db.clone();
        async move {
            let text = match fetch_source(&url, timeout, retries).await {
                Ok(t) => t,
                Err(e) => {
                    tracing::warn!("fetch {} failed: {e}", url);
                    return Ok::<Vec<_>, AppError>(vec![]);
                }
            };

            let candidates = extract_all(&text);
            let mut inserted = Vec::new();
            for cand in candidates {
                let hint = match cand.protocol_hint {
                    Some(h) => h,
                    None => continue,
                };
                let proto_str = match hint {
                    Protocol::Http => "http",
                    Protocol::Https => "https",
                    Protocol::Socks4 => "socks4",
                    Protocol::Socks4a => "socks4a",
                    Protocol::Socks5 => "socks5",
                };
                let id = queries::upsert_proxy(&db, &cand.host, cand.port, proto_str)?;
                inserted.push(id);
            }
            Ok::<Vec<i64>, AppError>(inserted)
        }
    }))
    .buffered(concurrency)
    .collect::<Vec<_>>()
    .await;

    let mut total = 0usize;
    let mut errors = 0usize;
    for r in source_iter {
        match r {
            Ok(ids) => total += ids.len(),
            Err(_) => errors += 1,
        }
    }

    tracing::info!(
        "scrape complete: inserted/updated {} proxies, {} sources errored",
        total,
        errors
    );

    Ok(total)
}

/// Tauri 命令入口：启动一次完整的代理源抓取任务。
#[tauri::command]
pub async fn start_scrape(state: State<'_, AppState>) -> Result<String, AppError> {
    let task_id = Uuid::new_v4().to_string();
    let db = state.db.clone();
    let config = state
        .config
        .lock()
        .map_err(|_| AppError::Internal("config mutex poisoned".into()))?
        .clone();

    run_scrape(db, config).await?;
    Ok(task_id)
}
