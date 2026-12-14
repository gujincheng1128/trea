<script setup lang="ts">
// Sources —— 采集来源管理
import { computed, onMounted, ref } from "vue";
import { useSourcesStore } from "@/stores/sources";
import Pill from "@/components/Pill.vue";
import type { SourceRow } from "@/types";

const store = useSourcesStore();

onMounted(async () => {
  await store.fetchSources();
});

const showAddModal = ref(false);
const newUrl = ref("");
const newName = ref("");
const newKind = ref<SourceRow["kind"]>("text");

function statusVariant(s: SourceRow["status"]) {
  switch (s) {
    case "ok": return "success" as const;
    case "degraded": return "warning" as const;
    case "disabled": return "default" as const;
    case "error": return "danger" as const;
  }
}

function addSource() {
  if (!newUrl.value.trim()) return;
  store.addSource(newUrl.value.trim(), newName.value.trim(), newKind.value);
  newUrl.value = "";
  newName.value = "";
  showAddModal.value = false;
}

const summary = computed(() => ({
  total: store.sources.length,
  enabled: store.enabledCount,
  ok: store.okCount,
}));
</script>

<template>
  <div class="sources">
    <div class="toolbar">
      <div class="summary">
        <span class="summary__item">总来源 <b>{{ summary.total }}</b></span>
        <span class="summary__item">启用中 <b style="color:#16a34a">{{ summary.enabled }}</b></span>
        <span class="summary__item">正常 <b style="color:#2563eb">{{ summary.ok }}</b></span>
      </div>
      <div class="toolbar__right">
        <button class="btn btn--ghost">立即全量抓取</button>
        <button class="btn btn--primary" @click="showAddModal = true">+ 新增来源</button>
      </div>
    </div>

    <div class="table-wrap">
      <table class="source-table">
        <thead>
          <tr>
            <th>来源名</th>
            <th>URL</th>
            <th>类型</th>
            <th>状态</th>
            <th>最近抓取</th>
            <th>抓取条数</th>
            <th>启用</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in store.sources" :key="s.id">
            <td class="name-cell">
              <span class="dot" :class="'dot--' + s.status" />
              <span>{{ s.name }}</span>
            </td>
            <td class="url-cell">
              <a :href="s.url" target="_blank" rel="noopener">{{ s.url }}</a>
            </td>
            <td>{{ s.kind }}</td>
            <td>
              <Pill :variant="statusVariant(s.status)">{{ s.status }}</Pill>
              <div v-if="s.errorMessage" class="error-msg">{{ s.errorMessage }}</div>
            </td>
            <td>{{ s.lastFetchedAt ?? "—" }}</td>
            <td>{{ s.lastFetchCount ?? "—" }}</td>
            <td>
              <label class="switch">
                <input
                  type="checkbox"
                  :checked="s.enabled"
                  @change="store.toggleSource(s.id, ($event.target as HTMLInputElement).checked)"
                />
                <span class="switch__slider" />
              </label>
            </td>
            <td class="actions">
              <button class="btn btn--ghost btn--sm" @click="store.fetchOne(s.id)">抓取</button>
              <button class="btn btn--icon" @click="store.deleteSource(s.id)">🗑</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Add Modal -->
    <transition name="modal">
      <div v-if="showAddModal" class="modal-overlay" @click.self="showAddModal = false">
        <div class="modal">
          <header class="modal__header">
            <h3 class="modal__title">新增采集来源</h3>
            <button class="btn btn--icon" @click="showAddModal = false">✕</button>
          </header>
          <div class="modal__body">
            <label class="field">
              <span>来源名称（可选）</span>
              <input v-model="newName" class="input" placeholder="自动从 URL 推断" />
            </label>
            <label class="field">
              <span>URL</span>
              <input v-model="newUrl" class="input" placeholder="https://..." />
            </label>
            <label class="field">
              <span>类型</span>
              <select v-model="newKind" class="input">
                <option value="text">纯文本</option>
                <option value="json">JSON</option>
                <option value="html-table">HTML 表格</option>
                <option value="api">API</option>
              </select>
            </label>
          </div>
          <footer class="modal__footer">
            <button class="btn btn--ghost" @click="showAddModal = false">取消</button>
            <button class="btn btn--primary" @click="addSource">保存</button>
          </footer>
        </div>
      </div>
    </transition>
  </div>
