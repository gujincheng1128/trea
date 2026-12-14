<script setup lang="ts">
// Proxies —— 代理列表
import { computed, onMounted, ref } from "vue";
import { useProxiesStore } from "@/stores/proxies";
import Pill from "@/components/Pill.vue";
import type { ProxyRow, Protocol, ProxyFilter } from "@/types";

const store = useProxiesStore();

onMounted(async () => {
  await store.fetchProxies();
});

const search = ref("");
const selectedProtocol = ref<Protocol | "">("");
const selectedStatus = ref<ProxyRow["status"] | "">("");
const minScore = ref<number>(0);

const filter = computed<ProxyFilter>(() => ({
  search: search.value || undefined,
  protocols: selectedProtocol.value ? [selectedProtocol.value] : undefined,
  status: selectedStatus.value ? [selectedStatus.value] : undefined,
  minScore: minScore.value > 0 ? minScore.value : undefined,
}));

function rowClass(row: ProxyRow) {
  return {
    "row-selected": store.selectedKey === row.key,
    "row-dead": row.status === "dead",
  };
}

function statusVariant(s: ProxyRow["status"]) {
  switch (s) {
    case "available": return "success" as const;
    case "slow":      return "warning" as const;
    case "dead":      return "danger" as const;
    default:          return "default" as const;
  }
}

function protoLabel(p: Protocol) {
  return p.toUpperCase();
}

function scoreColor(score: number) {
  if (score >= 0.8) return "#16a34a";
  if (score >= 0.5) return "#d97706";
  return "#dc2626";
}
</script>

