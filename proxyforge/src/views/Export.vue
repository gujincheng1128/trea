<script setup lang="ts">
// Export —— 导出
import { ref, onMounted, computed } from "vue";
import { useExportStore } from "@/stores/export";
import { useSettingsStore } from "@/stores/settings";
import Pill from "@/components/Pill.vue";
import type { ExportFormat } from "@/types";

const store = useExportStore();
const settingsStore = useSettingsStore();

const exportPath = ref("");
const exporting = ref(false);
const doneMsg = ref<string | null>(null);

// 默认导出路径（响应式，随配置变化）
const defaultExportPath = computed(() => store.defaultExportPath);

onMounted(() => {
  store.initPlans();
});

async function doExport() {
  exporting.value = true;
  doneMsg.value = null;
  try {
    await store.doExport(store.selectedFormat, exportPath.value || undefined);
    doneMsg.value = store.lastExportPath;
  } finally {
    exporting.value = false;
  }
}

function schedulePlan() {
  if (!exportPath.value) return;
  store.addPlan({
    format: store.selectedFormat,
    cron: "0 0 * * *",
    path: exportPath.value,
    enabled: true,
  });
}

const formats: Array<{ key: ExportFormat; title: string; desc: string; icon: string; tone: "info" | "success" | "warning" | "default" }> = [
  { key: "txt",   title: "TXT",    desc: "scheme://host:port 纯文本，每行一个代理", icon: "📄", tone: "info" },
  { key: "csv",   title: "CSV",    desc: "带完整元数据的 Excel 友好表格", icon: "📊", tone: "success" },
  { key: "json",  title: "JSON",   desc: "完整代理对象的 JSON 数组", icon: "🧾", tone: "warning" },
  { key: "clash", title: "Clash",  desc: "Clash / Mihomo 可直接加载的 YAML 片段", icon: "⚡", tone: "default" },
];
</script>

<template>
  <div class="export">
    <!-- 格式选择 -->
    <section class="panel">
      <header class="panel__header">
        <h3 class="panel__title">选择导出格式</h3>
        <Pill variant="info">{{ formats.length }} 种</Pill>
      </header>
      <div class="format-grid">
        <button
          v-for="f in formats"
          :key="f.key"
          class="format-card"
          :class="{ 'format-card--active': store.selectedFormat === f.key }"
          @click="store.setFormat(f.key)"
        >
          <div class="format-card__icon">{{ f.icon }}</div>
          <div class="format-card__body">
            <div class="format-card__title">{{ f.title }}</div>
            <div class="format-card__desc">{{ f.desc }}</div>
          </div>
          <div v-if="store.selectedFormat === f.key" class="format-card__check">✓</div>
        </button>
      </div>
    </section>

    <!-- 导出设置 -->
    <section class="panel">
      <header class="panel__header">
        <h3 class="panel__title">导出设置</h3>
      </header>
      <div class="settings-row">
        <label class="field">
          <span>目标路径（可选，留空使用默认）</span>
          <input v-model="exportPath" class="input" :placeholder="defaultExportPath" />
        </label>
        <label class="field field--inline">
          <span>仅导出评分 ≥</span>
          <input type="number" min="0" max="1" step="0.1" class="input input--sm" />
        </label>
        <label class="field field--inline">
          <span>仅导出协议</span>
          <select class="input">
            <option value="">全部</option>
            <option>HTTP</option>
            <option>HTTPS</option>
            <option>SOCKS5</option>
          </select>
        </label>
      </div>

      <div class="export-actions">
        <button class="btn btn--primary" :disabled="exporting" @click="doExport">
          {{ exporting ? "导出中..." : "立即导出" }}
        </button>
        <button class="btn btn--ghost" @click="schedulePlan">添加到定时计划</button>
      </div>

      <div v-if="doneMsg" class="success-banner">
        ✓ 已导出到 <code>{{ doneMsg }}</code>
      </div>
    </section>

    <!-- 定时计划 -->
    <section class="panel">
      <header class="panel__header">
        <h3 class="panel__title">定时导出计划</h3>
        <button class="btn btn--ghost btn--sm">+ 新建</button>
      </header>

      <table class="plan-table">
        <thead>
          <tr>
            <th>格式</th>
            <th>Cron</th>
            <th>路径</th>
            <th>状态</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in store.plans" :key="p.id">
            <td><Pill variant="info">{{ p.format.toUpperCase() }}</Pill></td>
            <td class="mono">{{ p.cron }}</td>
            <td class="mono">{{ p.path }}</td>
            <td>
              <label class="switch">
                <input type="checkbox" :checked="p.enabled" @change="store.togglePlan(p.id)" />
                <span class="switch__slider" />
              </label>
            </td>
            <td>
              <button class="btn btn--icon" @click="store.removePlan(p.id)">🗑</button>
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.export { display: flex; flex-direction: column; gap: 16px; }

