# ProxyForge · 设计文档 v1.0

> 日期：2026-12-13
> 状态：待用户审阅
> 版本号规则：每次发布递增 patch（1.0.0 → 1.0.1）

---

## 一、项目定位与目标

**ProxyForge** 是一个带可视化 GUI 的桌面应用，用于从公开互联网上采集 HTTP / HTTPS / SOCKS4 / SOCKS4a / SOCKS5 代理，经过多源去重、真实网页验活、连续复测和历史评分后，输出可直接用于爬虫的代理池。

**两个核心指标**：

| 指标 | 定义 | 衡量方式 |
|------|------|----------|
| 爬取最多代理 | 从精选多源（含 GitHub 每日更新列表）中解析出的唯一候选数量 | 去重后的 `candidates` 行数 |
| 验证最准确 | 代理能完整访问目标网页且退出 IP 匹配的比例 | `checks` 表中 pass / (pass + fail)，去除目标故障时段 |

**不做的事**：不代理流量转发、不做订阅格式转换作为第一优先级、不执行 GitHub 仓库中的任意代码。

---

## 二、技术栈

| 层 | 选型 | 版本 | 备注 |
|----|------|------|------|
| 后端 | Rust | ≥ 1.80 | Tokio 异步运行时 |
| 桌面框架 | Tauri | 2.x | Windows 用系统 WebView2 |
| 前端 | Vue 3 + Vite + TypeScript | — | 组件式、方便渐进增强 |
| 状态管理 | Pinia | — | 前端侧会话状态 |
| UI 样式 | Tailwind CSS 3 | — | 轻朗现代风格（已确认） |
| 图标 | Lucide | — | SVG |
| 数据库 | SQLite | latest | 通过 rusqlite，启用 WAL |
| HTTP 客户端 | reqwest（带 socks feature） | 0.13.x | 已验证 socks:// 可用 |
| SOCKS 协议客户端 | fast-socks5 | latest | 已验证支持 SOCKS4 / 4a / 5 三种 |
| 异步调度 | tokio + tokio-cron-scheduler | latest | 定时任务与事件循环 |
| 日志 | tracing + tracing-subscriber | latest | UI 侧通过 Tauri event 转发 |
| 测试框架 | Rust 默认 test + rstest | — | 集成测试用本地 mock 代理 |
| 打包 | Tauri 内置 bundler | — | NSIS / MSI |
| Windows 7 兼容 | 分发 **Fixed Version** WebView2 Runtime 安装包 | 微软官方固定版本（Evergreen Bootstrapper 不支持 Win7） | Win7 原生不含 WebView2；打包时附带独立安装器 |

> **构建环境前置**（首次运行 `cargo tauri dev` 前必须装好）：Microsoft C++ Build Tools（Desktop development with C++）+ Rust via rustup。
> Windows 10 1803+ 自带 WebView2，不用额外装。

---

## 三、项目目录结构

