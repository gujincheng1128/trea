// ======================================================================
// Overview store —— 总览统计
// ======================================================================
import { defineStore } from "pinia";
import type { OverviewStats, Protocol } from "@/types";

// Tauri invoke 占位（后端命令还未完全就绪时可安全降级）
async function tryInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
  try {
    // 动态 import 避免在 dev server 里找不到 tauri
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const tauri = await import("@tauri-apps/api/core").catch(() => null);
    if (!tauri) return null;
    return (await tauri.invoke(cmd, args ?? {})) as T;
  } catch {
    return null;
  }
}

// Mock 数据（真实后端就绪前的 fallback）
function mockStats(): OverviewStats {
  const protocols: Array<{ proto: Protocol; count: number }> = [
    { proto: "http", count: 128 },
    { proto: "https", count: 86 },
    { proto: "socks5", count: 41 },
    { proto: "socks4", count: 12 },
  ];
  return {
    total: 267,
    available: 203,
    medianLatency: 312,
    accuracy: 0.84,
    taskProgress: 62,
    protocols,
    alerts: [
      { level: "warn", message: "5 个来源连续 3 次抓取失败" },
    ],
  };
}

interface State {
  stats: OverviewStats;
  loading: boolean;
  lastFetched: number | null;
}

export const useOverviewStore = defineStore("overview", {
  state: (): State => ({
    stats: mockStats(),
    loading: false,
    lastFetched: null,
  }),

  getters: {
    accuracyPercent: (s) => Math.round(s.stats.accuracy * 100),
    availablePercent: (s) =>
      s.stats.total > 0 ? Math.round((s.stats.available / s.stats.total) * 100) : 0,
  },

  actions: {
    async fetchStats() {
      this.loading = true;
      const data = await tryInvoke<OverviewStats>("get_overview_stats");
      if (data) {
        this.stats = data;
      } else {
        // 后端不可用时刷新 mock（或可缓存旧值）
        this.stats = mockStats();
      }
      this.lastFetched = Date.now();
      this.loading = false;
    },

    refreshMock() {
      this.stats = mockStats();
    },
  },
});
