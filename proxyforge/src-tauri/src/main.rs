//! ProxyForge 桌面端入口。
//!
//! 打开 SQLite → 运行 schema → 注册全局状态 → 启动调度器 → 启动 Tauri GUI。

use std::path::PathBuf;
use std::sync::Arc;

use proxyforge_lib::commands::{run_check, run_scrape, AppState};
use proxyforge_lib::config::AppConfig;
use proxyforge_lib::scheduler::cron::{build_default, CronSchedulerHandle};
use proxyforge_lib::store::{db::AppDb, migrations};
use tauri::Manager;

fn main() {
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| tracing_subscriber::EnvFilter::new("info")),
        )
        .init();

    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        .setup(|app| {
            // 1. 解析数据库路径
            let db_path: PathBuf = app
                .path()
                .app_data_dir()
                .map(|p| p.join("proxyforge.db"))
                .unwrap_or_else(|_| {
                    std::env::current_dir()
                        .unwrap_or_else(|_| PathBuf::from("."))
                        .join("proxyforge.db")
                });

            if let Some(parent) = db_path.parent() {
                let _ = std::fs::create_dir_all(parent);
            }

            tracing::info!("opening database at {}", db_path.display());

            let db = AppDb::open(db_path.to_string_lossy().as_ref())
                .expect("failed to open SQLite database");

            // 2. 初始化 schema
            migrations::run_schema(&db).expect("failed to run database schema");

            // 3. 构造全局状态并注入（先 clone db 给 scheduler，再 manage state）
            let db_for_sched = Arc::new(db);
            let state = AppState {
                db: db_for_sched.clone(),
                config: std::sync::Mutex::new(AppConfig::default()),
            };
            app.manage(state);

            // 4. 启动调度器（scrape + check + 自动触发器）
            let config_for_sched = AppConfig::default();
            let scheduler = tauri::async_runtime::block_on(async {
                init_scheduler(db_for_sched, config_for_sched).await
            });
            app.manage(scheduler);

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            // --- scrape ---
            proxyforge_lib::commands::start_scrape,
            // --- check ---
            proxyforge_lib::commands::start_check,
            // --- sources ---
            proxyforge_lib::commands::list_sources,
            proxyforge_lib::commands::upsert_source,
            proxyforge_lib::commands::toggle_source,
            proxyforge_lib::commands::delete_source,
            // --- proxies ---
            proxyforge_lib::commands::list_proxies,
            proxyforge_lib::commands::blacklist_proxy,
            proxyforge_lib::commands::retry_proxy,
            proxyforge_lib::commands::summary,
            // --- tasks ---
            proxyforge_lib::commands::list_tasks,
            proxyforge_lib::commands::get_task,
            proxyforge_lib::commands::cancel_task,
            // --- export ---
            proxyforge_lib::commands::export_proxies,
            // --- settings ---
            proxyforge_lib::commands::get_settings,
            proxyforge_lib::commands::save_settings,
            proxyforge_lib::commands::reset_settings,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

/// 初始化并启动 CronSchedulerHandle。
///
/// - 注册两个 cron job：scrape（周期性抓取）+ check（周期性验活）
/// - 自动触发器：每次 scrape 完成后立即触发一次 check
/// - 用 Arc<AppDb> 克隆让闭包可跨 'static 生命周期
async fn init_scheduler(
    db: Arc<AppDb>,
    app_config: AppConfig,
) -> CronSchedulerHandle {
    let sched_cfg = app_config.scheduler.clone();

    // ---- scrape 闭包 ----
    let db_scrape = db.clone();
    let cfg_scrape = app_config.clone();
    let on_scrape = move || {
        let db = db_scrape.clone();
        let cfg = cfg_scrape.clone();
        tokio::spawn(async move {
            if let Err(e) = run_scrape(db, cfg).await {
                tracing::error!("scheduled scrape failed: {e}");
            }
        });
    };

    // ---- check 闭包 ----
    let db_check = db.clone();
    let cfg_check = app_config.clone();
    let on_check = move || {
        let db = db_check.clone();
        let cfg = cfg_check.clone();
        tokio::spawn(async move {
            let threshold = cfg.checking.min_score;
            if let Err(e) = run_check(db, cfg, threshold, 0).await {
                tracing::error!("scheduled check failed: {e}");
            }
        });
    };

    match build_default(&sched_cfg, on_scrape, on_check).await {
        Ok(handle) => {
            if let Err(e) = handle.start().await {
                tracing::error!("scheduler start failed: {e}");
            } else {
                tracing::info!(
                    "scheduler started (scrape='{}', check='{}', auto-trigger={})",
                    sched_cfg.default_scrape_cron,
                    sched_cfg.default_check_cron,
                    sched_cfg.enabled,
                );
            }
            handle
        }
        Err(e) => {
            tracing::error!("scheduler build failed: {e}");
            // 返回一个空 handle，让应用不崩
            CronSchedulerHandle::new().await
        }
    }
}