<template>
  <div class="proxies">
    <!-- 工具栏 -->
    <div class="toolbar">
      <div class="toolbar__group">
        <input
          v-model="search"
          class="input input--search"
          placeholder="搜索 host / key..."
        />
        <select v-model="selectedProtocol" class="input">
          <option value="">全部协议</option>
          <option value="http">HTTP</option>
          <option value="https">HTTPS</option>
          <option value="socks4">SOCKS4</option>
          <option value="socks5">SOCKS5</option>
        </select>
        <select v-model="selectedStatus" class="input">
          <option value="">全部状态</option>
          <option value="available">可用</option>
          <option value="slow">慢速</option>
          <option value="dead">失效</option>
        </select>
        <input
          v-model.number="minScore"
          type="number" min="0" max="1" step="0.1"
          class="input input--sm"
          placeholder="最低评分"
          style="width: 110px"
        />
        <button class="btn btn--primary" @click="store.fetchProxies(filter)">应用筛选</button>
        <button class="btn btn--ghost" @click="store.clearFilter()">重置</button>
      </div>
      <div class="toolbar__group toolbar__group--right">
        <button class="btn btn--ghost">批量复测</button>
        <button class="btn btn--primary">导出</button>
      </div>
    </div>

    <!-- 表格 + Drawer -->
    <div class="content">
      <div class="table-wrap">
        <table class="proxy-table">
          <thead>
            <tr>
              <th>Host : Port</th>
              <th>协议 · 匿名度</th>
              <th>延迟</th>
              <th>评分</th>
              <th>来源</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="p in store.filteredList"
              :key="p.key"
              :class="rowClass(p)"
              @click="store.selectProxy(store.selectedKey === p.key ? null : p.key)"
            >
              <td class="host-cell">
                <div class="host-cell__host">{{ p.host }}</div>
                <div class="host-cell__port">:{{ p.port }}</div>
              </td>
              <td>
                <div class="proto-wrap">
                  <Pill variant="info">{{ protoLabel(p.protocol) }}</Pill>
                  <span v-if="p.anonymity" class="anon">· {{ p.anonymity }}</span>
                </div>
              </td>
              <td class="latency-cell">
                <span v-if="p.latency !== null" class="latency">{{ p.latency }} ms</span>
                <span v-else class="latency latency--na">—</span>
              </td>
              <td>
                <div class="score-cell">
                  <div class="score-bar">
                    <div class="score-bar__fill"
                      :style="{ width: (p.score * 100) + '%', background: scoreColor(p.score) }"
                    />
                  </div>
                  <span class="score-label">{{ (p.score * 100).toFixed(0) }}</span>
                </div>
              </td>
              <td class="source-cell">
                <span class="source-name">{{ p.source }}</span>
                <span v-if="p.country" class="country-badge">{{ p.country }}</span>
              </td>
              <td>
                <Pill :variant="statusVariant(p.status)">{{ p.status }}</Pill>
              </td>
            </tr>
            <tr v-if="store.filteredList.length === 0">
              <td colspan="6" class="empty">暂无符合条件的代理</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Drawer -->
      <transition name="drawer">
        <aside v-if="store.selected" class="drawer">
          <header class="drawer__header">
            <div>
              <div class="drawer__title">{{ store.selected.host }}:{{ store.selected.port }}</div>
              <Pill :variant="statusVariant(store.selected.status)">{{ store.selected.status }}</Pill>
            </div>
            <button class="btn btn--icon" @click="store.selectProxy(null)">✕</button>
          </header>

          <div class="drawer__section">
            <h4 class="drawer__section-title">基本信息</h4>
            <div class="kv">
              <div><span class="kv__k">协议</span><span class="kv__v">{{ store.selected.protocol }}</span></div>
              <div><span class="kv__k">评分</span><span class="kv__v">{{ store.selected.score.toFixed(2) }}</span></div>
              <div><span class="kv__k">出口 IP</span><span class="kv__v">{{ store.selected.exitIp ?? "—" }}</span></div>
              <div><span class="kv__k">最近检测</span><span class="kv__v">{{ store.selected.lastCheckedAt ?? "—" }}</span></div>
            </div>
          </div>

          <div class="drawer__section">
            <h4 class="drawer__section-title">30 天历史热力图</h4>
            <div class="heatmap">
              <div
                v-for="(pt, idx) in store.selected.history30d ?? []"
                :key="idx"
                class="heatmap__cell"
                :style="{
                  background: pt.alive
                    ? (pt.latencyMs ?? 0) > 500 ? '#f59e0b' : '#22c55e'
                    : '#e5e7eb',
                  opacity: pt.alive ? 1 : 0.5,
                }"
                :title="`${pt.day} · ${pt.alive ? pt.latencyMs + 'ms' : 'dead'}`"
              />
              <div v-if="!store.selected.history30d" class="heatmap__empty">暂无历史数据</div>
            </div>
          </div>

          <div class="drawer__actions">
            <button class="btn btn--primary" @click="store.retryProxy(store.selected!.key)">立即复测</button>
            <button class="btn btn--ghost">加入收藏</button>
          </div>
        </aside>
      </transition>
    </div>
  </div>
</template>

<style scoped>
.proxies { display: flex; flex-direction: column; gap: 16px; }