.panel {
  background: #fff; border: 1px solid #eef0f6; border-radius: 12px;
  padding: 18px 20px; display: flex; flex-direction: column; gap: 14px;
}
.panel__header { display: flex; justify-content: space-between; align-items: center; }
.panel__title { margin: 0; font-size: 14px; font-weight: 700; color: #111827; }

/* Format grid */
.format-grid {
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px;
}
.format-card {
  text-align: left; cursor: pointer; padding: 16px;
  border-radius: 10px; border: 2px solid #e5e7eb;
  background: #fafbfd; display: flex; gap: 12px; align-items: flex-start;
  transition: all 150ms; position: relative;
}
.format-card:hover { border-color: #c7d2fe; background: #f5f7ff; }
.format-card--active { border-color: #4f46e5; background: #eef2ff; }
.format-card__icon { font-size: 28px; line-height: 1; }
.format-card__body { flex: 1; }
.format-card__title { font-weight: 700; font-size: 14px; color: #111827; }
.format-card__desc { font-size: 11px; color: #6b7280; margin-top: 4px; }
.format-card__check {
  position: absolute; top: 10px; right: 10px;
  background: #4f46e5; color: #fff;
  width: 20px; height: 20px; border-radius: 50%;
  font-size: 12px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
}

/* Settings row */
.settings-row { display: flex; flex-wrap: wrap; gap: 14px; align-items: flex-end; }
.field { display: flex; flex-direction: column; gap: 6px; font-size: 12px; color: #374151; flex: 1; min-width: 200px; }
.field--inline { flex: 0 0 auto; min-width: auto; flex-direction: row; align-items: center; gap: 8px; }

.input {
  padding: 9px 12px; border-radius: 8px; border: 1px solid #d1d5db;
  background: #fff; font-size: 13px; color: #374151; outline: none;
  font-family: "SF Mono", Menlo, Consolas, monospace;
}
.input:focus { border-color: #6366f1; box-shadow: 0 0 0 3px rgba(99,102,241,0.15); }
.input--sm { padding: 7px 10px; width: 100px; }

.export-actions { display: flex; gap: 10px; margin-top: 8px; }

.btn {
  padding: 8px 16px; border-radius: 8px; font-size: 12px; font-weight: 600;
  border: 1px solid transparent; cursor: pointer; transition: all 150ms;
}
.btn--primary { background: #4f46e5; border-color: #4f46e5; color: #fff; }
.btn--primary:hover:not(:disabled) { background: #4338ca; }
.btn--primary:disabled { opacity: 0.5; cursor: not-allowed; }
.btn--ghost { background: transparent; border-color: #d1d5db; color: #374151; }
.btn--ghost:hover { background: #f3f4f6; }
.btn--sm { padding: 6px 12px; font-size: 11px; }
.btn--icon { padding: 4px 8px; background: transparent; border: none; cursor: pointer; color: #6b7280; }
.btn--icon:hover { color: #dc2626; }

.success-banner {
  background: rgba(34,197,94,0.1); border: 1px solid rgba(34,197,94,0.3);
  color: #15803d; padding: 10px 14px; border-radius: 8px; font-size: 13px; font-weight: 500;
}
.success-banner code {
  font-family: "SF Mono", Menlo, Consolas, monospace;
  background: rgba(255,255,255,0.6); padding: 2px 6px; border-radius: 4px;
}

/* Plan table */
.plan-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.plan-table th {
  text-align: left; padding: 10px 14px; font-weight: 600; color: #6b7280;
  background: #fafbfd; border-bottom: 1px solid #eef0f6; font-size: 12px;
}
.plan-table td { padding: 12px 14px; border-bottom: 1px solid #f3f4f6; }
.mono { font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 12px; color: #374151; }

/* Switch */
.switch { position: relative; display: inline-block; width: 36px; height: 20px; }
.switch input { opacity: 0; width: 0; height: 0; }
.switch__slider {
  position: absolute; cursor: pointer; inset: 0;
  background: #d1d5db; border-radius: 20px; transition: 200ms;
}
.switch__slider::before {
  content: ""; position: absolute; height: 14px; width: 14px; left: 3px; top: 3px;
  background: #fff; border-radius: 50%; transition: 200ms;
}
.switch input:checked + .switch__slider { background: #4f46e5; }
.switch input:checked + .switch__slider::before { transform: translateX(16px); }
</style>
