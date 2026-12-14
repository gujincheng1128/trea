// ======================================================================
// Settings store —— 应用配置
// ======================================================================
import { defineStore } from "pinia";
import { DEFAULT_CONFIG, type AppConfig } from "@/types";

const STORAGE_KEY = "proxyforge:config";

async function tryInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
  try {
    const tauri = await import("@tauri-apps/api/core").catch(() => null);
    if (!tauri) return null;
    return (await tauri.invoke(cmd, args ?? {})) as T;
  } catch {
    return null;
  }
}

interface State {
  config: AppConfig;
  loading: boolean;
  dirty: boolean;
}

export const useSettingsStore = defineStore("settings", {
  state: (): State => ({
    config: JSON.parse(JSON.stringify(DEFAULT_CONFIG)),
    loading: false,
    dirty: false,
  }),

  getters: {
    isDirty: (s) => s.dirty,
  },

  actions: {
    async load() {
      this.loading = true;
      // 先从后端取
      const remote = await tryInvoke<AppConfig>("load_config");
      if (remote) {
        this.config = remote;
      } else {
        // fallback：localStorage
        try {
          const raw = localStorage.getItem(STORAGE_KEY);
          if (raw) this.config = { ...DEFAULT_CONFIG, ...JSON.parse(raw) };
        } catch {
          // ignore
        }
      }
      this.dirty = false;
      this.loading = false;
    },

    async save() {
      await tryInvoke("save_config", { config: this.config });
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(this.config));
      } catch {
        // ignore
      }
      this.dirty = false;
    },

    async reset() {
      this.config = JSON.parse(JSON.stringify(DEFAULT_CONFIG));
      this.dirty = false;
      await this.save();
    },

    update<K extends keyof AppConfig>(section: K, patch: Partial<AppConfig[K]>) {
      this.config[section] = { ...this.config[section], ...patch } as AppConfig[K];
      this.dirty = true;
    },
  },
});
