// ======================================================================
// Proxies store —— 代理列表
// ======================================================================
import { defineStore } from "pinia";
import type { ProxyRow, ProxyFilter } from "@/types";

async function tryInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
  try {
    const tauri = await import("@tauri-apps/api/core").catch(() => null);
    if (!tauri) return null;
    return (await tauri.invoke(cmd, args ?? {})) as T;
  } catch {
    return null;
  }
}

function mockList(): ProxyRow[] {
  const now = new Date().toISOString();
  return [
    { id: 1, key: "1.2.3.4:8080", host: "1.2.3.4", port: 8080, protocol: "http",
      anonymity: "anonymous", latency: 245, score: 0.93, status: "available",
      source: "free-proxy-list.net", country: "US", exitIp: "203.0.113.1",
      lastCheckedAt: now,
      history30d: [{ day: "2026-12-12", latencyMs: 245, alive: true }] },
    { id: 2, key: "5.6.7.8:1080", host: "5.6.7.8", port: 1080, protocol: "socks5",
      anonymity: "elite", latency: 512, score: 0.81, status: "available",
      source: "proxy-scrape", country: "DE", exitIp: "198.51.100.4",
      lastCheckedAt: now },
    { id: 3, key: "9.9.9.9:3128", host: "9.9.9.9", port: 3128, protocol: "http",
      anonymity: "transparent", latency: 1234, score: 0.42, status: "slow",
      source: "spys.one", country: "CN", exitIp: undefined,
      lastCheckedAt: now },
    { id: 4, key: "10.0.0.1:8888", host: "10.0.0.1", port: 8888, protocol: "https",
      latency: null, score: 0.0, status: "dead", source: "manual",
      lastCheckedAt: now },
  ];
}

interface State {
  list: ProxyRow[];
  loading: boolean;
  filters: ProxyFilter;
  selectedKey: string | null;
}

export const useProxiesStore = defineStore("proxies", {
  state: (): State => ({
    list: mockList(),
    loading: false,
    filters: {},
    selectedKey: null,
  }),

  getters: {
    filteredList(s): ProxyRow[] {
      return s.list.filter((p) => {
        if (s.filters.search && !p.host.includes(s.filters.search) && !p.key.includes(s.filters.search)) {
          return false;
        }
        if (s.filters.protocols?.length && !s.filters.protocols.includes(p.protocol)) {
          return false;
        }
        if (s.filters.status?.length && !s.filters.status.includes(p.status)) {
          return false;
        }
        if (s.filters.minScore !== undefined && p.score < s.filters.minScore) {
          return false;
        }
        if (s.filters.maxLatency !== undefined && (p.latency ?? Infinity) > s.filters.maxLatency) {
          return false;
        }
        return true;
      });
    },
    selected(s): ProxyRow | null {
      return s.list.find((p) => p.key === s.selectedKey) ?? null;
    },
  },

  actions: {
    async fetchProxies(filter?: ProxyFilter) {
      if (filter) this.filters = filter;
      this.loading = true;
      const data = await tryInvoke<ProxyRow[]>("list_proxies", { filter: this.filters });
      if (data) this.list = data;
      else this.list = mockList();
      this.loading = false;
    },

    selectProxy(key: string | null) {
      this.selectedKey = key;
    },

    setFilter(filter: ProxyFilter) {
      this.filters = { ...this.filters, ...filter };
    },

    clearFilter() {
      this.filters = {};
    },

    async bulkRecheck(keys: string[]) {
      await tryInvoke("recheck_proxies", { keys });
    },

    async retryProxy(key: string) {
      await tryInvoke("retry_proxy", { key });
    },
  },
});
