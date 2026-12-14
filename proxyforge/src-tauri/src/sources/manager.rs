//! 来源启停 + 降权管理。
//!
//! 每个来源维护自己的 `SourceState`：
//! - `consecutive_failures` 连续失败计数
//! - `consecutive_successes` 连续成功计数
//! - `backoff_until` 降权截止时间（Unix 秒）
//! - `enabled` 手动开关
//!
//! 降权规则：
//! - 3 次连续失败 → backoff 24h
//! - 5 次连续失败 → 自动禁用（enabled=false）
//! - 3 次连续成功 → 恢复失败计数 & backoff

use std::collections::HashMap;
use std::time::{SystemTime, UNIX_EPOCH};

/// 单个来源的运行状态。
#[derive(Debug, Clone)]
pub struct SourceState {
    pub enabled: bool,
    pub consecutive_failures: u32,
    pub consecutive_successes: u32,
    pub backoff_until_secs: u64,
}

impl Default for SourceState {
    fn default() -> Self {
        Self {
            enabled: true,
            consecutive_failures: 0,
            consecutive_successes: 0,
            backoff_until_secs: 0,
        }
    }
}

/// 来源管理器。
#[derive(Debug, Default)]
pub struct SourceManager {
    states: HashMap<String, SourceState>,
}

impl SourceManager {
    pub fn new() -> Self {
        Self::default()
    }

    fn state_mut(&mut self, name: &str) -> &mut SourceState {
        self.states.entry(name.to_string()).or_default()
    }

    fn state(&self, name: &str) -> Option<&SourceState> {
        self.states.get(name)
    }

    /// 标记一次失败。返回是否触发了禁用（5 次失败）。
    pub fn mark_failure(&mut self, name: &str) -> MarkResult {
        let s = self.state_mut(name);
        s.consecutive_failures += 1;
        s.consecutive_successes = 0;

        let now = now_secs();
        if s.consecutive_failures >= 5 {
            s.enabled = false;
            MarkResult::AutoDisabled
        } else if s.consecutive_failures >= 3 {
            s.backoff_until_secs = now + 24 * 3600;
            MarkResult::BackedOff
        } else {
            MarkResult::Ok
        }
    }

    /// 标记一次成功。3 次连续成功后清零 backoff。
    pub fn mark_success(&mut self, name: &str) {
        let s = self.state_mut(name);
        s.consecutive_successes += 1;
        s.consecutive_failures = 0;

        if s.consecutive_successes >= 3 {
            s.backoff_until_secs = 0;
        }
    }

    /// 这个来源现在要不要抓？
    pub fn is_active(&self, name: &str) -> bool {
        match self.state(name) {
            None => true, // 新来源默认 active
            Some(s) => {
                if !s.enabled {
                    return false;
                }
                if s.backoff_until_secs > 0 && now_secs() < s.backoff_until_secs {
                    return false;
                }
                true
            }
        }
    }

    /// 手动禁用 / 启用。
    pub fn set_enabled(&mut self, name: &str, enabled: bool) {
        let s = self.state_mut(name);
        s.enabled = enabled;
        if enabled {
            s.consecutive_failures = 0;
            s.consecutive_successes = 0;
            s.backoff_until_secs = 0;
        }
    }

    /// 返回一个来源当前的状态快照（调试用）。
    pub fn snapshot(&self, name: &str) -> Option<&SourceState> {
        self.state(name)
    }
}

pub enum MarkResult {
    /// 普通失败
    Ok,
    /// 触发 24h 降权
    BackedOff,
    /// 触发自动禁用（5 次失败）
    AutoDisabled,
}

fn now_secs() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fresh_source_is_active() {
        let m = SourceManager::new();
        assert!(m.is_active("foo"));
    }

    #[test]
    fn three_failures_trigger_backoff() {
        let mut m = SourceManager::new();
        let r = m.mark_failure("s1");
        assert!(matches!(r, MarkResult::Ok));
        let r = m.mark_failure("s1");
        assert!(matches!(r, MarkResult::Ok));
        let r = m.mark_failure("s1");
        assert!(matches!(r, MarkResult::BackedOff));

        // backoff 生效中，is_active 应返回 false
        assert!(!m.is_active("s1"));
        let snap = m.snapshot("s1").unwrap();
        assert!(snap.backoff_until_secs > now_secs());
        assert_eq!(snap.consecutive_failures, 3);
    }

    #[test]
    fn five_failures_trigger_auto_disable() {
        let mut m = SourceManager::new();
        for _ in 0..4 {
            m.mark_failure("s1");
        }
        let r = m.mark_failure("s1");
        assert!(matches!(r, MarkResult::AutoDisabled));
        assert!(!m.is_active("s1"));
        assert!(!m.snapshot("s1").unwrap().enabled);
    }

    #[test]
    fn three_successes_clear_backoff() {
        let mut m = SourceManager::new();
        for _ in 0..3 {
            m.mark_failure("s1");
        }
        assert!(!m.is_active("s1"));

        // 即使在 backoff 期间 mark_success 也会累计
        m.mark_success("s1");
        m.mark_success("s1");
        assert!(!m.is_active("s1")); // 还没到 3 次
        m.mark_success("s1");
        assert!(m.is_active("s1"));
        let snap = m.snapshot("s1").unwrap();
        assert_eq!(snap.backoff_until_secs, 0);
        assert_eq!(snap.consecutive_failures, 0);
        assert_eq!(snap.consecutive_successes, 3);
    }

    #[test]
    fn manual_enable_clears_state() {
        let mut m = SourceManager::new();
        for _ in 0..5 {
            m.mark_failure("s1");
        }
        assert!(!m.is_active("s1"));

        m.set_enabled("s1", true);
        assert!(m.is_active("s1"));
        let snap = m.snapshot("s1").unwrap();
        assert!(snap.enabled);
        assert_eq!(snap.consecutive_failures, 0);
        assert_eq!(snap.backoff_until_secs, 0);
    }

    #[test]
    fn different_sources_independent() {
        let mut m = SourceManager::new();
        for _ in 0..5 {
            m.mark_failure("a");
        }
        assert!(!m.is_active("a"));
        assert!(m.is_active("b"));
    }
}
