<script setup lang="ts">
// AppLayout —— 所有页面共享的左右两栏布局
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useOverviewStore } from "@/stores/overview";
import { useSourcesStore } from "@/stores/sources";
import { useTasksStore } from "@/stores/tasks";

const route = useRoute();
const router = useRouter();
const overview = useOverviewStore();
const sources = useSourcesStore();
const tasks = useTasksStore();

const navItems = computed(() => [
  { name: "overview",  label: "总览",       icon: "◉", badge: null as number | null },
  { name: "proxies",   label: "代理列表",   icon: "⚡", badge: overview.stats.available },
  { name: "sources",   label: "采集来源",   icon: "⇣", badge: sources.sources.length },
  { name: "tasks",     label: "检测任务",   icon: "⏱", badge: tasks.runningTasks.length || null },
  { name: "export",    label: "导出",       icon: "↗", badge: null },
  { name: "settings",  label: "设置",       icon: "⚙", badge: null },
]);

function navigate(name: string) {
  router.push({ name });
}
</script>

<template>
  <div class="app-layout">
    <!-- 左侧 -->
    <aside class="app-layout__sidebar">
      <div class="app-layout__brand">
        <div class="app-layout__logo">PF</div>
        <div>
          <div class="app-layout__brand-name">ProxyForge</div>
          <div class="app-layout__brand-sub">代理池 · 检测 · 导出</div>
        </div>
      </div>

      <nav class="app-layout__nav">
        <button
          v-for="item in navItems"
          :key="item.name"
          class="nav-item"
          :class="{ 'nav-item--active': route.name === item.name }"
          @click="navigate(item.name)"
        >
          <span class="nav-item__icon">{{ item.icon }}</span>
          <span class="nav-item__label">{{ item.label }}</span>
          <span v-if="item.badge !== null" class="nav-item__badge">{{ item.badge }}</span>
        </button>
      </nav>

      <div class="app-layout__footer">
        <div class="app-layout__status">
          <span class="dot dot--ok" />
          <span>后端在线</span>
        </div>
        <div class="app-layout__version">v1.0.0</div>
      </div>
    </aside>

    <!-- 右侧 -->
    <main class="app-layout__content">
      <div class="app-layout__topbar">
        <div class="app-layout__breadcrumb">
          <span class="breadcrumb__home">ProxyForge</span>
          <span class="breadcrumb__sep">/</span>
          <span class="breadcrumb__current">{{ (route.meta as any).title ?? "" }}</span>
        </div>
        <div class="app-layout__topbar-right">
          <span class="app-layout__time">{{ new Date().toLocaleTimeString() }}</span>
        </div>
      </div>
      <div class="app-layout__main">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </div>
    </main>
  </div>
</template>

<style scoped>
.app-layout {
  display: flex;
  height: 100vh;
  background: #fafbfd;
  color: #111827;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  overflow: hidden;
}

/* ---- Sidebar ---- */
.app-layout__sidebar {
  width: 220px;
  background: #1b2140;
  color: #e5e7eb;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}
.app-layout__brand {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 20px 16px 16px;
  border-bottom: 1px solid rgba(255,255,255,0.06);
}
.app-layout__logo {
  width: 40px; height: 40px;
  border-radius: 10px;
  background: linear-gradient(135deg, #3b82f6, #8b5cf6);
  display: flex; align-items: center; justify-content: center;
  font-weight: 800; font-size: 14px; color: #fff;
}
.app-layout__brand-name { font-weight: 700; font-size: 15px; color: #fff; }
.app-layout__brand-sub   { font-size: 11px; color: #94a3b8; }

.app-layout__nav { padding: 12px 8px; flex: 1; }
.nav-item {
  display: flex; align-items: center; gap: 10px;
  width: 100%; padding: 10px 12px;
  border: none; border-radius: 8px; background: transparent;
  color: #cbd5e1; font-size: 13px; font-weight: 500;
  cursor: pointer; text-align: left;
  margin-bottom: 2px; transition: all 150ms ease;
}
.nav-item:hover { background: rgba(255,255,255,0.05); color: #fff; }
.nav-item--active {
  background: #2d3766;
  color: #fff;
  box-shadow: inset 3px 0 0 #6366f1;
}
.nav-item__icon { font-size: 14px; width: 18px; text-align: center; }
.nav-item__label { flex: 1; }
.nav-item__badge {
  background: rgba(99, 102, 241, 0.25);
  color: #a5b4fc; font-size: 10px; font-weight: 700;
  padding: 2px 7px; border-radius: 10px; min-width: 18px; text-align: center;
}

.app-layout__footer {
  padding: 12px 16px;
  border-top: 1px solid rgba(255,255,255,0.06);
  display: flex; justify-content: space-between; align-items: center;
  font-size: 11px; color: #94a3b8;
}
.app-layout__status { display: flex; align-items: center; gap: 6px; }
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.dot--ok { background: #22c55e; box-shadow: 0 0 6px #22c55e; }

/* ---- Content ---- */
.app-layout__content {
  flex: 1; display: flex; flex-direction: column; overflow: hidden;
}
.app-layout__topbar {
  height: 56px;
  background: #ffffff;
  border-bottom: 1px solid #eef0f6;
  display: flex; align-items: center; justify-content: space-between;
  padding: 0 24px;
}
.app-layout__breadcrumb { display: flex; gap: 8px; align-items: center; font-size: 13px; }
.breadcrumb__home { color: #6b7280; font-weight: 500; }
.breadcrumb__sep { color: #d1d5db; }
.breadcrumb__current { color: #111827; font-weight: 600; }
.app-layout__topbar-right { display: flex; align-items: center; gap: 12px; color: #6b7280; font-size: 12px; }

.app-layout__main { flex: 1; overflow-y: auto; padding: 24px; }

/* ---- Transition ---- */
.fade-enter-active, .fade-leave-active { transition: opacity 180ms ease; }
.fade-enter-from,   .fade-leave-to    { opacity: 0; }
</style>
