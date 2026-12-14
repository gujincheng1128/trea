//! 调度任务查询与管理命令。

use serde::Serialize;
use tauri::State;

use crate::commands::AppState;
use crate::error::AppError;

/// 前端 DTO。
#[derive(Debug, Clone, Serialize)]
pub struct TaskDto {
    pub id: i64,
    pub name: String,
    pub kind: String,
    pub cron: String,
    pub enabled: bool,
    pub last_run: Option<String>,
    pub next_run: Option<String>,
    pub last_status: Option<String>,
}

/// 列出所有调度任务。
#[tauri::command]
pub fn list_tasks(state: State<'_, AppState>) -> Result<Vec<TaskDto>, AppError> {
    let rows = state.db.with_conn(|c| {
        let mut stmt = c.prepare(
            "SELECT id, name, kind, cron, enabled, last_run, next_run, last_status
             FROM tasks ORDER BY id ASC",
        )?;
        let rows = stmt
            .query_map([], |r| {
                Ok((
                    r.get::<_, i64>(0)?,
                    r.get::<_, String>(1)?,
                    r.get::<_, String>(2)?,
                    r.get::<_, String>(3)?,
                    r.get::<_, i64>(4)? != 0,
                    r.get::<_, Option<String>>(5)?,
                    r.get::<_, Option<String>>(6)?,
                    r.get::<_, Option<String>>(7)?,
                ))
            })?
            .collect::<Result<Vec<_>, _>>()?;
        Ok(rows)
    })?;

    Ok(rows
        .into_iter()
        .map(
            |(id, name, kind, cron, enabled, last_run, next_run, last_status)| TaskDto {
                id,
                name,
                kind,
                cron,
                enabled,
                last_run,
                next_run,
                last_status,
            },
        )
        .collect())
}

/// 查询单个任务。
#[tauri::command]
pub fn get_task(state: State<'_, AppState>, id: i64) -> Result<TaskDto, AppError> {
    let row = state.db.with_conn(|c| {
        c.query_row(
            "SELECT id, name, kind, cron, enabled, last_run, next_run, last_status
             FROM tasks WHERE id=?1",
            rusqlite::params![id],
            |r| {
                Ok((
                    r.get::<_, i64>(0)?,
                    r.get::<_, String>(1)?,
                    r.get::<_, String>(2)?,
                    r.get::<_, String>(3)?,
                    r.get::<_, i64>(4)? != 0,
                    r.get::<_, Option<String>>(5)?,
                    r.get::<_, Option<String>>(6)?,
                    r.get::<_, Option<String>>(7)?,
                ))
            },
        )
    })?;

    Ok(TaskDto {
        id: row.0,
        name: row.1,
        kind: row.2,
        cron: row.3,
        enabled: row.4,
        last_run: row.5,
        next_run: row.6,
        last_status: row.7,
    })
}

/// 取消/禁用一个任务（把 enabled 置 0）。
#[tauri::command]
pub fn cancel_task(state: State<'_, AppState>, id: i64) -> Result<(), AppError> {
    state.db.with_conn(|c| {
        c.execute(
            "UPDATE tasks SET enabled=0, updated_at=datetime('now') WHERE id=?1",
            rusqlite::params![id],
        )
    })?;
    Ok(())
}
