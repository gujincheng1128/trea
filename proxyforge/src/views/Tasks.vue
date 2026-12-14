<script setup lang="ts">
// Tasks —— 检测 / 抓取 / 导出任务
import { computed, onMounted, ref } from "vue";
import { useTasksStore } from "@/stores/tasks";
import ProgressBar from "@/components/ProgressBar.vue";
import Pill from "@/components/Pill.vue";
import type { TaskRow, LogEntry } from "@/types";

const store = useTasksStore();
const selectedId = ref<string | null>(null);

onMounted(async () => {
  await store.fetchTasks();
});

function statusVariant(s: TaskRow["status"]) {
  switch (s) {
    case "running":   return "info" as const;
    case "scheduled": return "default" as const;
    case "done":      return "success" as const;
    case "error":
    case "cancelled":  return "danger" as const;
    case "paused":     return "warning" as const;
  }
}

function kindLabel(k: TaskRow["kind"]) {
  return { scrape: "采集", check: "检测", export: "导出", cleanup: "清理" }[k];
}

function levelClass(level: LogEntry["level"]) {
  return `log--${level.toLowerCase()}`;
}

const activeTask = computed(() =>
  selectedId.value
    ? store.tasks.find((t) => t.id === selectedId.value) ?? store.activeTask
    : store.activeTask
);

function taskPercent(t: TaskRow) {
  if (!t.totalItems) return 0;
  return Math.round((t.processedItems / t.totalItems) * 100);
}
</script>

<template>
  <div class="tasks">
    <!-- 左侧：任务卡片 -->
    <div class="task-list">
      <div
        v-for="t in store.tasks"
        :key="t.id"
        class="task-card"
        :class="{ 'task-card--active': activeTask?.id === t.id, 'task-card--done': t.status === 'done' }"
        @click="selectedId = t.id"
      >
        <header class="task-card__head">
          <div class="task-card__title">
            <span class="task-card__kind">{{ kindLabel(t.kind) }}</span>
            <Pill :variant="statusVariant(t.status)">{{ t.status }}</Pill>
          </div>
          <div v-if="t.target" class="task-card__target" :title="t.target">{{ t.target }}</div>
        </header>

        <div v-if="t.status !== 'done' && t.totalItems > 0" class="task-card__progress">
          <ProgressBar
            :percent="taskPercent(t)"
            :processed="t.processedItems"
            :total="t.totalItems"
            :eta-seconds="t.etaSeconds"
            compact
          />
        </div>

        <footer class="task-card__foot">
          <div class="task-card__stats">
            <span v-if="t.throughputPerSec">{{ t.throughputPerSec.toFixed(1) }}/s</span>
            <span v-if="t.status === 'done' && t.finishedAt">完成于 {{ t.finishedAt }}</span>
            <span v-if="t.successCount || t.failCount" class="task-card__result">
              <span class="ok">✓{{ t.successCount }}</span>
              <span class="fail">×{{ t.failCount }}</span>
            </span>
          </div>
          <div class="task-card__actions" @click.stop>
            <button v-if="t.status === 'running'" class="mini-btn" title="暂停">⏸</button>
            <button v-if="t.status === 'running' || t.status === 'paused'" class="mini-btn mini-btn--danger" @click="store.stopTask(t.id)" title="停止">■</button>
          </div>
        </footer>
      </div>

      <!-- 历史记录标题 -->
      <div class="history-sep">近 24 小时历史</div>
      <div class="history-list">
        <div class="history-item">
          <span class="dot dot--ok" />
          <span>09:12 检测任务完成 · 目标 https://ipv4.icanhazip.com · 186 条可用</span>
        </div>
        <div class="history-item">
          <span class="dot dot--warn" />
          <span>03:00 定时采集 5 个来源 · 新增 42 条代理</span>
        </div>
        <div class="history-item">
          <span class="dot dot--err" />
          <span>昨日 22:10 导出失败 · 文件被占用</span>
        </div>
      </div>
    </div>

    <!-- 右侧：实时日志流 -->
    <div class="log-panel">
      <header class="log-panel__head">
        <div>
          <h3 class="log-panel__title">实时日志</h3>
          <div class="log-panel__sub">
            {{ activeTask ? kindLabel(activeTask.kind) + " · " + (activeTask.target ?? "") : "无活跃任务" }}
          </div>
        </div>
        <button class="btn btn--ghost btn--sm">清空</button>
      </header>

      <div class="log-stream">
        <div v-if="activeTask?.logs && activeTask.logs.length" v-for="(l, i) in activeTask.logs" :key="i" class="log-line" :class="levelClass(l.level)">
          <span class="log-line__ts">{{ formatTime(l.ts) }}</span>
          <span class="log-line__level">[{{ l.level }}]</span>
          <span class="log-line__msg">{{ l.message }}</span>
        </div>
        <div v-else class="log-empty">暂无日志输出...</div>
      </div>
    </div>
  </div>
