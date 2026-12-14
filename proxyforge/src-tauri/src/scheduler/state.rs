//! 运行状态机。
//!
//! 状态转移图：
//! ```
//! Idle  ──scrape──▶ Scraping
//! Idle  ──check──▶ Checking
//! Scraping ──────▶ Checking
//! Scraping / Checking ──stop──▶ Idle
//! Scraping / Checking ──pause──▶ Paused
//! Paused ──resume──▶ Idle   （或回到之前的状态）
//! Idle / Scraping / Checking ──schedule──▶ Scheduled
//! * ──failure──▶ Failed
//! ```
//! 禁止的转移：
//! - Idle 不能直接到 Paused（没有在跑，pause 无意义）
//! - Paused 不能直接到 Scraping/Checking（必须先 resume）

use std::time::SystemTime;

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum SchedulerState {
    Idle,
    Scraping,
    Checking,
    Paused,
    Scheduled,
    Failed,
}

pub struct Scheduler {
    state: SchedulerState,
    last_transition: SystemTime,
}

impl Default for Scheduler {
    fn default() -> Self {
        Self::new()
    }
}

impl Scheduler {
    pub fn new() -> Self {
        Self {
            state: SchedulerState::Idle,
            last_transition: SystemTime::now(),
        }
    }

    pub fn state(&self) -> SchedulerState {
        self.state
    }

    /// 尝试转移，失败返回 Err(当前状态)。
    pub fn transition(&mut self, target: SchedulerState) -> Result<SchedulerState, SchedulerState> {
        if !is_valid_transition(self.state, target) {
            return Err(self.state);
        }
        self.state = target;
        self.last_transition = SystemTime::now();
        Ok(target)
    }
}

fn is_valid_transition(from: SchedulerState, to: SchedulerState) -> bool {
    use SchedulerState::*;

    // 自环允许
    if from == to {
        return true;
    }

    // Idle 不能直接 Paused
    if from == Idle && to == Paused {
        return false;
    }
    // Paused 不能直接进入活跃态
    if from == Paused && (to == Scraping || to == Checking || to == Scheduled) {
        return false;
    }
    // 从 Failed 只能回到 Idle 或 Scheduled
    if from == Failed && to != Idle && to != Scheduled {
        return false;
    }

    true
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fresh_is_idle() {
        let s = Scheduler::new();
        assert_eq!(s.state(), SchedulerState::Idle);
    }

    #[test]
    fn idle_to_scraping() {
        let mut s = Scheduler::new();
        assert!(s.transition(SchedulerState::Scraping).is_ok());
        assert_eq!(s.state(), SchedulerState::Scraping);
    }

    #[test]
    fn scraping_to_checking() {
        let mut s = Scheduler::new();
        s.transition(SchedulerState::Scraping).unwrap();
        assert!(s.transition(SchedulerState::Checking).is_ok());
    }

    #[test]
    fn paused_forbidden_from_idle() {
        let mut s = Scheduler::new();
        let r = s.transition(SchedulerState::Paused);
        assert!(r.is_err());
        assert_eq!(r.unwrap_err(), SchedulerState::Idle);
    }

    #[test]
    fn paused_cannot_go_directly_to_scraping() {
        let mut s = Scheduler::new();
        s.transition(SchedulerState::Scraping).unwrap();
        s.transition(SchedulerState::Paused).unwrap();
        let r = s.transition(SchedulerState::Scraping);
        assert!(r.is_err());
    }

    #[test]
    fn any_state_can_go_to_failed() {
        let states = [
            SchedulerState::Idle,
            SchedulerState::Scraping,
            SchedulerState::Checking,
            SchedulerState::Paused,
            SchedulerState::Scheduled,
        ];
        for from in states {
            let mut s = Scheduler::new();
            // 先把 s 转到 from（用已知 ok 的序列）
            match from {
                SchedulerState::Idle => {}
                SchedulerState::Scraping => {
                    s.transition(SchedulerState::Scraping).unwrap();
                }
                SchedulerState::Checking => {
                    s.transition(SchedulerState::Scraping).unwrap();
                    s.transition(SchedulerState::Checking).unwrap();
                }
                SchedulerState::Paused => {
                    s.transition(SchedulerState::Scraping).unwrap();
                    s.transition(SchedulerState::Paused).unwrap();
                }
                SchedulerState::Scheduled => {
                    s.transition(SchedulerState::Scheduled).unwrap();
                }
                SchedulerState::Failed => {}
            }
            let r = s.transition(SchedulerState::Failed);
            assert!(r.is_ok(), "from {:?} to Failed should be ok", from);
        }
    }

    #[test]
    fn resume_paused_goes_to_idle() {
        let mut s = Scheduler::new();
        s.transition(SchedulerState::Scraping).unwrap();
        s.transition(SchedulerState::Paused).unwrap();
        assert!(s.transition(SchedulerState::Idle).is_ok());
    }

    #[test]
    fn failed_can_only_go_to_idle_or_scheduled() {
        let mut s = Scheduler::new();
        s.transition(SchedulerState::Scraping).unwrap();
        s.transition(SchedulerState::Failed).unwrap();
        assert!(s.transition(SchedulerState::Scraping).is_err());
        assert!(s.transition(SchedulerState::Checking).is_err());
        assert!(s.transition(SchedulerState::Paused).is_err());
        assert!(s.transition(SchedulerState::Idle).is_ok());
    }
}
