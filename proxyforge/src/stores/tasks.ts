// ======================================================================
// Tasks store —— 检测 / 抓取 / 导出任务
// ======================================================================
import { defineStore } from "pinia";
import type { TaskRow, LogEntry, TaskStatus } from "@/types";

async function tryInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
  try {
    const tauri = await import("@tauri-apps/api/core").catch(() => null);
    if (!tauri) return null;
    return (await tauri.invoke(cmd, args ?? {})) as T;
  } catch {
    return null;
  }
}

function nowIso() {
  return new Date().toISOString();
}

function mockTasks(): TaskRow[] {
  return [
    {
      id: "t-running-1",
      kind: "check",
      status: "running",
      target: "https://ipv4.icanhazip.com",
      startedAt: nowIso(),
      totalItems: 267,
      processedItems: 165,
      successCount: 128,
      failCount: 37,
      throughputPerSec: 12.4,
      etaSeconds: 83,
      logs: [
        { ts: nowIso(), level: "INFO", message: "检测任务启动：目标 https://ipv4.icanhazip.com" },
        { ts: nowIso(), level: "OK", message: "1.2.3.4:8080 latency=245ms score=0.93" },
        { ts: nowIso(), level: "WARN", message: "9.9.9.9:3128 latency=1234ms 标记为 slow" },
      ],
    },
    {
      id: "t-scheduled-1",
      kind: "scrape",
      status: "scheduled",
      target: "sources",
      totalItems: 0,
      processedItems: 0,
      successCount: 0,
      failCount: 0,
      etaSeconds: 3600,
    },
    {
      id: "t-done-1",
      kind: "export",
      status: "done",
      target: "proxies.csv",
      startedAt: "2026-12-12T10:00:00Z",
      finishedAt: "2026-12-12T10:00:05Z",
      totalItems: 203,
      processedItems: 203,
      successCount: 203,
      failCount: 0,
    },
  ];
}

interface State {
  tasks: TaskRow[];
  activeTaskId: string | null;
  logSubscribed: boolean;
}

export const useTasksStore = defineStore("tasks", {
  state: (): State => ({
    tasks: mockTasks(),
    activeTaskId: "t-running-1",
    logSubscribed: false,
  }),

  getters: {
    runningTasks: (s) => s.tasks.filter((t) => t.status === "running"),
    activeTask: (s) => s.tasks.find((t) => t.id === s.activeTaskId) ?? null,
  },

  actions: {
    async fetchTasks() {
      const data = await tryInvoke<TaskRow[]>("list_tasks");
      if (data) this.tasks = data;
      else this.tasks = mockTasks();
    },

    async startScrape() {
      const id = await tryInvoke<string>("start_scrape");
      if (id) {
        this.activeTaskId = id;
        this.tasks.push({
          id, kind: "scrape", status: "running", startedAt: nowIso(),
          totalItems: 0, processedItems: 0, successCount: 0, failCount: 0,
        });
      }
    },

    async startCheck(target: string, concurrency: number) {
      const id = await tryInvoke<string>("start_check", { target, concurrency });
      if (id) {
        this.activeTaskId = id;
      }
      // fallback mock：push 一个
      if (!id) {
        const newId = "t-check-" + Date.now();
        this.tasks.push({
          id: newId, kind: "check", status: "running", target,
          startedAt: nowIso(),
          totalItems: 267, processedItems: 0,
          successCount: 0, failCount: 0, throughputPerSec: 12,
        });
        this.activeTaskId = newId;
      }
    },

    async stopTask(id: string) {
      await tryInvoke("stop_task", { id });
      const t = this.tasks.find((x) => x.id === id);
      if (t) {
        t.status = "cancelled";
        t.finishedAt = nowIso();
      }
    },

    async retryProxy(key: string) {
      await tryInvoke("retry_proxy", { key });
    },

    updateTaskProgress(id: string, progress: { processed: number; total: number; success?: number; fail?: number; throughput?: number; eta?: number }) {
      const t = this.tasks.find((x) => x.id === id);
      if (!t) return;
      t.processedItems = progress.processed;
      t.totalItems = progress.total;
      if (progress.success !== undefined) t.successCount = progress.success;
      if (progress.fail !== undefined) t.failCount = progress.fail;
      if (progress.throughput !== undefined) t.throughputPerSec = progress.throughput;
      if (progress.eta !== undefined) t.etaSeconds = progress.eta;
      if (progress.processed >= progress.total && t.status === "running") {
        t.status = "done";
        t.finishedAt = nowIso();
      }
    },

    appendLog(id: string, entry: Omit<LogEntry, "ts"> & { ts?: string }) {
      const t = this.tasks.find((x) => x.id === id);
      if (!t) return;
      if (!t.logs) t.logs = [];
      t.logs.push({ ts: entry.ts ?? nowIso(), level: entry.level, message: entry.message });
      // 截断避免爆内存
      if (t.logs.length > 2000) t.logs.splice(0, t.logs.length - 2000);
    },

    setTaskStatus(id: string, status: TaskStatus) {
      const t = this.tasks.find((x) => x.id === id);
      if (t) t.status = status;
    },
  },
});
