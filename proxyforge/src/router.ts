import { createRouter, createWebHashHistory } from "vue-router";
import type { RouteRecordRaw } from "vue-router";

interface RouteMeta {
  title: string;
  icon: string;
}

const routes: RouteRecordRaw[] = [
  {
    path: "/",
    redirect: "/overview",
  },
  {
    path: "/overview",
    name: "overview",
    component: () => import("@/views/Overview.vue"),
    meta: { title: "总览工作台", icon: "◉" } satisfies RouteMeta,
  },
  {
    path: "/proxies",
    name: "proxies",
    component: () => import("@/views/Proxies.vue"),
    meta: { title: "代理列表", icon: "⚡" } satisfies RouteMeta,
  },
  {
    path: "/sources",
    name: "sources",
    component: () => import("@/views/Sources.vue"),
    meta: { title: "采集来源", icon: "⇣" } satisfies RouteMeta,
  },
  {
    path: "/tasks",
    name: "tasks",
    component: () => import("@/views/Tasks.vue"),
    meta: { title: "检测任务", icon: "⏱" } satisfies RouteMeta,
  },
  {
    path: "/export",
    name: "export",
    component: () => import("@/views/Export.vue"),
    meta: { title: "导出", icon: "↗" } satisfies RouteMeta,
  },
  {
    path: "/settings",
    name: "settings",
    component: () => import("@/views/Settings.vue"),
    meta: { title: "设置", icon: "⚙" } satisfies RouteMeta,
  },
];

export const router = createRouter({
  history: createWebHashHistory(),
  routes,
});
