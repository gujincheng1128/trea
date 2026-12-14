<script setup lang="ts">
// StatCard —— 统计卡片
defineProps<{
  label: string;
  value: string | number;
  /** 单位后缀，例如 'ms'、'%'、'个' */
  unit?: string;
  /** 同比变化，正数显示 ↑ 绿，负数 ↓ 红 */
  trend?: number;
  /** 值的颜色变体 */
  tone?: "default" | "success" | "danger" | "info";
}>();
</script>

<template>
  <div class="stat-card">
    <div class="stat-card__label">{{ label }}</div>
    <div class="stat-card__value" :class="'tone-' + (tone ?? 'default')">
      {{ value }}<span v-if="unit" class="stat-card__unit">{{ unit }}</span>
    </div>
    <div v-if="trend !== undefined" class="stat-card__trend" :class="{ 'trend-up': trend >= 0, 'trend-down': trend < 0 }">
      <span>{{ trend >= 0 ? "↑" : "↓" }}</span>
      <span>{{ Math.abs(trend) }}%</span>
      <span class="stat-card__trend--label">vs 昨日</span>
    </div>
    <div v-else class="stat-card__placeholder" />
  </div>
</template>

<style scoped>
.stat-card {
  background: #ffffff;
  border: 1px solid #eef0f6;
  border-radius: 12px;
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.stat-card__label {
  font-size: 13px;
  color: #6b7280;
  font-weight: 500;
}
.stat-card__value {
  font-size: 28px;
  font-weight: 800;
  color: #111827;
  line-height: 1.1;
}
.stat-card__value.tone-success { color: #16a34a; }
.stat-card__value.tone-danger  { color: #dc2626; }
.stat-card__value.tone-info    { color: #2563eb; }
.stat-card__unit { font-size: 14px; font-weight: 500; color: #6b7280; margin-left: 4px; }

.stat-card__trend {
  font-size: 12px;
  font-weight: 600;
  display: inline-flex;
  gap: 6px;
  align-items: center;
}
.stat-card__trend.trend-up   { color: #16a34a; }
.stat-card__trend.trend-down { color: #dc2626; }
.stat-card__trend--label { font-weight: 400; color: #9ca3af; }
.stat-card__placeholder  { height: 14px; }
</style>