```
proxyforge/
├── Cargo.toml                  # Rust workspace root（可选：单 crate）
├── package.json                 # 前端根（Tauri 会生成）
├── tauri.conf.json             # Tauri 2 配置
├── src-tauri/
│   ├── Cargo.toml
│   ├── build.rs
│   ├── icons/                   # 打包图标（ico/png）
│   ├── src/
│   │   ├── main.rs              # tokio::main + tauri::Builder
│   │   ├── commands/            # ← Tauri 命令 → 后端调度
│   │   │   ├── mod.rs
│   │   │   ├── scrape.rs        # 触发采集
│   │   │   ├── check.rs         # 触发检测
│   │   │   ├── sources.rs       # 来源 CRUD
│   │   │   ├── proxies.rs       # 代理查询/筛选
│   │   │   ├── tasks.rs         # 任务列表和控制
│   │   │   ├── export.rs        # 导出
│   │   │   └── settings.rs      # 设置读写
│   │   ├── config.rs            # 配置结构体 + TOML 序列化
│   │   ├── error.rs             # 统一错误类型（thiserror）
│   │   ├── events.rs            # Tauri 事件常量
│   │   ├── sources/             # 来源定义与抓取
│   │   │   ├── mod.rs
│   │   │   ├── builtin.rs       # 内置精选来源列表
│   │   │   ├── fetcher.rs       # 异步抓取 + 重试 + 超时
│   │   │   └── manager.rs       # 启停、降权、自动恢复
│   │   ├── parser/
│   │   │   ├── mod.rs
│   │   │   ├── regex.rs         # 代理字符串正则提取
│   │   │   ├── cidr.rs          # CIDR 展开
│   │   │   └── dedupe.rs        # 跨源去重
│   │   ├── checker/
│   │   │   ├── mod.rs
│   │   │   ├── engine.rs        # 并发检测调度
│   │   │   ├── http.rs          # HTTP/HTTPS 走 reqwest
│   │   │   ├── socks.rs         # SOCKS4/4a/5 走 fast-socks5
│   │   │   ├── exit_ip.rs       # 解析检测目标返回的出口 IP
│   │   │   └── health.rs        # 检测目标健康度 + 故障保护
│   │   ├── scheduler/
│   │   │   ├── mod.rs
│   │   │   ├── cron.rs          # 定时采集 / 复测
│   │   │   ├── state.rs         # 运行状态机（Idle/Scraping/Checking/Scheduled）
│   │   │   └── retry.rs         # 失败退避与复测队列
│   │   ├── store/
│   │   │   ├── mod.rs
│   │   │   ├── db.rs            # SQLite 连接池 + WAL
│   │   │   ├── schema.sql       # CREATE TABLE 语句
│   │   │   ├── queries.rs       # 纯查询/写入函数
│   │   │   └── migrations.rs    # 版本化迁移
│   │   ├── export/
│   │   │   ├── mod.rs
│   │   │   ├── txt.rs
│   │   │   ├── csv.rs
│   │   │   ├── json.rs
│   │   │   └── clash.rs
│   │   ├── security.rs          # 私网/回环过滤、凭据脱敏
│   │   └── version.rs           # 版本号常量
│   └── capabilities/             # Tauri 2 权限
├── src/                          # 前端
│   ├── App.vue
│   ├── main.ts
│   ├── router.ts
│   ├── stores/                   # Pinia：overview, proxies, sources, tasks, settings, export
│   ├── views/                    # 6 个页面（对应 GUI 线框图）
│   │   ├── OverviewView.vue
│   │   ├── ProxiesView.vue
│   │   ├── SourcesView.vue
│   │   ├── TasksView.vue
│   │   ├── ExportView.vue
│   │   └── SettingsView.vue
│   ├── components/               # 可复用组件（StatCard, ProxyTable, TaskCard…）
│   ├── composables/              # useTauriEvent, useProxyFilter…
│   ├── styles/
│   └── types/                    # TypeScript 类型定义
├── docs/
│   └── superpowers/specs/
│       └── 2026-12-13-proxyforge-design.md   # 本文件
├── .gitignore
└── README.md
```

---

## 四、后端模块职责边界

| 模块 | 负责 | 不负责 |
|------|------|--------|
| `commands/*` | Tauri IPC 入口，参数校验 + 调用下层 + 返回结果 | 业务逻辑 |
| `sources/*` | 内置来源列表 + 异步 HTTP 抓取 + 状态管理 | 代理解析 |
| `parser/*` | 从文本/HTML/JSON 中提取代理 + CIDR 展开 + 跨源去重 | 抓取 |
| `checker/*` | 并发检测引擎 + 协议特定客户端 + 完整响应校验 + 健康保护 | 调度时机 |
| `scheduler/*` | 定时触发 + 状态机 + 失败退避 + 复测队列 | 实际抓取/检测 |
| `store/*` | SQLite 所有读写，暴露纯函数 API | 业务判断 |
| `export/*` | 从 store 取数据 → 格式化 → 写文件/剪贴板 | 筛选逻辑（调用方传条件） |
| `security.rs` | 统一过滤私网/回环/组播地址；日志脱敏 | — |
| `config.rs` | TOML 读写、默认值填充、运行时热更新 | — |

**模块依赖方向**（单向，不循环）：

```
commands → { sources, checker, scheduler, store, export } → store
                        ↑               ↑
                     parser         security
```

---

## 五、核心数据模型（Rust struct）

