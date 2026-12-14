//! 并发检测调度器。
//!
//! 使用 `futures::stream::buffered(concurrency)` 控制并发度。
//! 每个检测结果会：
//! - 写入 `checks` 表（总是写入，记录历史）
//! - 写入 `proxies` 表的 `last_check / last_alive / score / latency_ms / failures`
//!   （**保护期间仍写入 checks，但会跳过 proxies 更新**，避免波动放大）
//!
//! 同时实时推送 `EVT_PROGRESS` 事件。

use std::collections::BTreeMap;
use std::sync::Arc;
use std::time::{Duration, Instant};

use futures::StreamExt;
use tokio::sync::mpsc;
use tokio_util::sync::CancellationToken;

use crate::checker::health::TargetHealth;
use crate::checker::http::check_http;
use crate::checker::socks::check_socks;
use crate::checker::{CheckError, CheckOk, ProxyKey, ProtocolHint};
use crate::config::AppConfig;
use crate::error::AppError;
use crate::store::db::AppDb;
use crate::store::queries;

/// 一次检测任务的结果（带额外元数据）。
#[derive(Debug, Clone)]
pub struct CheckTaskResult {
    pub proxy: ProxyKey,
    pub ok: Option<CheckOk>,
    pub err: Option<CheckError>,
}

/// 调度器统计信息。
#[derive(Debug, Clone, Default, serde::Serialize)]
pub struct TaskStats {
    pub total: usize,
    pub passed: usize,
    pub failed: usize,
    pub skipped: usize,
    /// 分桶延迟直方图（bucket_ms → count），桶：0-200, 200-500, 500-1000, 1000-3000, 3000+
    pub latency_histogram: BTreeMap<&'static str, usize>,
    /// 代理 / 秒。
    pub throughput: f64,
    /// 预计剩余秒（粗略）。
    pub eta_secs: u64,
}

impl TaskStats {
    fn bucketize(lat_ms: u64) -> &'static str {
        match lat_ms {
            0..=200 => "0-200",
            201..=500 => "201-500",
            501..=1000 => "501-1000",
            1001..=3000 => "1001-3000",
            _ => "3000+",
        }
    }

    pub fn observe_latency(&mut self, lat_ms: u64) {
        *self.latency_histogram.entry(Self::bucketize(lat_ms)).or_insert(0) += 1;
    }
}

/// 并发检测引擎。
pub struct CheckEngine {
    pub config: AppConfig,
    pub target_health: TargetHealth,
    pub cancel: CancellationToken,
    pub progress_tx: Option<mpsc::Sender<ProgressEvent>>,
    /// 数据库句柄（测试时可以传 None 跳过写库）。
    pub db: Option<Arc<AppDb>>,
}

/// 进度事件。
#[derive(Debug, Clone, serde::Serialize)]
pub struct ProgressEvent {
    pub done: usize,
    pub total: usize,
    pub passed: usize,
    pub failed: usize,
    pub latency_ms: u64,
    pub protected: bool,
    pub message: String,
}

impl CheckEngine {
    pub fn new(config: AppConfig) -> Self {
        Self {
            config,
            target_health: TargetHealth::new(),
            cancel: CancellationToken::new(),
            progress_tx: None,
            db: None,
        }
    }

    /// 带 DB + progress channel 的构造器（生产用）。
    pub fn with_db(config: AppConfig, db: Arc<AppDb>) -> Self {
        Self {
            config,
            target_health: TargetHealth::new(),
            cancel: CancellationToken::new(),
            progress_tx: None,
            db: Some(db),
        }
    }

    /// 带 progress channel 的构造器（测试用，db=None）。
    pub fn with_progress(config: AppConfig, tx: mpsc::Sender<ProgressEvent>) -> Self {
        Self {
            config,
            target_health: TargetHealth::new(),
            cancel: CancellationToken::new(),
            progress_tx: Some(tx),
            db: None,
        }
    }

    pub fn cancel(&self) {
        self.cancel.cancel();
    }

