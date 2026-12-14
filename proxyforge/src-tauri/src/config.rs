//! 应用全局配置。
//!
//! 所有字段提供默认值，便于后续序列化 / 反序列化。

use serde::{Deserialize, Serialize};

/// 代理连通性检查相关配置。
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CheckingConfig {
    /// 单次检查请求超时（秒）。
    pub timeout_secs: u64,
    /// 最大并发检查数。
    pub concurrency: usize,
    /// 匿名性检测目标 URL。
    pub anonymity_url: String,
    /// 连通性测试目标 URL（返回当前 IP）。
    pub check_url: String,
    /// 判定为可用的最小响应分数（0.0 – 1.0）。
    pub min_score: f32,
}

impl Default for CheckingConfig {
    fn default() -> Self {
        Self {
            timeout_secs: 10,
            concurrency: 64,
            anonymity_url: "https://httpbin.org/ip".into(),
            check_url: "https://ipv4.icanhazip.com".into(),
            min_score: 0.7,
        }
    }
}

/// 代理源抓取相关配置。
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ScrapingConfig {
    /// 最大并发源抓取数。
    pub concurrency: usize,
    /// 单个源抓取超时（秒）。
    pub timeout_secs: u64,
    /// 默认 UA。
    pub user_agent: String,
    /// 重试次数。
    pub retries: u32,
}

impl Default for ScrapingConfig {
    fn default() -> Self {
        Self {
            concurrency: 16,
            timeout_secs: 15,
            user_agent: "ProxyForge/1.0".into(),
            retries: 2,
        }
    }
}

/// 后台调度器配置。
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SchedulerConfig {
    /// 默认抓取周期 cron 表达式（6h）。
    pub default_scrape_cron: String,
    /// 默认检查周期 cron 表达式（1h）。
    pub default_check_cron: String,
    /// 是否启用调度器。
    pub enabled: bool,
}

impl Default for SchedulerConfig {
    fn default() -> Self {
        Self {
            // tokio-cron-scheduler 0.10 使用 cron crate，需要 6 段式 (sec min hr dom mon dow)
            default_scrape_cron: "0 0 */6 * * *".into(),
            default_check_cron: "0 0 * * * *".into(),
            enabled: true,
        }
    }
}

/// 安全配置。
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SecurityConfig {
    /// 是否自动屏蔽私网 IP。
    pub block_private_ips: bool,
    /// 是否在日志中遮罩凭据。
    pub mask_credentials_in_logs: bool,
    /// 是否启用沙箱化源（暂存）。
    pub sandbox_sources: bool,
}

impl Default for SecurityConfig {
    fn default() -> Self {
        Self {
            block_private_ips: true,
            mask_credentials_in_logs: true,
            sandbox_sources: false,
        }
    }
}

/// GUI 相关配置。
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GuiConfig {
    /// 启动时是否自动开始抓取。
    pub auto_scrape_on_start: bool,
    /// 日志面板保留的最大行数。
    pub max_log_lines: usize,
    /// 主题（"light" / "dark" / "system"）。
    pub theme: String,
    /// 代理导出默认目录（相对路径或绝对路径）。
    pub export_dir: String,
}

impl Default for GuiConfig {
    fn default() -> Self {
        Self {
            auto_scrape_on_start: false,
            max_log_lines: 2000,
            theme: "dark".into(),
            export_dir: "exports".into(),
        }
    }
}

/// 应用总配置。
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AppConfig {
    pub checking: CheckingConfig,
    pub scraping: ScrapingConfig,
    pub scheduler: SchedulerConfig,
    pub security: SecurityConfig,
    pub gui: GuiConfig,
}

impl Default for AppConfig {
    fn default() -> Self {
        Self {
            checking: CheckingConfig::default(),
            scraping: ScrapingConfig::default(),
            scheduler: SchedulerConfig::default(),
            security: SecurityConfig::default(),
            gui: GuiConfig::default(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn defaults_are_reasonable() {
        let cfg = AppConfig::default();
        assert!(cfg.checking.timeout_secs > 0);
        assert!(cfg.checking.concurrency > 0);
        assert!(!cfg.scraping.user_agent.is_empty());
        assert!(cfg.scheduler.enabled);
        assert!(cfg.security.block_private_ips);
        assert!(cfg.gui.max_log_lines > 100);
    }

    #[test]
    fn roundtrip_json() {
        let cfg = AppConfig::default();
        let s = serde_json::to_string(&cfg).unwrap();
        let back: AppConfig = serde_json::from_str(&s).unwrap();
        assert_eq!(back.checking.timeout_secs, cfg.checking.timeout_secs);
    }
}