```rust
// 唯一标识：ip:port 规范化字符串，例如 "45.12.34.56:8080"
#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub struct ProxyKey {
    pub host: String,       // IP 或域名
    pub port: u16,
    pub protocol: Protocol, // http / https / socks4 / socks4a / socks5
}

pub enum Protocol { Http, Https, Socks4, Socks4a, Socks5 }

#[derive(Debug, Clone)]
pub struct Proxy {
    pub key: ProxyKey,
    pub username: Option<String>,
    pub password: Option<String>,
    pub sources: Vec<String>,      // 发现过它的来源名
    pub first_seen_at: DateTime<Utc>,
    pub last_seen_at: DateTime<Utc>,
    pub last_checked_at: Option<DateTime<Utc>>,
    pub last_result: CheckResult,
    pub latency_ms: Option<u32>,
    pub exit_ip: Option<String>,
    pub country: Option<String>,
    pub asn: Option<String>,
    pub reliability: f32,          // 0.0 - 1.0 历史通过率加权
    pub status: ProxyStatus,       // Available / Retesting / Dead / Blacklisted
}

pub enum CheckResult { Pass { latency_ms: u32, exit_ip: Option<String> }, Fail(CheckError), Skipped }
pub enum CheckError { ConnectTimeout, TlsHandshake, SocksHandshake, HttpStatus(u16), IncompleteResponse, TargetUnreachable(String), DnsResolution }
pub enum ProxyStatus { Available, Retesting, Dead, Blacklisted }

#[derive(Debug, Clone)]
pub struct Source {
    pub name: String,
    pub url: String,
    pub protocol_hint: Option<Protocol>, // Some 时覆盖自动检测
    pub enabled: bool,
    pub priority: u8,                   // 数字小 = 优先抓取
    pub created_at: DateTime<Utc>,
    pub last_fetch_at: Option<DateTime<Utc>>,
    pub last_fetch_status: Option<FetchStatus>,
    pub consecutive_failures: u32,      // 触发降权
    pub backoff_until: Option<DateTime<Utc>>,
}

#[derive(Debug, Clone)]
pub struct CheckTask {
    pub id: String,               // ULID 或 UUID
    pub kind: TaskKind,           // OneShot / Schedule / Retest
    pub state: TaskState,         // Queued / Running / Paused / Done / Failed / Cancelled
    pub started_at: Option<DateTime<Utc>>,
    pub finished_at: Option<DateTime<Utc>>,
    pub total: u64, pub passed: u64, pub failed: u64,
    pub stats: TaskStats,         // 协议分组计数、吞吐、ETA
}
```

---

## 六、SQLite Schema

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS sources (
    name TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    protocol_hint TEXT,              -- NULL = 自动检测
    enabled INTEGER NOT NULL DEFAULT 1,
    priority INTEGER NOT NULL DEFAULT 50,
    created_at TEXT NOT NULL,
    last_fetch_at TEXT,
    last_fetch_status TEXT,          -- ok / 404 / 5xx / timeout / empty / parse-error
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    backoff_until TEXT
);

CREATE TABLE IF NOT EXISTS proxies (
    key TEXT PRIMARY KEY,            -- "protocol://host:port"
    protocol TEXT NOT NULL,
    host TEXT NOT NULL,
    port INTEGER NOT NULL,
    username TEXT,
    password TEXT,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    last_checked_at TEXT,
    last_result TEXT NOT NULL,       -- pass / fail / skipped
    last_error TEXT,
    latency_ms INTEGER,
    exit_ip TEXT,
    country TEXT,
    asn TEXT,
    reliability REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL DEFAULT 'retesting',
    blacklisted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_proxies_status ON proxies(status);
CREATE INDEX IF NOT EXISTS idx_proxies_protocol ON proxies(protocol);
CREATE INDEX IF NOT EXISTS idx_proxies_reliability ON proxies(reliability);

CREATE TABLE IF NOT EXISTS proxy_sources (
    proxy_key TEXT NOT NULL,
    source_name TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    PRIMARY KEY (proxy_key, source_name)
);

CREATE TABLE IF NOT EXISTS checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    proxy_key TEXT NOT NULL,
    task_id TEXT NOT NULL,
    checked_at TEXT NOT NULL,
    result TEXT NOT NULL,
    latency_ms INTEGER,
    error TEXT,
    exit_ip TEXT,
    FOREIGN KEY (proxy_key) REFERENCES proxies(key),
    FOREIGN KEY (task_id) REFERENCES tasks(id)
);
CREATE INDEX IF NOT EXISTS idx_checks_proxy ON checks(proxy_key);
CREATE INDEX IF NOT EXISTS idx_checks_task ON checks(task_id);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    state TEXT NOT NULL,
    target_url TEXT NOT NULL,
    concurrency INTEGER NOT NULL,
    total INTEGER NOT NULL DEFAULT 0,
    passed INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
