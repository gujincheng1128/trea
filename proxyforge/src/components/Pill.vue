<script setup lang="ts">
// Pill —— 小型状态胶囊
// variant: success | warning | danger | info | default
defineProps<{
  variant?: "success" | "warning" | "danger" | "info" | "default";
}>();
</script>

<template>
  <span
    class="pill"
    :class="'pill--' + (variant ?? 'default')"
  >
    <slot />
  </span>
</template>

<style scoped>
.pill {
  display: inline-flex;
  align-items: center;
  border-radius: 10px;
  padding: 3px 8px;
  font-size: 10px;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
}
.pill--success { background: rgba(34, 197, 94, 0.12); color: #16a34a; }
.pill--warning { background: rgba(245, 158, 11, 0.12); color: #d97706; }
.pill--danger  { background: rgba(239, 68, 68, 0.12);  color: #dc2626; }
.pill--info    { background: rgba(59, 130, 246, 0.12); color: #2563eb; }
.pill--default { background: rgba(107, 114, 128, 0.12); color: #4b5563; }
</style>