</template>

<style scoped>
.sources { display: flex; flex-direction: column; gap: 16px; }

.toolbar {
  background: #fff; border: 1px solid #eef0f6; border-radius: 12px;
  padding: 12px 16px; display: flex; justify-content: space-between; align-items: center;
}
.summary { display: flex; gap: 16px; font-size: 13px; color: #6b7280; }
.summary__item b { color: #111827; margin-left: 4px; }
.toolbar__right { display: flex; gap: 8px; }

.table-wrap { background: #fff; border: 1px solid #eef0f6; border-radius: 12px; overflow: hidden; }
.source-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.source-table th {
  text-align: left; padding: 10px 14px; font-weight: 600; color: #6b7280;
  background: #fafbfd; border-bottom: 1px solid #eef0f6; font-size: 12px;
}
.source-table td { padding: 12px 14px; border-bottom: 1px solid #f3f4f6; color: #111827; }

.name-cell { display: flex; align-items: center; gap: 8px; font-weight: 600; }
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.dot--ok { background: #22c55e; box-shadow: 0 0 6px rgba(34,197,94,0.6); }
.dot--degraded { background: #f59e0b; }
.dot--disabled  { background: #9ca3af; }
.dot--error     { background: #ef4444; }

.url-cell a { color: #4f46e5; text-decoration: none; font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 12px; }
.url-cell a:hover { text-decoration: underline; }

.error-msg { margin-top: 4px; font-size: 11px; color: #dc2626; }

/* Switch */
.switch { position: relative; display: inline-block; width: 36px; height: 20px; }
.switch input { opacity: 0; width: 0; height: 0; }
.switch__slider {
  position: absolute; cursor: pointer;
  inset: 0; background: #d1d5db; border-radius: 20px; transition: 200ms;
}
.switch__slider::before {
  content: ""; position: absolute; height: 14px; width: 14px; left: 3px; top: 3px;
  background: #fff; border-radius: 50%; transition: 200ms;
}
.switch input:checked + .switch__slider { background: #4f46e5; }
.switch input:checked + .switch__slider::before { transform: translateX(16px); }

.actions { white-space: nowrap; }

.btn {
  padding: 7px 14px; border-radius: 8px; font-size: 12px; font-weight: 600;
  border: 1px solid transparent; cursor: pointer; transition: all 150ms;
}
.btn--primary { background: #4f46e5; border-color: #4f46e5; color: #fff; }
.btn--primary:hover { background: #4338ca; }
.btn--ghost { background: transparent; border-color: #d1d5db; color: #374151; }
.btn--ghost:hover { background: #f3f4f6; }
.btn--sm { padding: 5px 10px; font-size: 11px; }
.btn--icon { padding: 4px 8px; background: transparent; border: none; cursor: pointer; color: #6b7280; }
.btn--icon:hover { color: #dc2626; }

.input {
  padding: 8px 10px; border-radius: 8px; border: 1px solid #d1d5db;
  background: #fff; font-size: 13px; color: #374151; outline: none;
}
.input:focus { border-color: #6366f1; box-shadow: 0 0 0 3px rgba(99,102,241,0.15); }

/* Modal */
.modal-overlay {
  position: fixed; inset: 0; background: rgba(17, 24, 39, 0.5);
  display: flex; align-items: center; justify-content: center; z-index: 100;
}
.modal {
  background: #fff; border-radius: 14px; padding: 20px;
  width: 440px; max-width: 90vw; box-shadow: 0 20px 60px rgba(0,0,0,0.2);
}
.modal__header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.modal__title { margin: 0; font-size: 16px; font-weight: 700; }
.modal__body { display: flex; flex-direction: column; gap: 14px; margin-bottom: 20px; }
.field { display: flex; flex-direction: column; gap: 6px; font-size: 12px; color: #374151; }
.field .input { font-size: 13px; }
.modal__footer { display: flex; gap: 8px; justify-content: flex-end; }

.modal-enter-active, .modal-leave-active { transition: all 200ms ease; }
.modal-enter-from, .modal-leave-to { opacity: 0; }
.modal-enter-from .modal, .modal-leave-to .modal { transform: scale(0.95); }
</style>