.toolbar {
  background: #fff; border: 1px solid #eef0f6; border-radius: 12px;
  padding: 12px 16px; display: flex; justify-content: space-between; gap: 12px;
}
.toolbar__group { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.toolbar__group--right { margin-left: auto; }

.input {
  padding: 7px 10px; border-radius: 8px; border: 1px solid #d1d5db;
  background: #fff; font-size: 12px; color: #374151; outline: none;
}
.input:focus { border-color: #6366f1; box-shadow: 0 0 0 3px rgba(99,102,241,0.15); }
.input--search { min-width: 200px; }
.input--sm { padding: 6px 8px; width: 90px; }

.btn {
  padding: 8px 14px; border-radius: 8px; font-size: 12px; font-weight: 600;
  border: 1px solid transparent; cursor: pointer; transition: all 150ms;
}
.btn--primary { background: #4f46e5; border-color: #4f46e5; color: #fff; }
.btn--primary:hover { background: #4338ca; }
.btn--ghost { background: transparent; border-color: #d1d5db; color: #374151; }
.btn--ghost:hover { background: #f3f4f6; }
.btn--icon { padding: 4px 8px; background: transparent; border: none; cursor: pointer; color: #6b7280; font-size: 14px; }
.btn--icon:hover { color: #111827; }

.content { display: flex; gap: 16px; }
.table-wrap { flex: 1; background: #fff; border: 1px solid #eef0f6; border-radius: 12px; overflow: hidden; }

.proxy-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.proxy-table th {
  text-align: left; padding: 10px 14px;
  font-weight: 600; color: #6b7280; background: #fafbfd;
  border-bottom: 1px solid #eef0f6; font-size: 12px;
}
.proxy-table td { padding: 12px 14px; border-bottom: 1px solid #f3f4f6; color: #111827; }
.proxy-table tbody tr { cursor: pointer; transition: background 120ms; }
.proxy-table tbody tr:hover { background: #fafbfd; }
.row-selected { background: #eef2ff !important; }
.row-dead { opacity: 0.5; }

.host-cell { font-family: "SF Mono", Menlo, Consolas, monospace; }
.host-cell__host { font-weight: 600; color: #111827; }
.host-cell__port  { color: #6b7280; font-size: 12px; }

.proto-wrap { display: flex; align-items: center; gap: 6px; }
.anon { color: #6b7280; font-size: 12px; }

.latency { font-family: "SF Mono", Menlo, Consolas, monospace; font-weight: 600; }
.latency--na { color: #d1d5db; }

.score-cell { display: flex; align-items: center; gap: 8px; }
.score-bar { width: 64px; height: 6px; background: #e5e7eb; border-radius: 3px; overflow: hidden; }
.score-bar__fill { height: 100%; border-radius: 3px; }
.score-label { font-size: 11px; color: #6b7280; font-weight: 600; }

.source-cell { display: flex; flex-direction: column; gap: 2px; }
.source-name { font-size: 12px; color: #374151; }
.country-badge {
  font-size: 10px; font-weight: 600; color: #6b7280;
  display: inline-block; padding: 1px 5px; border-radius: 4px;
  background: #f3f4f6; width: fit-content;
}

.empty { text-align: center; padding: 40px; color: #9ca3af; }

/* Drawer */
.drawer {
  width: 360px; flex-shrink: 0; background: #fff;
  border: 1px solid #eef0f6; border-radius: 12px;
  padding: 20px; display: flex; flex-direction: column; gap: 18px;
}
.drawer__header { display: flex; justify-content: space-between; align-items: flex-start; }
.drawer__title { font-size: 16px; font-weight: 700; font-family: "SF Mono", Menlo, Consolas, monospace; color: #111827; }

.drawer__section { display: flex; flex-direction: column; gap: 10px; }
.drawer__section-title { margin: 0; font-size: 12px; font-weight: 700; color: #6b7280; text-transform: uppercase; letter-spacing: 0.05em; }

.kv { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.kv__k { display: block; font-size: 11px; color: #9ca3af; margin-bottom: 2px; }
.kv__v { font-size: 13px; font-weight: 500; color: #111827; }

.heatmap {
  display: grid; grid-template-columns: repeat(15, 1fr); gap: 3px;
  padding: 8px; background: #fafbfd; border-radius: 8px;
}
.heatmap__cell { height: 16px; border-radius: 3px; }
.heatmap__empty { grid-column: 1 / -1; text-align: center; color: #9ca3af; font-size: 12px; padding: 20px; }

.drawer__actions { display: flex; gap: 8px; margin-top: auto; }

/* Drawer transition */
.drawer-enter-active, .drawer-leave-active { transition: all 200ms ease; }
.drawer-enter-from, .drawer-leave-to { transform: translateX(20px); opacity: 0; }
</style>
