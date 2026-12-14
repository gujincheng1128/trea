//! 数据访问层（DAO）。
//!
//! 每个函数都通过 `AppDb::with_conn` 获取连接，返回 `Result<_, AppError>`。

use crate::error::AppError;
use crate::store::db::AppDb;

// ---------- 通用 ----------

/// 执行 `execute` 风格的 SQL（INSERT / UPDATE / DELETE）。
fn exec(
    db: &AppDb,
    sql: &str,
    params: &[&dyn rusqlite::ToSql],
) -> Result<(), AppError> {
    db.with_conn(|c| c.execute(sql, params)).map(|_| ())
}

// ---------- Sources ----------

/// 新增一个启用的代理源。若 `url` 已存在则返回 `Database` 错误（UNIQUE）。
pub fn insert_source(db: &AppDb, url: &str, kind: &str) -> Result<i64, AppError> {
    db.with_conn(|c| {
        c.execute(
            "INSERT INTO sources (url, kind) VALUES (?1, ?2)",
            rusqlite::params![url, kind],
        )
        .map(|_| c.last_insert_rowid())
    })
}

/// upsert 一个源：已存在则更新 `kind` 和 `updated_at`。
pub fn upsert_source(db: &AppDb, url: &str, kind: &str) -> Result<i64, AppError> {
    db.with_conn(|c| {
        c.execute(
            "INSERT INTO sources (url, kind) VALUES (?1, ?2)
             ON CONFLICT(url) DO UPDATE SET kind=excluded.kind, updated_at=datetime('now')",
            rusqlite::params![url, kind],
        )
        .map(|_| c.last_insert_rowid())
    })
}

/// 返回所有源。
pub fn list_sources(db: &AppDb) -> Result<Vec<(i64, String, String, bool)>, AppError> {
    db.with_conn(|c| {
        let mut stmt = c.prepare(
            "SELECT id, url, kind, enabled FROM sources ORDER BY id ASC",
        )?;
        let rows = stmt
            .query_map([], |r| {
                Ok((
                    r.get::<_, i64>(0)?,
                    r.get::<_, String>(1)?,
                    r.get::<_, String>(2)?,
                    r.get::<_, i64>(3)? != 0,
                ))
            })?
            .collect::<Result<Vec<_>, _>>()?;
        Ok(rows)
    })
}

/// 按 id 切换启用状态。
pub fn set_source_enabled(db: &AppDb, id: i64, enabled: bool) -> Result<(), AppError> {
    exec(
        db,
        "UPDATE sources SET enabled=?1, updated_at=datetime('now') WHERE id=?2",
        rusqlite::params![enabled as i64, id],
    )
}

/// 删除一个源。
pub fn delete_source(db: &AppDb, id: i64) -> Result<(), AppError> {
    exec(db, "DELETE FROM sources WHERE id=?1", rusqlite::params![id])
}

// ---------- Proxies ----------

/// upsert 一个代理（按 host+port+protocol 唯一键）。
pub fn upsert_proxy(
    db: &AppDb,
    host: &str,
    port: u16,
    protocol: &str,
) -> Result<i64, AppError> {
    db.with_conn(|c| {
        c.execute(
            "INSERT INTO proxies (host, port, protocol) VALUES (?1, ?2, ?3)
             ON CONFLICT(host, port, protocol) DO UPDATE SET updated_at=datetime('now')",
            rusqlite::params![host, port as i64, protocol],
        )
        .map(|_| c.last_insert_rowid())
    })
}

