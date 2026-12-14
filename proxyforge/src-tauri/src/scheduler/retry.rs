//! 失败退避 + 复测队列。
//!
//! - `RetryQueue`：VecDeque + 每个代理一个 `RetryState`
//! - 退避公式：`min(5min, 2^attempt × 5s)`
//! - `take_due()`：返回所有到达 retry_time 的代理，并在队中消费掉

use std::collections::{HashMap, VecDeque};
use std::time::{SystemTime, UNIX_EPOCH};

use crate::checker::ProxyKey;

/// 单个代理的重试状态。
#[derive(Debug, Clone)]
pub struct RetryState {
    pub attempt: u32,
    pub retry_at_secs: u64,
}

/// 失败重试队列。
#[derive(Debug, Default)]
pub struct RetryQueue {
    // FIFO 顺序
    queue: VecDeque<ProxyKey>,
    states: HashMap<ProxyKey, RetryState>,
}

impl RetryQueue {
    pub fn new() -> Self {
        Self::default()
    }

    /// 退避时间 = min(5min, 5s × 2^attempt_count)。
    /// attempt_count 基于**这次尝试的次数**（0 表示第一次重试，5s）。
    pub fn enqueue(&mut self, proxy: ProxyKey, attempt_count: u32) {
        let delay_secs = backoff_seconds(attempt_count);
        let retry_at = now_secs() + delay_secs;

        self.states.insert(
            proxy.clone(),
            RetryState {
                attempt: attempt_count,
                retry_at_secs: retry_at,
            },
        );

        // 如果之前不在队列里才 push_back
        if !self.queue.contains(&proxy) {
            self.queue.push_back(proxy);
        }
    }

    /// 取走到期的代理。返回它们（并从队里移除）。
    pub fn take_due(&mut self) -> Vec<ProxyKey> {
        let now = now_secs();
        let mut out = Vec::new();
        let mut remaining = VecDeque::new();

        while let Some(p) = self.queue.pop_front() {
            if let Some(st) = self.states.get(&p) {
                if st.retry_at_secs <= now {
                    out.push(p);
                } else {
                    remaining.push_back(p);
                }
            } else {
                remaining.push_back(p);
            }
        }
        self.queue = remaining;

        // 清理 states 中已经 take 走的
        for p in &out {
            self.states.remove(p);
        }
        out
    }

    pub fn len(&self) -> usize {
        self.queue.len()
    }

    pub fn is_empty(&self) -> bool {
        self.queue.is_empty()
    }

    /// 清理指定代理的状态（手动取消）。
    pub fn remove(&mut self, proxy: &ProxyKey) {
        self.states.remove(proxy);
        self.queue.retain(|p| p != proxy);
    }
}

/// 退避秒数：`min(300, 5 * 2^attempt)`，attempt 从 0 开始。
pub fn backoff_seconds(attempt: u32) -> u64 {
    // 手动实现：5 * 2^attempt，避免 attempt 过大时溢出
    let factor = 1u64.checked_shl(attempt.min(6)).unwrap_or(64);
    let exp = 5u64.saturating_mul(factor);
    exp.min(300)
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

    fn mk() -> ProxyKey {
        ProxyKey::new_http("1.1.1.1", 1)
    }

    #[test]
    fn backoff_formula() {
        assert_eq!(backoff_seconds(0), 5);     // 5 × 1 = 5
        assert_eq!(backoff_seconds(1), 10);    // 5 × 2 = 10
        assert_eq!(backoff_seconds(2), 20);
        assert_eq!(backoff_seconds(3), 40);
        assert_eq!(backoff_seconds(4), 80);
        assert_eq!(backoff_seconds(5), 160);
        assert_eq!(backoff_seconds(6), 300);   // 5×64=320 → cap 到 300
        assert_eq!(backoff_seconds(100), 300);
    }

    #[test]
    fn empty_queue_take_due_is_empty() {
        let mut q = RetryQueue::new();
        assert!(q.take_due().is_empty());
        assert!(q.is_empty());
    }

    #[test]
    fn take_due_returns_expired_immediately_for_attempt_zero() {
        let mut q = RetryQueue::new();
        q.enqueue(mk(), 0);
        // attempt=0 → 5s 后到期，现在不会到期
        let due = q.take_due();
        assert!(due.is_empty());
        assert_eq!(q.len(), 1);
    }

    #[test]
    fn take_due_can_return_due_if_we_backdate() {
        // 模拟：把某个代理的 retry_at 改成过去时间
        let mut q = RetryQueue::new();
        q.enqueue(mk(), 0);
        // 手动把 retry_at 改到 0
        q.states
            .get_mut(&mk())
            .unwrap()
            .retry_at_secs = 0;
        let due = q.take_due();
        assert_eq!(due.len(), 1);
        assert!(q.is_empty());
    }

    #[test]
    fn enqueue_same_proxy_multiple_times_updates_attempt_but_no_duplicate() {
        let mut q = RetryQueue::new();
        q.enqueue(mk(), 0);
        q.enqueue(mk(), 1); // 升级到 attempt=1
        assert_eq!(q.len(), 1);
        assert_eq!(q.states.get(&mk()).unwrap().attempt, 1);
    }

    #[test]
    fn remove_cleans_both_queue_and_states() {
        let mut q = RetryQueue::new();
        q.enqueue(mk(), 0);
        assert_eq!(q.len(), 1);
        q.remove(&mk());
        assert!(q.is_empty());
        assert!(q.states.is_empty());
    }
}
