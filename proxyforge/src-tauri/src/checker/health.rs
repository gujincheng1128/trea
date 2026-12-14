//! 检测目标的健康度 + 熔断保护。
//!
//! 当一个检测目标（比如 httpbin.org）连续返回异常时，应该**只写 checks 历史**，
//! **不写 proxies 表的 last_result/status**——否则会把一批本来好的代理误判为坏的。
//!
//! 保护条件：最近 10 次检测结果里连续 5 次失败（滑动窗口）。

use std::collections::VecDeque;

/// 目标健康度跟踪。
#[derive(Debug, Clone)]
pub struct TargetHealth {
    window: VecDeque<bool>, // true = success, false = failure
    max_window: usize,
    consecutive_failures: usize,
}

impl Default for TargetHealth {
    fn default() -> Self {
        Self::new()
    }
}

impl TargetHealth {
    pub fn new() -> Self {
        Self {
            window: VecDeque::with_capacity(10),
            max_window: 10,
            consecutive_failures: 0,
        }
    }

    /// 记录一次检测结果。
    pub fn record_result(&mut self, ok: bool) {
        if self.window.len() >= self.max_window {
            self.window.pop_front();
        }
        self.window.push_back(ok);

        if ok {
            self.consecutive_failures = 0;
        } else {
            self.consecutive_failures += 1;
        }
    }

    /// 连续失败 >= 5 时进入保护期。
    pub fn is_protected(&self) -> bool {
        self.consecutive_failures >= 5
    }

    /// 语义别名：返回 true 时调用方**不更新 proxies 表的 last_result/status**。
    pub fn should_protect(&self) -> bool {
        self.is_protected()
    }

    /// 当前窗口里有多少成功。
    pub fn success_in_window(&self) -> usize {
        self.window.iter().filter(|&&ok| ok).count()
    }

    /// 当前窗口大小。
    pub fn window_size(&self) -> usize {
        self.window.len()
    }

    /// 重置状态（手动恢复）。
    pub fn reset(&mut self) {
        self.window.clear();
        self.consecutive_failures = 0;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fresh_is_not_protected() {
        assert!(!TargetHealth::new().is_protected());
    }

    #[test]
    fn five_consecutive_failures_trigger_protection() {
        let mut h = TargetHealth::new();
        for _ in 0..4 {
            h.record_result(false);
            assert!(!h.is_protected());
        }
        h.record_result(false);
        assert!(h.is_protected());
    }

    #[test]
    fn success_after_failures_breaks_protection() {
        let mut h = TargetHealth::new();
        for _ in 0..5 {
            h.record_result(false);
        }
        assert!(h.is_protected());

        // 一个成功之后，连续失败计数清零
        h.record_result(true);
        assert!(!h.is_protected());
    }

    #[test]
    fn success_count_in_window() {
        let mut h = TargetHealth::new();
        for i in 0..6 {
            h.record_result(i % 2 == 0);
        }
        assert_eq!(h.success_in_window(), 3);
    }

    #[test]
    fn window_holds_at_max_ten() {
        let mut h = TargetHealth::new();
        for _ in 0..100 {
            h.record_result(true);
        }
        assert_eq!(h.window_size(), 10);
    }

    #[test]
    fn reset_clears_everything() {
        let mut h = TargetHealth::new();
        for _ in 0..5 {
            h.record_result(false);
        }
        assert!(h.is_protected());
        h.reset();
        assert!(!h.is_protected());
        assert_eq!(h.window_size(), 0);
    }

    #[test]
    fn should_protect_is_alias() {
        let mut h = TargetHealth::new();
        assert_eq!(h.should_protect(), h.is_protected());
        for _ in 0..5 {
            h.record_result(false);
        }
        assert_eq!(h.should_protect(), h.is_protected());
        assert!(h.should_protect());
    }
}
