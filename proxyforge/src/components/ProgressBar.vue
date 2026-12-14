<script setup lang="ts">
// ProgressBar —— 通用进度条
defineProps<{
  /** 0 - 100 */
  percent: number;
  /** 已处理 / 总数 */
  processed?: number;
  total?: number;
  /** ETA（秒） */
  etaSeconds?: number | null;
  /** 颜色变体 */
  tone?: "primary" | "success" | "danger" | "warning";
  /** 紧凑模式：只显示进度条 */
  compact?: boolean;
}>();
</script>

<template>
  <div class="progress-bar" :class="{ 'is-compact': compact }">
    <div v-if="!compact" class="progress-bar__meta">
      <div class="progress-bar__percent">
        {{ Math.round(percent) }}%
      </div>
      <div class="progress-bar__details">
        <template v-if="processed !== undefined && total !== undefined">
          <span>{{ processed.toLocaleString() }} / {{ total.toLocaleString() }}</span>
        </template>
        <template v-if="etaSeconds !== undefined && etaSeconds !== null">
          <span class="progress-bar__eta">· ETA {{ formatEta(etaSeconds) }}</span>
        </template>
      </div>
    </div>

    <div class="progress-bar__track">
      <div
        class="progress-bar__fill"
        :class="'fill-' + (tone ?? 'primary')"
        :style="{ width: Math.max(0, Math.min(100, percent)) + '%' }"
      />
    </div>
  </div>
</template>

<script lang="ts">
function formatEta(seconds: number): string {
  if (seconds < 60) return seconds + "s";
  if (seconds < 3600) return Math.floor(seconds / 60) + "m";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return `${h}h ${m}m`;
}
export default { methods: { formatEta } };
</script>

<style scoped>
.progress-bar { display: flex; flex-direction: column; gap: 8px; }
.progress-bar__meta { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; font-size: 12px; }
.progress-bar__percent { font-weight: 700; color: #111827; font-size: 13px; }
.progress-bar__details { color: #6b7280; }
.progress-bar__eta { color: #9ca3af; }

.progress-bar__track {
  width: 100%;
  height: 8px;
  border-radius: 999px;
  background: #eef0f6;
  overflow: hidden;
}
.progress-bar__fill {
  height: 100%;
  border-radius: 999px;
  transition: width 300ms ease;
  background: #3b82f6;
}
.progress-bar__fill.fill-primary { background: linear-gradient(90deg, #3b82f6, #2563eb); }
.progress-bar__fill.fill-success { background: linear-gradient(90deg, #22c55e, #16a34a); }
.progress-bar__fill.fill-danger  { background: linear-gradient(90deg, #ef4444, #dc2626); }
.progress-bar__fill.fill-warning { background: linear-gradient(90deg, #f59e0b, #d97706); }

.is-compact .progress-bar__track { height: 4px; }
</style>