```

---

## 七、采集流程

### 7.1 内置精选来源（启动时写入 DB，用户可启停）

参考调研中确认的持续更新项目（2026-12-13 仍活跃）：

**HTTP / HTTPS 组**：proxifly/free-proxy-list, TheSpeedX/PROXY-List, monosans/proxy-list, proxyscrape.com 归档, geonode.com
**SOCKS4 组**：hookzof/socks5_list（从 SOCKS5 独立出 socks4 分支）、monosans 配置中列出的 socks4 来源
**SOCKS5 组**：monosans/proxy-list 的 socks5 分支、proxifly/free-proxy-list socks5、free-proxy-list.net socks5

> 来源清单作为常量数组写在 `sources/builtin.rs`，每版本更新时同步刷新。

### 7.2 抓取 → 解析 → 去重

```
fetcher 并行拉取所有 enabled 来源（每个独立超时 + 重试 2 次）
  ↓
parser/regex 对原始文本做宽松匹配（参考 monosans 已验证的正则族）
  ↓
支持格式：
  1) host:port
  2) scheme://host:port
  3) user:pass@host:port
  4) CIDR:port（/16 到 /32，展开）
  5) 从 HTML table、JSON 数组中递归提取
  ↓
security::is_private_ip 过滤回环 / 私网 / 组播
  ↓
dedupe：对每个 key 取 HashSet，跨源保留 source_name 列表
  ↓
store.proxies UPSERT，proxy_sources INSERT
```

### 7.3 来源降权机制

`consecutive_failures` 累计：
- 3 次 → 降权：`backoff_until` = 24 小时后，抓取频率降为每天 1 次
- 5 次 → 自动禁用 + 事件通知 GUI
- 连续 3 次成功 → 清零，恢复正常频率

---

## 八、验活引擎（核心，决定"验证最准确"）

### 8.1 统一检测算法（所有协议走同一套状态机）

```
对每个 ProxyKey，并发度 = concurrency（默认 512）：

  1) 建立到代理的连接（协议特定）
  2) 目标 URL 发起完整请求（HEAD 不够，GET 必须完整读完 body）
  3) 校验：
       a) HTTP 状态码 2xx / 3xx 算通过
       b) 目标 URL 是 ipv4.icanhazip.com / httpbin.org/ip 这类 → 额外解析 exit_ip
       c) 总耗时 < timeout（含连接）
  4) 记录 latency_ms / exit_ip / error
  5) 更新 store：proxies.last_result + checks INSERT

"完整读完 body" 是关键区别——连接建立就丢弃的半活代理会被识别为 Fail(IncompleteResponse)
```

### 8.2 协议特定连接方式

| 协议 | 客户端 | 连接流程 |
|------|--------|----------|
| HTTP | reqwest | 直接 `Proxy::http("http://host:port")` + `.build()`，TLS 自动 CONNECT |
| HTTPS | reqwest | 同上，证书严格校验（默认 `rustls`） |
| SOCKS4a | fast-socks5 | SOCKS4a 握手（4 字节用户 ID + 域名解析由代理完成） → 建立 TCP 隧道 → 向上走 HTTP/HTTPS 请求 |
| SOCKS5 | fast-socks5 | SOCKS5 握手（无认证 + IP/域名寻址） → 隧道 → HTTP/HTTPS |

> fast-socks5 已验证支持 SOCKS4 / SOCKS4a / SOCKS5 三种，无需额外引入 tokio-socks。
> reqwest socks feature 仅支持 socks5://，因此 SOCKS4/4a/5 统一走 fast-socks5 + 手动隧道。

### 8.3 健康保护（避免批量误判）

`checker/health.rs` 维护检测目标的最近 10 次响应：
- 连续 5 次 5xx 或超时 → 标记 `TargetUnreachable`，触发 **目标故障保护**
- 保护期间：正在执行的检测任务**仍写入 checks 表**（记录真实发生的检测结果），但**不更新 proxies 表的任何字段**——包括 `last_result`、`last_checked_at`、`latency_ms`、`reliability`、`status`；这样目标故障不会批量拉低代理评分或把正常代理误置为 Retesting
- 保护结束条件：3 次正常响应 → 恢复正常判死逻辑；结束后可手动触发"保护期复测"让代理重新获得准数据

### 8.4 评分计算（reliability）

```
score = Σ (通过次数_i * 0.7^(now - t_i).days/30)  /  Σ (总检测次数_i * 0.7^(now - t_i).days/30)
```
近 30 天内通过比例，远距 30 天的检测权重衰减为 0.7^age。

---

## 九、调度器状态机

```
Idle ──[采集触发]──→ Scraping
                     │
                采集完成 / 失败
                     ↓
                  Checking ←──── 复测队列持续补充
                     │
               达到并发上限时
                     ↓
                  Paused（保留状态）
                     │
                用户 Resume / 定时恢复
                     ↓
                  Checking

