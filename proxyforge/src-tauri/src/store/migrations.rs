//! Schema 迁移入口。

use crate::error::AppError;
use crate::store::db::AppDb;

/// 运行 schema.sql 中的全部 DDL / PRAGMA。
///
/// 使用 `execute_batch`，重复调用安全（所有建表语句均含 `IF NOT EXISTS`）。
pub fn run_schema(db: &AppDb) -> Result<(), AppError> {
    let sql = include_str!("schema.sql");
    db.with_conn(|c| c.execute_batch(sql))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn schema_runs_in_memory() {
        let db = AppDb::open_in_memory().unwrap();
        run_schema(&db).unwrap();
        // 表已存在，重复运行不应失败
        run_schema(&db).unwrap();

        let count: i64 = db
            .with_conn(|c| {
                c.query_row(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='sources'",
                    [],
                    |r| r.get(0),
                )
            })
            .unwrap();
        assert_eq!(count, 1);
    }
}
