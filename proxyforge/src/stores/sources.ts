// ======================================================================
// Sources store —— 采集来源管理
// ======================================================================
import { defineStore } from "pinia";
import type { SourceRow } from "@/types";

async function tryInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
  try {
    const tauri = await import("@tauri-apps/api/core").catch(() => null);
    if (!tauri) return null;
    return (await tauri.invoke(cmd, args ?? {})) as T;
  } catch {
    return null;
  }
}

function mockSources(): SourceRow[] {
  return [
    { id: 1, name: "free-proxy-list.net", url: "https://free-proxy-list.net", kind: "html-table", status: "ok", enabled: true, lastFetchedAt: new Date().toISOString(), lastFetchCount: 28 },
    { id: 2, name: "geonode-api", url: "https://proxylist.geonode.com/api/proxy-list", kind: "api", status: "ok", enabled: true, lastFetchedAt: new Date().toISOString(), lastFetchCount: 150 },
    { id: 3, name: "spys.one", url: "http://spys.one/en/free-proxy-list", kind: "html-table", status: "degraded", enabled: true, lastFetchedAt: new Date(Date.now() - 3600_000).toISOString(), lastFetchCount: 12, errorMessage: "抓取率降低 50%" },
    { id: 4, name: "manual-source", url: "https://pastebin.com/raw/xxxxx", kind: "text", status: "disabled", enabled: false },
  ];
}

interface State {
  sources: SourceRow[];
  loading: boolean;
}

export const useSourcesStore = defineStore("sources", {
  state: (): State => ({
    sources: mockSources(),
    loading: false,
  }),

  getters: {
    enabledCount: (s) => s.sources.filter((x) => x.enabled).length,
    okCount: (s) => s.sources.filter((x) => x.status === "ok").length,
  },

  actions: {
    async fetchSources() {
      this.loading = true;
      const data = await tryInvoke<SourceRow[]>("list_sources");
      if (data) this.sources = data;
      else this.sources = mockSources();
      this.loading = false;
    },

    async toggleSource(id: number, enabled: boolean) {
      await tryInvoke("set_source_enabled", { id, enabled });
      const s = this.sources.find((x) => x.id === id);
      if (s) s.enabled = enabled;
    },

    async addSource(url: string, name: string, kind: SourceRow["kind"]) {
      const id = await tryInvoke<number>("add_source", { url, name, kind });
      const newRow: SourceRow = {
        id: id ?? Date.now(),
        name: name || url,
        url,
        kind,
        status: "ok",
        enabled: true,
      };
      this.sources.push(newRow);
    },

    async deleteSource(id: number) {
      await tryInvoke("delete_source", { id });
      this.sources = this.sources.filter((x) => x.id !== id);
    },

    async fetchOne(id: number) {
      await tryInvoke("fetch_source", { id });
      const s = this.sources.find((x) => x.id === id);
      if (s) {
        s.lastFetchedAt = new Date().toISOString();
        s.status = "ok";
      }
    },
  },
});