</template>

<script lang="ts">
function formatTime(iso: string) {
  const d = new Date(iso);
  return d.toLocaleTimeString();
}
export default { methods: { formatTime } };
</script>

<style scoped>
.tasks { display: grid; grid-template-columns: 340px 1fr; gap: 16px; }

/* 任务列表 */
.task-list { display: flex; flex-direction: column; gap: 12px; }

.task-card {
  background: #fff; border: 1px solid #eef0f6; border-radius: 12px;
  padding: 14px; cursor: pointer; transition: all 150ms;
  display: flex; flex-direction: column; gap: 10px;
}
.task-card:hover { border-color: #c7d2fe; }
.task-card--active { border-color: #4f46e5; box-shadow: 0 0 0 3px rgba(79,70,229,0.1); }
.task-card--done { opacity: 0.7; }

.task-card__head { display: flex; justify-content: space-between; align-items: flex-start; }
.task-card__title { display: flex; gap: 8px; align-items: center; }
.task-card__kind { font-weight: 700; font-size: 13px; color: #111827; }
.task-card__target { font-size: 11px; color: #6b7280; max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.task-card__progress { margin-top: 4px; }

.task-card__foot { display: flex; justify-content: space-between; align-items: center; font-size: 11px; color: #6b7280; }
.task-card__stats { display: flex; gap: 10px; }
.task-card__result { display: flex; gap: 6px; margin-left: auto; }
.task-card__result .ok   { color: #16a34a; font-weight: 600; }
.task-card__result .fail { color: #dc2626; font-weight: 600; }

.task-card__actions { display: flex; gap: 4px; }
.mini-btn { background: transparent; border: none; cursor: pointer; padding: 2px 6px; border-radius: 4px; color: #6b7280; font-size: 12px; }
.mini-btn:hover { background: #f3f4f6; color: #111827; }
.mini-btn--danger:hover { background: rgba(239,68,68,0.08); color: #dc2626; }

.history-sep {
  font-size: 11px; font-weight: 700; color: #9ca3af; text-transform: uppercase;
  letter-spacing: 0.08em; padding: 16px 0 8px;
}
.history-list { display: flex; flex-direction: column; gap: 6px; }
.history-item {
  display: flex; gap: 8px; font-size: 12px; color: #6b7280;
  padding: 8px 10px; background: #fff; border-radius: 8px;
  border: 1px solid #eef0f6;
}
.dot { width: 6px; height: 6px; border-radius: 50%; margin-top: 5px; flex-shrink: 0; }
.dot--ok   { background: #22c55e; }
.dot--warn { background: #f59e0b; }
.dot--err  { background: #ef4444; }

/* 日志面板 */
.log-panel {
  background: #111827; border-radius: 12px; overflow: hidden;
  display: flex; flex-direction: column; min-height: 0;
}
.log-panel__head {
  padding: 14px 18px; background: #1f2937;
  display: flex; justify-content: space-between; align-items: center;
  border-bottom: 1px solid #374151;
}
.log-panel__title { margin: 0; font-size: 13px; font-weight: 700; color: #f9fafb; }
.log-panel__sub { font-size: 11px; color: #9ca3af; margin-top: 2px; }

.log-stream {
  flex: 1; overflow-y: auto; padding: 16px;
  font-family: "SF Mono", Menlo, Consolas, monospace;
  font-size: 12px; line-height: 1.6;
}
.log-line { display: flex; gap: 10px; padding: 2px 0; color: #d1d5db; }
.log-line__ts { color: #6b7280; flex-shrink: 0; }
.log-line__level { flex-shrink: 0; font-weight: 700; min-width: 56px; }
.log-line__msg { flex: 1; word-break: break-all; }

.log--info .log-line__level  { color: #60a5fa; }
.log--warn .log-line__level  { color: #fbbf24; }
.log--ok   .log-line__level  { color: #34d399; }
.log--err  .log-line__level  { color: #f87171; }
.log--err  .log-line__msg    { color: #fca5a5; }

.log-empty { color: #6b7280; font-size: 13px; padding: 40px; text-align: center; }

.btn {
  padding: 7px 14px; border-radius: 8px; font-size: 12px; font-weight: 600;
  border: 1px solid transparent; cursor: pointer; transition: all 150ms;
}
.btn--ghost { background: transparent; border-color: #4b5563; color: #d1d5db; }
.btn--ghost:hover { background: #374151; color: #fff; }
.btn--sm { padding: 5px 10px; font-size: 11px; }
</style>
