<script setup lang="ts">
// Overview —— 总览工作台
import { onMounted } from "vue";
import { useOverviewStore } from "@/stores/overview";
import StatCard from "@/components/StatCard.vue";
import ProgressBar from "@/components/ProgressBar.vue";
import Pill from "@/components/Pill.vue";

const overview = useOverviewStore();

onMounted(async () => {
  await overview.fetchStats();
});

function pct(value: number) {
  return Math.round(value * 100) + "%";
}
</script>

<template>
  <div class="overview">
    <!-- 告警横幅 -->
    <div v-if="overview.stats.alerts.length" class="alerts">
      <div
        v-for="(a, i) in overview.stats.alerts"
        :key="i"
        class="alert"
        :class="'alert--' + a.level"
      >
        <span class="alert__icon">{{ a.level === "danger" ? "⚠" : "!" }}</span>
        <span>{{ a.message }}</span>
      </div>
    </div>

    <!-- 4 张 StatCard -->
    <div class="stat-grid">
      <StatCard
        label="候选总数"
        :value="overview.stats.total.toLocaleString()"
        unit="个"
        :trend="5.2"
      />
      <StatCard
        label="当前可用"
        :value="overview.stats.available.toLocaleString()"
        unit="个"
        :trend="-1.8"
        tone="success"
      />
      <StatCard
        label="复核准确率"
        :value="pct(overview.stats.accuracy)"
        :trend="0.4"
        tone="info"
      />
      <StatCard
        label="中位延迟"
        :value="overview.stats.medianLatency"
        unit="ms"
        :trend="-3.1"
      />
    </div>

    <!-- 任务进度 + 协议分布 -->
    <div class="two-col">
      <!-- 扫描进度 -->
      <section class="panel">
        <header class="panel__header">
          <h3 class="panel__title">实时扫描进度</h3>
          <Pill variant="info">Running</Pill>
        </header>
        <ProgressBar
          :percent="overview.stats.taskProgress"
          :processed="Math.round(overview.stats.total * overview.stats.taskProgress / 100)"
          :total="overview.stats.total"
          :eta-seconds="120"
        />
        <div class="panel__footer">
          <button class="btn btn--ghost">暂停</button>
          <button class="btn btn--danger-ghost">停止</button>
        </div>
      </section>

      <!-- 协议分布 -->
      <section class="panel">
        <header class="panel__header">
          <h3 class="panel__title">协议分布</h3>
        </header>
        <div class="proto-list">
          <div
            v-for="p in overview.stats.protocols"
            :key="p.proto"
            class="proto-row"
          >
            <div class="proto-row__label">
              <Pill :variant="protoVariant(p.proto)">{{ p.proto.toUpperCase() }}</Pill>
            </div>
            <div class="proto-row__bar-wrap">
              <div
                class="proto-row__bar"
                :style="{ width: (p.count / overview.stats.total * 100) + '%' }"
                :class="'bar-' + p.proto"
              />
            </div>
            <div class="proto-row__count">{{ p.count }}</div>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<script lang="ts">
function protoVariant(proto: string) {
  switch (proto) {
    case "http": return "info";
    case "https": return "success";
    case "socks4": return "warning";
    case "socks5": return "default";
    default: return "default";
  }
}
export default { methods: { protoVariant } };
</script>

<style scoped>
.overview { display: flex; flex-direction: column; gap: 20px; }

.alerts { display: flex; flex-direction: column; gap: 8px; }
.alert {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 14px; border-radius: 10px; font-size: 13px; font-weight: 500;
}
.alert--danger  { background: rgba(239, 68, 68, 0.08);  color: #b91c1c; border: 1px solid rgba(239,68,68,0.25); }
.alert--warning { background: rgba(245, 158, 11, 0.10); color: #b45309; border: 1px solid rgba(245,158,11,0.25); }
.alert__icon { font-size: 16px; }

.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}

.two-col {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

.panel {
  background: #fff; border: 1px solid #eef0f6; border-radius: 12px;
  padding: 18px 20px; display: flex; flex-direction: column; gap: 14px;
}
.panel__header { display: flex; justify-content: space-between; align-items: center; }
.panel__title { font-size: 14px; font-weight: 700; color: #111827; margin: 0; }
.panel__footer { display: flex; justify-content: flex-end; gap: 8px; margin-top: 8px; }

.btn {
  padding: 7px 14px; border-radius: 8px; font-size: 12px; font-weight: 600;
  border: 1px solid transparent; cursor: pointer; transition: all 150ms;
}
.btn--ghost { background: transparent; border-color: #d1d5db; color: #374151; }
.btn--ghost:hover { background: #f3f4f6; }
.btn--danger-ghost { background: transparent; border-color: rgba(239,68,68,0.4); color: #dc2626; }
.btn--danger-ghost:hover { background: rgba(239,68,68,0.08); }

.proto-list { display: flex; flex-direction: column; gap: 10px; }
.proto-row {
  display: grid;
  grid-template-columns: 80px 1fr auto;
  gap: 12px; align-items: center;
}
.proto-row__bar-wrap { height: 8px; background: #f3f4f6; border-radius: 999px; overflow: hidden; }
.proto-row__bar { height: 100%; border-radius: 999px; }
.bar-http   { background: #3b82f6; }
.bar-https  { background: #22c55e; }
.bar-socks4 { background: #f59e0b; }
.bar-socks5 { background: #8b5cf6; }
.proto-row__count { font-weight: 700; font-size: 13px; color: #374151; min-width: 36px; text-align: right; }
</style>
