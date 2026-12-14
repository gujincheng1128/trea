// ======================================================================
// Export store —— 导出
// ======================================================================
import { defineStore } from "pinia";
import { useSettingsStore } from "./settings";
import type { ExportFormat, ProxyFilter, AppConfig } from "@/types";

async function tryInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
  try {
    const tauri = await import("@tauri-apps/api/core").catch(() => null);
    if (!tauri) return null;
    return (await tauri.invoke(cmd, args ?? {})) as T;
  } catch {
    return null;
  }
}

interface ScheduledPlan {
  id: string;
  format: ExportFormat;
  cron: string;
  path: string;
  enabled: boolean;
  filters?: ProxyFilter;
}

interface State {
  filters: ProxyFilter;
  selectedFormat: ExportFormat;
  lastExportPath: string | null;
  exporting: boolean;
  plans: ScheduledPlan[];
}

function getExportDir(config: AppConfig): string {
  return config.gui.exportDir || "exports";
}

function getDefaultPath(config: AppConfig, format: ExportFormat): string {
  const dir = getExportDir(config);
  return `${dir}/proxies.${format}`;
}

function getPlanPath(config: AppConfig, format: ExportFormat, name: string): string {
  const dir = getExportDir(config);
  return `${dir}/${name}`;
}

export const useExportStore = defineStore("export", {
  state: (): State => ({
    filters: {},
    selectedFormat: "txt",
    lastExportPath: null,
    exporting: false,
    plans: [],
  }),

  getters: {
    formatLabel: (s) => {
      const map: Record<ExportFormat, string> = {
        txt: "纯文本 TXT",
        csv: "表格 CSV",
        json: "完整 JSON",
        clash: "Clash YAML",
      };
      return map[s.selectedFormat];
    },

    // 计算默认导出路径（基于配置的 exportDir）
    defaultExportPath: (state) => {
      const settingsStore = useSettingsStore();
      return getDefaultPath(settingsStore.config, state.selectedFormat);
    },
  },

  actions: {
    setFormat(f: ExportFormat) {
      this.selectedFormat = f;
    },

    setFilter(filters: ProxyFilter) {
      this.filters = filters;
    },

    async doExport(format?: ExportFormat, path?: string) {
      const fmt = format ?? this.selectedFormat;
      this.exporting = true;
      try {
        const settingsStore = useSettingsStore();
        const defaultPath = getDefaultPath(settingsStore.config, fmt);
        const args: Record<string, unknown> = { format: fmt, filters: this.filters };
        if (path) args["path"] = path;
        const result = await tryInvoke<string>("export_proxies", args);
        if (result) {
          this.lastExportPath = result;
        } else {
          // mock 导出
          this.lastExportPath = defaultPath;
        }
      } finally {
        this.exporting = false;
      }
    },

    // 初始化计划（从配置读取 exportDir）
    initPlans() {
      const settingsStore = useSettingsStore();
      const config = settingsStore.config;
      this.plans = [
        { id: "plan-1", format: "csv", cron: "0 0 * * *", path: getPlanPath(config, "csv", "daily.csv"), enabled: true },
        { id: "plan-2", format: "clash", cron: "0 */6 * * *", path: getPlanPath(config, "clash", "clash.yaml"), enabled: false },
      ];
    },

    addPlan(plan: Omit<ScheduledPlan, "id">) {
      this.plans.push({ ...plan, id: "plan-" + Date.now() });
    },

    togglePlan(id: string) {
      const p = this.plans.find((x) => x.id === id);
      if (p) p.enabled = !p.enabled;
    },

    removePlan(id: string) {
      this.plans = this.plans.filter((x) => x.id !== id);
    },
  },
});
