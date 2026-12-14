//! 前端事件名常量。

/// 任务 / 检查进度。
pub const EVT_PROGRESS: &str = "progress";

/// 文本日志流。
pub const EVT_LOG: &str = "log";

/// 严重告警。
pub const EVT_ALERT: &str = "alert";

/// 聚合统计数据。
pub const EVT_STATS: &str = "stats";

/// 数据源列表更新。
pub const EVT_SOURCES: &str = "sources";

/// 代理池变更（增 / 删 / 改）。
pub const EVT_PROXIES_CHANGED: &str = "proxies-changed";

/// 任务状态变化。
pub const EVT_TASK: &str = "task";

/// 所有事件名的列表（便于调试遍历）。
pub const ALL_EVENTS: &[&str] = &[
    EVT_PROGRESS,
    EVT_LOG,
    EVT_ALERT,
    EVT_STATS,
    EVT_SOURCES,
    EVT_PROXIES_CHANGED,
    EVT_TASK,
];

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn all_events_are_unique_and_non_empty() {
        let mut seen = std::collections::HashSet::new();
        for e in ALL_EVENTS {
            assert!(!e.is_empty());
            assert!(seen.insert(*e), "duplicate event: {e}");
        }
    }
}
