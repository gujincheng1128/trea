// ======================================================================
// 共享类型定义 —— 前后端契约
// ======================================================================

/** 协议类型 */
export type Protocol = "http" | "https" | "socks4" | "socks4a" | "socks5";

/** 代理匿名度 */
export type AnonymityLevel = "transparent" | "anonymous" | "elite";

/** 代理行（用于列表展示） */
export interface ProxyRow {
  id: number;
  key: string;          // host:port 唯一键
  host: string;
  port: number;
  protocol: Protocol;
  anonymity?: AnonymityLevel;
  latency: number | null;   // ms
  score: number;            // 0.0 - 1.0
  status: "available" | "slow" | "dead" | "unknown";
  source: string;
  country?: string;
  exitIp?: string;
  username?: string | null;
  password?: string | null;
  lastCheckedAt?: string | null;
  history30d?: LatencyPoint[];
}

/** 30 天历史点 */
export interface LatencyPoint {
  day: string;       // YYYY-MM-DD
  latencyMs: number | null;
  alive: boolean;
}

/** 代理筛选条件 */
export interface ProxyFilter {
  search?: string;
  protocols?: Protocol[];
  status?: ProxyRow["status"][];
  minScore?: number;
  maxLatency?: number;
  countries?: string[];
  source?: string;
}

/** 检测结果（单次） */
export interface CheckResult {
  proxyKey: string;
  ok: boolean;
  latencyMs?: number;
  score?: number;
  error?: string;
  exitIp?: string;
  anonymity?: AnonymityLevel;
}

// ----------------------------------------------------------------------
// Source
// ----------------------------------------------------------------------

export type SourceStatus = "ok" | "degraded" | "disabled" | "error";

export interface SourceRow {
  id: number;
  name: string;
  url: string;
  kind: "text" | "json" | "html-table" | "api";
  status: SourceStatus;
  enabled: boolean;
  enabledAt?: string;
  lastFetchedAt?: string | null;
  lastFetchCount?: number;
  errorMessage?: string | null;
}

// ----------------------------------------------------------------------
// Task
// ----------------------------------------------------------------------

export type TaskStatus = "running" | "paused" | "scheduled" | "done" | "error" | "cancelled";

export interface TaskRow {
  id: string;
  kind: "scrape" | "check" | "export" | "cleanup";
  status: TaskStatus;
  target?: string;
  startedAt?: string;
  finishedAt?: string;
  totalItems: number;
  processedItems: number;
  successCount: number;
  failCount: number;
  throughputPerSec?: number;
  etaSeconds?: number;
  logs?: LogEntry[];
}

export interface LogEntry {
  ts: string;
  level: "INFO" | "WARN" | "OK" | "ERR" | "DEBUG";
  message: string;
}

// ----------------------------------------------------------------------
// AppConfig（与后端 Rust 结构体镜像）
// ----------------------------------------------------------------------

export interface AppConfig {
  checking: {
    timeoutSecs: number;
    concurrency: number;
    anonymityUrl: string;
    checkUrl: string;
    minScore: number;
  };
  scraping: {
    concurrency: number;
    timeoutSecs: number;
    userAgent: string;
    retries: number;
  };
  scheduler: {
    defaultScrapeCron: string;
    defaultCheckCron: string;
    enabled: boolean;
  };
  security: {
    blockPrivateIps: boolean;
    maskCredentialsInLogs: boolean;
    sandboxSources: boolean;
  };
  gui: {
    autoScrapeOnStart: boolean;
    maxLogLines: number;
    theme: "light" | "dark" | "system";
    exportDir: string;
  };
}

export const DEFAULT_CONFIG: AppConfig = {
  checking: {
    timeoutSecs: 10,
    concurrency: 64,
    anonymityUrl: "https://httpbin.org/ip",
    checkUrl: "https://ipv4.icanhazip.com",
    minScore: 0.7,
  },
  scraping: {
    concurrency: 16,
    timeoutSecs: 15,
    userAgent: "ProxyForge/1.0",
    retries: 2,
  },
  scheduler: {
    defaultScrapeCron: "0 */6 * * *",
    defaultCheckCron: "0 * * * *",
    enabled: true,
  },
  security: {
    blockPrivateIps: true,
    maskCredentialsInLogs: true,
    sandboxSources: false,
  },
  gui: {
    autoScrapeOnStart: false,
    maxLogLines: 2000,
    theme: "dark",
    exportDir: "exports",
  },
};

// ----------------------------------------------------------------------
// Overview 统计快照
// ----------------------------------------------------------------------

export interface OverviewStats {
  total: number;
  available: number;
  medianLatency: number;
  accuracy: number;     // 0.0 - 1.0
  taskProgress: number;  // 0 - 100
  protocols: Array<{ proto: Protocol; count: number }>;
  alerts: Array<{ level: "warn" | "danger"; message: string }>;
}

// ----------------------------------------------------------------------
// 导出
// ----------------------------------------------------------------------

export type ExportFormat = "txt" | "csv" | "json" | "clash";

export interface ExportRequest {
  format: ExportFormat;
  filters?: ProxyFilter;
  targetUrl?: string;
}
