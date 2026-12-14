-- ProxyForge 数据库 Schema
-- 每次启动时通过 run_schema 以 execute_batch 方式运行，已建表安全跳过。

-- WAL 模式，读写互不阻塞；journal_mode 是持久化 PRAGMA。
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;

-- ============================================================
-- 代理源：外部采集源 URL
-- ============================================================
CREATE TABLE IF NOT EXISTS sources (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    url         TEXT    NOT NULL UNIQUE,
    kind        TEXT    NOT NULL DEFAULT 'text',   -- text | json | html | api
    enabled     INTEGER NOT NULL DEFAULT 1,
    last_fetch  TEXT,                              -- ISO8601
    last_status TEXT,                              -- ok | error | empty
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_sources_enabled ON sources(enabled);

-- ============================================================
-- 代理：主表
-- ============================================================
CREATE TABLE IF NOT EXISTS proxies (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    host        TEXT    NOT NULL,
    port        INTEGER NOT NULL,
    protocol    TEXT    NOT NULL DEFAULT 'http',   -- http | https | socks4 | socks5
    username    TEXT,
    password    TEXT,
    anon_level  TEXT    NOT NULL DEFAULT 'unknown', -- unknown | transparent | anonymous | elite
    country     TEXT,
    latency_ms  INTEGER,
    score       REAL    NOT NULL DEFAULT 0.0,
    last_check  TEXT,                              -- ISO8601
    last_alive  TEXT,                              -- ISO8601
    failures    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE(host, port, protocol)
);

CREATE INDEX IF NOT EXISTS idx_proxies_score    ON proxies(score);
CREATE INDEX IF NOT EXISTS idx_proxies_protocol  ON proxies(protocol);
CREATE INDEX IF NOT EXISTS idx_proxies_country   ON proxies(country);

-- ============================================================
-- 代理 <-> 源 关联（一个代理可来自多个源）
-- ============================================================
CREATE TABLE IF NOT EXISTS proxy_sources (
    proxy_id INTEGER NOT NULL REFERENCES proxies(id) ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    PRIMARY KEY(proxy_id, source_id)
);

CREATE INDEX IF NOT EXISTS idx_ps_source ON proxy_sources(source_id);

-- ============================================================
-- 单次检查记录
-- ============================================================
CREATE TABLE IF NOT EXISTS checks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    proxy_id   INTEGER NOT NULL REFERENCES proxies(id) ON DELETE CASCADE,
    ok         INTEGER NOT NULL,
    latency_ms INTEGER,
    score      REAL NOT NULL DEFAULT 0.0,
    detail     TEXT,           -- JSON 或简要错误信息
    checked_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_checks_proxy ON checks(proxy_id);
CREATE INDEX IF NOT EXISTS idx_checks_time   ON checks(checked_at);

-- ============================================================
-- 调度任务
-- ============================================================
CREATE TABLE IF NOT EXISTS tasks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT    NOT NULL UNIQUE,
    kind         TEXT    NOT NULL,   -- scrape | check | export
    cron         TEXT    NOT NULL,
    enabled      INTEGER NOT NULL DEFAULT 1,
    last_run     TEXT,
    next_run     TEXT,
    last_status  TEXT,
    config_json  TEXT,               -- 自定义参数
    created_at   TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at   TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_tasks_enabled ON tasks(enabled);
CREATE INDEX IF NOT EXISTS idx_tasks_kind    ON tasks(kind);

-- ============================================================
-- 设置（键值对）
-- ============================================================
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
