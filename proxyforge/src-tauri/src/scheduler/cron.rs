//! tokio-cron-scheduler 封装。
//!
//! 核心：scrape 和 check 是两个独立的 cron job，但 scrape 完成后通常**立即**跑 check 收益更高。
//! 所以我们用 `tokio::sync::broadcast` 做触发器：scrape job 完成后 send，check trigger 订阅到就立刻触发一次。
//! 正常 cron tick 继续照常工作。

use std::sync::Arc;

use tokio::sync::broadcast;
use tokio_cron_scheduler::{Job, JobScheduler};
use uuid::Uuid;

use crate::config::SchedulerConfig;

/// 调度事件（用于触发器）。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SchedulerEvent {
    /// scrape 完成（应触发 check）。
    ScrapeFinished,
    /// check 完成。
    CheckFinished,
}

/// 可取消的调度器句柄。
pub struct CronSchedulerHandle {
    inner: Arc<tokio::sync::Mutex<Option<JobScheduler>>>,
    job_ids: Vec<Uuid>,
    /// 广播 channel：scrape / check 完成后 send，外部可 subscribe。
    pub events: broadcast::Sender<SchedulerEvent>,
}

impl CronSchedulerHandle {
    pub async fn new() -> Self {
        let sched = JobScheduler::new()
            .await
            .expect("failed to create JobScheduler");
        let (tx, _) = broadcast::channel::<SchedulerEvent>(64);
        Self {
            inner: Arc::new(tokio::sync::Mutex::new(Some(sched))),
            job_ids: Vec::new(),
            events: tx,
        }
    }

    /// 订阅事件流（scrape 完成 / check 完成）。
    pub fn subscribe(&self) -> broadcast::Receiver<SchedulerEvent> {
        self.events.subscribe()
    }

    /// 把预先构造好的 Job 加进调度器。返回 uuid。
    pub async fn add_job(&mut self, job: Job) -> Result<Uuid, SchedulerError> {
        let mut guard = self.inner.lock().await;
        let sched = guard
            .as_mut()
            .ok_or_else(|| SchedulerError::JobAdd("scheduler not initialized".into()))?;
        let uuid = sched
            .add(job)
            .await
            .map_err(|e| SchedulerError::JobAdd(e.to_string()))?;
        self.job_ids.push(uuid);
        Ok(uuid)
    }

    pub async fn start(&self) -> Result<(), SchedulerError> {
        let mut guard = self.inner.lock().await;
        let sched = guard
            .as_mut()
            .ok_or_else(|| SchedulerError::Start("scheduler not initialized".into()))?;
        sched.start().await.map_err(|e| SchedulerError::Start(e.to_string()))
    }

    pub async fn shutdown(&self) -> Result<(), SchedulerError> {
        let mut guard = self.inner.lock().await;
        if let Some(mut sched) = guard.take() {
            sched.shutdown().await.map_err(|e| SchedulerError::Shutdown(e.to_string()))
        } else {
            Ok(())
        }
    }

    pub fn job_ids(&self) -> &[Uuid] {
        &self.job_ids
    }
}

/// 最常用的简化：用 `Fn() + Send + Sync + 'static` 闭包构造一个 async cron Job。
pub fn new_async_job<F>(cron_expr: &str, runner: F) -> Result<Job, SchedulerError>
where
    F: Fn() + Send + Sync + 'static,
{
    let runner = Arc::new(runner);
    Job::new_async(cron_expr, move |_uuid, _lock| {
        let f = runner.clone();
        Box::pin(async move { f() })
    })
    .map_err(|e| SchedulerError::JobCreate(e.to_string()))
}

/// 辅助：根据 SchedulerConfig 建立一套 CronSchedulerHandle（scrape + check + 自动触发器）。
///
/// 运行时链路：
/// ```text
///   cron tick (scrape) → on_scrape() → events.send(ScrapeFinished)
///                                              ↓
///                              trigger_task (后台) 收到 → 调 on_check()
///   cron tick (check)  → on_check() → events.send(CheckFinished)
/// ```
pub async fn build_default(
    cfg: &SchedulerConfig,
    on_scrape: impl Fn() + Send + Sync + 'static,
    on_check: impl Fn() + Send + Sync + 'static,
) -> Result<CronSchedulerHandle, SchedulerError> {
    let mut handle = CronSchedulerHandle::new().await;
    let events_tx = handle.events.clone();
    let on_scrape = Arc::new(on_scrape);
    let on_check = Arc::new(on_check);

    // 包装 scrape：跑完 send(ScrapeFinished)
    let scrape_tx = events_tx.clone();
    let scrape_inner = on_scrape.clone();
    let scrape_wrapper = move || {
        scrape_inner();
        let _ = scrape_tx.send(SchedulerEvent::ScrapeFinished);
    };

    // 包装 check：跑完 send(CheckFinished)
    let check_tx = events_tx;
    let check_inner = on_check.clone();
    let check_wrapper = move || {
        check_inner();
        let _ = check_tx.send(SchedulerEvent::CheckFinished);
    };

    let scrape_job = new_async_job(&cfg.default_scrape_cron, scrape_wrapper)?;
    let check_job = new_async_job(&cfg.default_check_cron, check_wrapper)?;

    handle.add_job(scrape_job).await?;
    handle.add_job(check_job).await?;

    // ---- 启动自动触发器任务：ScrapeFinished → 立即 on_check() ----
    let mut rx = handle.subscribe();
    let trigger_on_check = on_check;
    tokio::spawn(async move {
        while let Ok(ev) = rx.recv().await {
            if matches!(ev, SchedulerEvent::ScrapeFinished) {
                let f = trigger_on_check.clone();
                tokio::spawn(async move { f() });
            }
        }
    });

    Ok(handle)
}

#[derive(Debug, thiserror::Error)]
pub enum SchedulerError {
    #[error("failed to create cron job: {0}")]
    JobCreate(String),
    #[error("failed to add cron job to scheduler: {0}")]
    JobAdd(String),
    #[error("failed to start scheduler: {0}")]
    Start(String),
    #[error("failed to shutdown scheduler: {0}")]
    Shutdown(String),
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn cron_scheduler_can_be_created() {
        let h = CronSchedulerHandle::new().await;
        assert_eq!(h.job_ids().len(), 0);
    }

    #[test]
    fn cron_expr_can_be_parsed_via_new_async_job() {
        // tokio-cron-scheduler 0.10 使用 cron crate，5 段式 "0 */6 * * *" 应可用
        // 但某些版本要求 6 段式（带秒），兜底用 "0 0 */6 * * *"
        let job = new_async_job("0 0 */6 * * *", || {});
        assert!(job.is_ok());
    }

    #[test]
    fn cron_rejects_garbage_expression() {
        let job = new_async_job("not-a-cron", || {});
        assert!(job.is_err());
    }

    #[tokio::test]
    async fn build_default_adds_two_jobs() {
        let cfg = SchedulerConfig::default();
        let handle = build_default(&cfg, || {}, || {}).await.unwrap();
        assert_eq!(handle.job_ids().len(), 2);
    }
}