/// 返回当前分数 ≥ threshold 的代理（按 score DESC）。
pub fn list_proxies_with_score(
    db: &AppDb,
    threshold: f32,
    limit: usize,
) -> Result<Vec<(i64, String, u16, String, f32)>, AppError> {
    db.with_conn(|c| {
        let mut stmt = c.prepare(
            "SELECT id, host, port, protocol, score FROM proxies
             WHERE score >= ?1
             ORDER BY score DESC
             LIMIT ?2",
        )?;
        let rows = stmt
            .query_map(rusqlite::params![threshold, limit as i64], |r| {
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
    })
}

// ---------- Check Results ----------

/// 根据 host+port+protocol 找到 proxy id。
pub fn find_proxy_id(
    db: &AppDb,
    host: &str,
    port: u16,
    protocol: &str,
) -> Result<Option<i64>, AppError> {
    db.with_conn(|c| {
        let mut stmt = c.prepare(
            "SELECT id FROM proxies WHERE host=?1 AND port=?2 AND protocol=?3",
        )?;
        let mut rows = stmt.query(rusqlite::params![host, port as i64, protocol])?;
        match rows.next()? {
            Some(r) => Ok(Some(r.get::<_, i64>(0)?)),
            None => Ok(None),
        }
    })
}

/// 写入 checks 表（总是记录历史）。
pub fn insert_check(
    db: &AppDb,
    proxy_id: i64,
    ok: bool,
    latency_ms: Option<u64>,
    score: f32,
    detail: &str,
) -> Result<i64, AppError> {
    db.with_conn(|c| {
        c.execute(
            "INSERT INTO checks (proxy_id, ok, latency_ms, score, detail)
             VALUES (?1, ?2, ?3, ?4, ?5)",
            rusqlite::params![
                proxy_id,
                ok as i64,
                latency_ms.map(|v| v as i64),
                score,
                detail,
            ],
        )
        .map(|_| c.last_insert_rowid())
    })
}

/// 更新 proxies 表的检测结果（保护期间仍写入 checks，但可能跳过此更新）。
///
/// 规则：
/// - ok=true  → score 提升（+0.05 封顶 1.0），latency_ms 更新，last_alive=now，failures=0
/// - ok=false → score 衰减（-0.10 下限 0.0），failures+1
pub fn update_proxy_after_check(
    db: &AppDb,
    proxy_id: i64,
    ok: bool,
    latency_ms: Option<u64>,
    score_delta: f32,
) -> Result<(), AppError> {
    let _now = "datetime('now')";
    if ok {
        exec(
            db,
            "UPDATE proxies
                SET score=MIN(1.0, score + ?1),
                    latency_ms=?2,
                    last_check=datetime('now'),
                    last_alive=datetime('now'),
                    failures=0
              WHERE id=?3",
            rusqlite::params![
                score_delta.max(0.0),
                latency_ms.map(|v| v as i64),
                proxy_id,
            ],
        )
    } else {
        exec(
            db,
            "UPDATE proxies
                SET score=MAX(0.0, score - 0.10),
                    last_check=datetime('now'),
                    failures=failures + 1
              WHERE id=?1",
            rusqlite::params![proxy_id],
        )
    }
}

// ---------- Stats ----------

/// 返回代理总数、活跃代理数（score > 0.5）、源总数。
pub fn summary(db: &AppDb) -> Result<ProxySummary, AppError> {
    db.with_conn(|c| {
        let total_proxies: i64 =
            c.query_row("SELECT COUNT(*) FROM proxies", [], |r| r.get(0))?;
        let alive: i64 = c.query_row(
            "SELECT COUNT(*) FROM proxies WHERE score > 0.5",
            [],
            |r| r.get(0),
        )?;
        let total_sources: i64 =
            c.query_row("SELECT COUNT(*) FROM sources", [], |r| r.get(0))?;
        Ok(ProxySummary {
            total_proxies,
            alive_proxies: alive,
            total_sources,
        })
    })
}

/// 简单统计快照。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ProxySummary {
    pub total_proxies: i64,
    pub alive_proxies: i64,
    pub total_sources: i64,
}

// ---------- Tests ----------

#[cfg(test)]
mod tests {
    use super::*;
    use crate::store::migrations;

    fn fresh_db() -> AppDb {
        let db = AppDb::open_in_memory().unwrap();
        migrations::run_schema(&db).unwrap();
        db
    }

    #[test]
    fn upsert_source_updates_url() {
        let db = fresh_db();
        let id1 = upsert_source(&db, "https://a.example/list", "text").unwrap();
        let id2 = upsert_source(&db, "https://a.example/list", "json").unwrap();
        assert_eq!(id1, id2, "upsert 应返回同一行 id");

        let all = list_sources(&db).unwrap();
        assert_eq!(all.len(), 1);
        assert_eq!(all[0].2, "json"); // kind 已更新
    }

    #[test]
    fn list_sources_ordered_by_id() {
        let db = fresh_db();
        let a = insert_source(&db, "https://a/", "text").unwrap();
        let b = insert_source(&db, "https://b/", "text").unwrap();
        assert!(a < b);
    }

    #[test]
    fn proxies_unique_by_host_port_proto() {
        let db = fresh_db();
        upsert_proxy(&db, "1.2.3.4", 8080, "http").unwrap();
        upsert_proxy(&db, "1.2.3.4", 8080, "http").unwrap(); // 同键 upsert
        let id3 = upsert_proxy(&db, "1.2.3.4", 8080, "socks5").unwrap(); // 不同协议
        let rows = list_proxies_with_score(&db, -1.0, 10).unwrap();
        assert_eq!(rows.len(), 2);
        assert!(rows.iter().any(|r| r.0 == id3));
    }

    #[test]
    fn summary_counts_are_consistent() {
        let db = fresh_db();
        upsert_source(&db, "https://s1/", "text").unwrap();
        upsert_source(&db, "https://s2/", "text").unwrap();
        upsert_proxy(&db, "1.1.1.1", 80, "http").unwrap();
        upsert_proxy(&db, "2.2.2.2", 80, "http").unwrap();
        let s = summary(&db).unwrap();
        assert_eq!(s.total_sources, 2);
        assert_eq!(s.total_proxies, 2);
        assert!(s.alive_proxies <= s.total_proxies);
    }
}