任意状态 ──[Stop]──→ Idle（当前批次不写入 DB，保留已完成的 checks）
```

**定时任务**（首次进入 Running 后启动 cron）：
- `cron.schedule("*/30 * * * *")` → Scraping（每 30 分钟采集 + 首轮验证）
- `cron.schedule("0 3 * * *")` → 全量复测（凌晨 3 点，低峰）
- `cron.schedule("0 0 * * *")` → 清理过期 checks（> 30 天）

---

## 十、Tauri 命令 → 后端绑定（部分列表）

```rust
// commands/scrape.rs
#[tauri::command]
pub async fn start_scrape(state: State<'_, AppState>) -> Result<TaskId, Error>;

// commands/check.rs
#[tauri::command]
pub async fn start_check(state: State<'_, AppState>, target_url: String, concurrency: u16) -> Result<TaskId, Error>;

#[tauri::command]
pub async fn retry_proxy(state: State<'_, AppState>, proxy_key: String) -> Result<(), Error>;

// commands/sources.rs
#[tauri::command]
pub async fn list_sources(state: State<'_, AppState>) -> Result<Vec<Source>, Error>;
#[tauri::command]
pub async fn upsert_source(state: State<'_, AppState>, source: SourceInput) -> Result<(), Error>;
#[tauri::command]
pub async fn toggle_source(state: State<'_, AppState>, name: String, enabled: bool) -> Result<(), Error>;

// commands/proxies.rs
#[tauri::command]
pub async fn list_proxies(state: State<'_, AppState>, filter: ProxyFilter) -> Result<Vec<Proxy>, Error>;
#[tauri::command]
pub async fn blacklist_proxy(state: State<'_, AppState>, proxy_key: String, reason: String) -> Result<(), Error>;

// 实时事件（Tauri event，前端通过 listen 订阅）：
// Event::Progress  → 每个任务的进度/吞吐/ETA
// Event::Log       → 分级日志行（INFO / WARN / OK / ERR）
// Event::Alert     → 目标故障保护、来源降权等告警
// Event::Stats     → 总览页定时推：候选数/可用数/中位延迟/准确率
```

---

## 十一、前端页面 ↔ 数据绑定

| 页面 | Pinia Store | 后端来源 | 刷新策略 |
|------|------------|----------|----------|
| 总览 | overviewStore | Event::Stats（推送）+ 初始一次 | 事件驱动 |
| 代理列表 | proxiesStore | list_proxies(filter) | 筛选变更触发 |
| 代理详情抽屉 | proxiesStore.selected | checks WHERE proxy_key | 选中即拉 |
| 采集来源 | sourcesStore | list_sources + 操作命令 | 启停后刷新 |
| 检测任务 | tasksStore | Event::Progress + list_tasks | 事件驱动 + 5s 轮询兜底 |
| 导出 | exportStore | list_proxies(filter) + export 命令 | 用户操作 |
| 设置 | settingsStore | 启动加载 + save_settings | 保存即落盘 |

---

## 十二、错误处理策略

| 场景 | 处理方式 |
|------|----------|
| 来源抓取失败 | fetcher 内部重试 2 次；存储为 `last_fetch_status`；consecutive_failures++；不阻塞其他来源 |
| 单个代理检测失败 | 不影响同批次其他代理；写入 checks；`proxies.status` 置 Retesting 并加入复测队列 |
| 检测目标故障 | 健康保护机制（§8.3）；不批量判死代理；UI 弹出 Alert |
| 私网/回环地址 | security.rs 统一拦截；日志脱敏 `****`；不入 DB |
| SQLite 写入异常 | 记录 tracing::error；跳过单条；不 panic |
| 凭据出现在日志 | 所有 log! / tracing::info! 通过 sanitize() 预处理 |
| Tauri 命令 panic | 外层 `std::panic::catch_unwind`；返回 `Error::Internal(String)` 给前端 |

---

## 十三、版本号与发布流程

版本号格式 `MAJOR.MINOR.PATCH`，每次正式发布递增 PATCH（1.0.0 → 1.0.1 → …）。

**发布前 Checklist**：
1. `cargo fmt --all` + `cargo clippy --all-targets -- -D warnings` 通过
2. `cargo test --workspace` 全绿
3. 前端 `npm run build` 无错误、无 TypeScript 类型错误
4. 集成测试：启动 → 采集 → 检测 → 导出 完整链路跑通
5. Windows 10 上打包 NSIS 安装包 + 便携 ZIP
6. Windows 7 上安装包携带 Evergreen Bootstrapper，自动安装 WebView2 Runtime
7. CHANGELOG.md 本次改动说明
8. 归档：源码 + EXE + CHANGELOG + 测试报告

---

## 十四、测试矩阵

| 类别 | 用例 | 覆盖模块 |
|------|------|----------|
| 单元 | 正则解析 20 条典型代理字符串 + 5 条 CIDR 展开 | parser/regex, parser/cidr |
| 单元 | security.rs：IP 分类 12 条（公网/私网/回环/组播/链路本地/6to4/Teredo） | security |
| 单元 | 评分计算：10 天内通过 5 次 vs 5 天前通过 5 次 → 前者权重更高 | checker/engine |
| 单元 | 来源降权：3 次失败 → backoff 生效；3 次成功 → 清零 | sources/manager |
| 集成 | 本地启动 mock HTTP/SOCKS5 代理 → 走完整检测链路 → checks 写入正确 | checker/http, checker/socks, store |
| 集成 | 目标故障：mock 检测目标 5xx → 保护触发 → proxies 不误判 | checker/health |
| 集成 | 导出 4 种格式内容正确 | export/* |
| E2E | Tauri 应用启动 → 触发采集 → 触发检测 → 看到 UI 进度 → 导出文件 | 全模块 + GUI |

---

## 十五、安全与合规

1. **绝不执行 GitHub 仓库代码**：内置来源仅为 `.txt` / `.json` / 列表 URL，不 clone、不 `cargo run`、不 npm install 第三方。
2. **凭据不持久明文**：存储时可选对 `password` 字段 AES-GCM 加密，密钥从本地 OS credential 存储读（Windows Credential Manager）。第一版可选：存明文 + 日志脱敏。
3. **API 监听默认 127.0.0.1**：设置里改成 `0.0.0.0` 时弹确认，提示安全风险。
4. **不绕过付费服务**：所有检测目标走公开免费 IP 接口（icanhazip / httpbin / ifconfig.me 等），不访问用户未授权的站点。
5. **日志不记录代理凭据**：`security::sanitize` 替换 `user:pass@` 为 `****:****@`。

---

## 十六、参考与借鉴点（来自 GitHub 调研）

| 项目 | Stars | 借鉴点 |
|------|-------|--------|
| monosans/proxy-scraper-checker | 1,384 | 宽松文本解析、完整响应校验、并发检测、MaxMind 离线地理库、Rust async |
| iw4p/proxy-scraper | 594 | 来源列表组织方式、Python 原型的正则族 |
| zu1k/proxypool | 4,038 | 定时采集 + 代理池服务思路 |
| proxifly/free-proxy-list | 7,206 | 分钟级更新的高覆盖候选源 |
| monosans/proxy-list | 1,605 | 持续更新的 MIT 许可列表，直接作为候选来源 |

> 所有借鉴均为算法与接口设计层面，不直接复制代码；内置来源 URL 遵循各项目各自的开源许可（MIT / GPL-3.0 等）。

---

## 十七、开发阶段划分

| 阶段 | 产出 | 交付标志 |
|------|------|----------|
| Phase 0 · 环境搭建 | Rust / Tauri / VS Build Tools / cargo-tauri 装好 | `cargo tauri dev` 能跑空壳窗口 |
| Phase 1 · 采集 + 解析 + 去重 | sources, parser 模块 | 对 20+ 来源能抓到并输出 candidates 计数 |
| Phase 2 · 验活引擎 | checker 全协议支持 + 健康保护 | mock 代理上 Run → checks 表正确 |
| Phase 3 · SQLite + 调度 | store + scheduler | 30 分钟 cron 自动跑通 |
| Phase 4 · 导出 + 安全 | export + security | 4 种格式导出、私网拦截 |
| Phase 5 · Tauri GUI | 前端 6 页 + IPC 绑定 | GUI 操作 → 后端响应闭环 |
| Phase 6 · 重构 / 测试 / 打包 | 完整测试矩阵 + NSIS / ZIP | Win10 + Win7 打包通过 |

---

> **设计到此结束。** 下一步：用户审阅确认 → 进入 writing-plans 输出分阶段实施计划。
