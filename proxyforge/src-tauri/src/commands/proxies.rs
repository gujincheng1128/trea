//! 代理池查询与维护命令。

use serde::Serialize;
use tauri::State;

use crate::commands::AppState;
use crate::error::AppError;
use crate::store::queries;

/// 前端 DTO。
#[derive(Debug, Clone, Serialize)]
pub struct ProxyDto {
    pub id: i64,
    pub host: String,
    pub port: u16,
    pub protocol: String,
    pub score: f32,
}

/// 代理统计快照。
#[derive(Debug, Clone, Copy, Serialize)]
pub struct SummaryDto {
    pub total_proxies: i64,
    pub alive_proxies: i64,
    pub total_sources: i64,
}

/// 列出代理池。
///
/// - `threshold`：最低分数过滤，默认 0.0（全部）。
/// - `limit`：最多返回条数，0 表示不限制。
#[tauri::command]
pub fn list_proxies(
    state: State<'_, AppState>,
    threshold: Option<f32>,
    limit: Option<usize>,
) -> Result<Vec<ProxyDto>, AppError> {
    let t = threshold.unwrap_or(0.0);
    let lim = limit.unwrap_or(0);

    let rows = if lim == 0 {
        state.db.with_conn(|c| {
            let mut stmt = c.prepare(
                "SELECT id, host, port, protocol, score FROM proxies
                 WHERE score >= ?1 ORDER BY score DESC",
            )?;
            let rows = stmt
                .query_map(rusqlite::params![t], |r| {
                    Ok((
                        r.get::<_, i64>(0)?,
                        r.get::<_, String>(1)?,
                        r.get::<_, i64>(2)? as u16,
                        r.get::<_, String>(3)?,
                        r.get::<_, f32>(4)?,
                    ))
                })?
                .collect::<Result<Vec<_>, _>>()?;
            Ok(rows)
        })?
    } else {
        queries::list_proxies_with_score(&state.db, t, lim)?
    };

    Ok(rows
        .into_iter()
        .map(|(id, host, port, protocol, score)| ProxyDto {
            id,
            host,
            port,
            protocol,
            score,
        })
        .collect())
}

/// 屏蔽一个代理（把 score 置 0 并记录失败原因）。
///
/// 由于唯一键是 `(host, port, protocol)`，这里直接用 host+port 组合查询
/// 第一个命中的代理行来更新 score。
#[tauri::command]
pub fn blacklist_proxy(
    state: State<'_, AppState>,
    host: String,
    port: u16,
    reason: Option<String>,
) -> Result<(), AppError> {
    let _ = reason; // 当前 schema 没 blacklist 字段，reason 暂不入库
    state.db.with_conn(|c| {
        c.execute(
            "UPDATE proxies SET score=0, failures=failures+1, updated_at=datetime('now')
             WHERE host=?1 AND port=?2",
            rusqlite::params![host, port as i64],
        )
    })?;
    Ok(())
}

/// 重置一个代理的失败计数，让它可以被重新检查。
#[tauri::command]
pub fn retry_proxy(
    state: State<'_, AppState>,
    host: String,
    port: u16,
) -> Result<(), AppError> {
    state.db.with_conn(|c| {
        c.execute(
            "UPDATE proxies SET failures=0, score=0.0, updated_at=datetime('now')
             WHERE host=?1 AND port=?2",
            rusqlite::params![host, port as i64],
        )
    })?;
    Ok(())
}

/// 获取代理池 + 源数量的快照。
#[tauri::command]
pub fn summary(state: State<'_, AppState>) -> Result<SummaryDto, AppError> {
    let s = queries::summary(&state.db)?;
    Ok(SummaryDto {
        total_proxies: s.total_proxies,
        alive_proxies: s.alive_proxies,
        total_sources: s.total_sources,
    })
}