    /// 主入口：并发跑 N 个代理检测。
    pub async fn run(&mut self, proxies: Vec<ProxyKey>) -> Result<TaskStats, AppError> {
        let concurrency = self.config.checking.concurrency.max(1);
        let timeout_secs = self.config.checking.timeout_secs.max(1);
        let timeout = Duration::from_secs(timeout_secs);
        let target_url = self.config.checking.check_url.clone();

        let agent = reqwest::Client::builder()
            .timeout(timeout)
            .build()
            .map_err(|e| AppError::Check(format!("client: {e}")))?;

        let start = Instant::now();
        let total = proxies.len();
        let mut done = 0usize;
        let mut passed = 0usize;
        let mut failed = 0usize;
        let mut stats = TaskStats::default();

        // 构造 stream：每个 proxy 对应一个 future
        let mut stream = futures::stream::iter(proxies.into_iter().map(|p| {
            let a = agent.clone();
            let t = target_url.clone();
            let to = timeout;
            let canc = self.cancel.clone();
            async move {
                tokio::select! {
                    _ = canc.cancelled() => None,
                    r = run_single(&p, &a, &t, to) => Some((p, r)),
                }
            }
        }))
        .buffered(concurrency);

        while let Some(item) = stream.next().await {
            if self.cancel.is_cancelled() {
                break;
            }
            done += 1;

            let (proxy, result) = match item {
                Some(t) => t,
                None => {
                    stats.skipped += 1;
                    continue;
                }
            };

            let is_protected = self.target_health.should_protect();
            let ok = result.is_ok();
            let latency_ms = match &result {
                Ok(o) => {
                    passed += 1;
                    stats.observe_latency(o.latency_ms);
                    o.latency_ms
                }
                Err(_) => {
                    failed += 1;
                    self.target_health.record_result(false);
                    0
                }
            };
            self.target_health.record_result(ok);

            // ====== DB 写入钩子 ======
            if let Some(db) = self.db.as_ref() {
                // 1. 找 proxy_id
                let proto_str = match proxy.protocol {
                    ProtocolHint::Http => "http",
                    ProtocolHint::Https => "https",
                    ProtocolHint::Socks4 => "socks4",
                    ProtocolHint::Socks4a => "socks4a",
                    ProtocolHint::Socks5 => "socks5",
                };

                if let Ok(Some(proxy_id)) =
                    queries::find_proxy_id(db, &proxy.host, proxy.port, proto_str)
                {
                    // 2. 总是写 checks 表（历史记录永不丢）
                    let (score, detail) = match &result {
                        Ok(o) => (
                            0.75, // 一次通过给基础分
                            format!(
                                "latency={}ms exit_ip={:?}",
                                o.latency_ms, o.exit_ip
                            ),
                        ),
                        Err(e) => (0.0, e.to_string()),
                    };
                    let _ = queries::insert_check(
                        db,
                        proxy_id,
                        ok,
                        if ok { Some(latency_ms) } else { None },
                        score,
                        &detail,
                    );

                    // 3. 保护期间**跳过 proxies 更新**，避免波动放大
                    if !is_protected {
                        let delta = if ok { 0.05 } else { 0.0 };
                        let _ = queries::update_proxy_after_check(
                            db,
                            proxy_id,
                            ok,
                            if ok { Some(latency_ms) } else { None },
                            delta,
                        );
                    }
                } else {
                    tracing::debug!(
                        "proxy {}:{} not in DB, skipping check write",
                        proxy.host,
                        proxy.port
                    );
                }
            }
            // ====== /DB 写入钩子 ======

            // 推送进度事件
            if let Some(tx) = self.progress_tx.as_ref() {
                let ev = ProgressEvent {
                    done,
                    total,
                    passed,
                    failed,
                    latency_ms,
                    protected: is_protected,
                    message: format!("checked {}:{}", proxy.host, proxy.port),
                };
                let _ = tx.try_send(ev); // 不阻塞
            }
        }

        let elapsed = start.elapsed().as_secs_f64().max(0.001);
        stats.total = total;
        stats.throughput = done as f64 / elapsed;
        if done > 0 {
            stats.eta_secs = 0; // 全部做完了
        }

        Ok(stats)
    }
}

async fn run_single(
    proxy: &ProxyKey,
    agent: &reqwest::Client,
    target_url: &str,
    timeout: Duration,
) -> Result<CheckOk, CheckError> {
    // 幂等重试：临时网络抖动导致的 ConnectTimeout / Refused 再试一次。
    // 不重试 HttpStatus / DnsResolution（确定失败）/ IncompleteResponse（代理假死）。
    let max_attempts = 2u32;
    let mut last_err: Option<CheckError> = None;
    for attempt in 1..=max_attempts {
        let result = match proxy.protocol {
            ProtocolHint::Http | ProtocolHint::Https => {
                check_http(proxy, target_url, timeout, agent).await
            }
            ProtocolHint::Socks4 | ProtocolHint::Socks4a | ProtocolHint::Socks5 => {
                check_socks(proxy, target_url, timeout).await
            }
        };
        match result {
            Ok(ok) => return Ok(ok),
            Err(ref e) => {
                last_err = Some(e.clone());
                if attempt == max_attempts || !is_retryable(e) {
                    break;
                }
                // 短暂退避再试
                tokio::time::sleep(Duration::from_millis(100 * attempt as u64)).await;
            }
        }
    }
    Err(last_err.unwrap_or(CheckError::Unknown("no check attempt made".into())))
}

/// 判断该错误是否值得重试。
fn is_retryable(e: &CheckError) -> bool {
    matches!(
        e,
        CheckError::ConnectTimeout | CheckError::Refused | CheckError::Unknown(_)
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn task_stats_bucketize() {
        assert_eq!(TaskStats::bucketize(100), "0-200");
        assert_eq!(TaskStats::bucketize(300), "201-500");
        assert_eq!(TaskStats::bucketize(800), "501-1000");
        assert_eq!(TaskStats::bucketize(2000), "1001-3000");
        assert_eq!(TaskStats::bucketize(5000), "3000+");
    }

    #[test]
    fn task_stats_observe_accumulates() {
        let mut s = TaskStats::default();
        s.observe_latency(100);
        s.observe_latency(100);
        s.observe_latency(200);
        assert_eq!(s.latency_histogram["0-200"], 3);
    }

    #[tokio::test]
    async fn engine_runs_empty_input() {
        let cfg = AppConfig::default();
        let (tx, mut rx) = mpsc::channel::<ProgressEvent>(8);
        let mut engine = CheckEngine::with_progress(cfg, tx);
        let stats = engine.run(vec![]).await.unwrap();
        assert_eq!(stats.total, 0);
        assert_eq!(stats.passed, 0);
        // channel 关闭
        drop(rx);
    }

    #[tokio::test]
    async fn engine_cancel_works() {
        // 启动一个 "127.0.0.1:1" 这种必然会超时的代理
        let cfg = AppConfig::default();
        let (tx, _rx) = mpsc::channel::<ProgressEvent>(4);
        let mut engine = CheckEngine::with_progress(cfg, tx);

        let proxies = vec![
            ProxyKey::new_http("127.0.0.1", 1),
            ProxyKey::new_http("127.0.0.1", 2),
        ];

        engine.cancel(); // 立刻取消
        let stats = engine.run(proxies).await.unwrap();
        // cancelled() 优先命中 → 两个都被跳过或中断。核心：run() 不 panic 且 total 正确。
        assert_eq!(stats.total, 2);
    }
}
