//! AppDb：对 rusqlite::Connection 的简单 Mutex 包装。

use std::sync::Mutex;

use crate::error::AppError;
use rusqlite::Connection;

/// 应用数据库句柄。
pub struct AppDb {
    conn: Mutex<Connection>,
}

impl AppDb {
    /// 打开（或创建）一个持久化数据库文件。
    pub fn open(path: &str) -> Result<Self, AppError> {
        let conn = Connection::open(path)?;
        Self::apply_pragmas(&conn)?;
        Ok(Self {
            conn: Mutex::new(conn),
        })
    }

    /// 创建一个仅存在于内存中的数据库（测试用）。
    pub fn open_in_memory() -> Result<Self, AppError> {
        let conn = Connection::open_in_memory()?;
        Self::apply_pragmas(&conn)?;
        Ok(Self {
            conn: Mutex::new(conn),
        })
    }

    /// 在持有锁的连接上执行闭包。
    pub fn with_conn<F, R>(&self, f: F) -> Result<R, AppError>
    where
        F: FnOnce(&Connection) -> Result<R, rusqlite::Error>,
    {
        let guard = self.conn.lock().expect("db mutex poisoned");
        f(&guard).map_err(AppError::from)
    }

    fn apply_pragmas(conn: &Connection) -> Result<(), AppError> {
        conn.pragma_update(None, "journal_mode", "WAL")?;
        conn.pragma_update(None, "synchronous", "NORMAL")?;
        conn.pragma_update(None, "foreign_keys", "ON")?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn open_in_memory_works() {
        let db = AppDb::open_in_memory().unwrap();
        db.with_conn(|c| {
            c.execute_batch("CREATE TABLE t(x INTEGER); INSERT INTO t VALUES(1);")
        })
        .unwrap();
    }
}
