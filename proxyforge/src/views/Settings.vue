<script setup lang="ts">
// Settings —— 设置
import { onMounted } from "vue";
import { useSettingsStore } from "@/stores/settings";

const store = useSettingsStore();

onMounted(async () => {
  await store.load();
});

const groups = [
  { key: "checking",  label: "检测策略",   icon: "🎯" },
  { key: "scraping",  label: "采集调度",   icon: "⇣" },
  { key: "scheduler", label: "定时计划",   icon: "⏱" },
  { key: "security",  label: "安全边界",   icon: "🔒" },
  { key: "gui",       label: "界面偏好",   icon: "🎨" },
] as const;

function update(section: typeof groups[number]["key"], key: string, value: unknown) {
  store.update(section as never, { [key]: value } as never);
}

const desc = {
  checking: {
    timeoutSecs: "单次连通性检查的超时时间（秒）",
    concurrency: "最大并发检查数，受 CPU / 网络带宽限制",
    anonymityUrl: "用于检测代理匿名度的目标 URL（应返回出口 IP）",
    checkUrl: "用于检测连通性的目标 URL（应返回纯文本 IP）",
    minScore: "判定为可用的最低评分阈值（0.0 - 1.0）",
  },
  scraping: {
    concurrency: "同时抓取的来源数量",
    timeoutSecs: "单个来源抓取超时时间（秒）",
    userAgent: "发送给代理源的 HTTP User-Agent",
    retries: "抓取失败后的重试次数",
  },
  scheduler: {
    defaultScrapeCron: "默认抓取周期（cron 表达式）",
    defaultCheckCron: "默认检测周期（cron 表达式）",
    enabled: "是否启用定时调度器",
  },
  security: {
    blockPrivateIps: "自动屏蔽内网 / 私有 IP 代理",
    maskCredentialsInLogs: "在日志中遮罩用户凭据",
    sandboxSources: "在隔离环境中执行第三方来源",
  },
  gui: {
    autoScrapeOnStart: "启动应用时自动执行一次全量抓取",
    maxLogLines: "内存中保留的日志行数上限",
    theme: "界面主题风格",
    exportDir: "代理导出文件的默认保存目录（相对路径或绝对路径）",
  },
};
</script>

<template>
  <div class="settings">
    <!-- 顶部操作栏 -->
    <div class="settings__toolbar">
      <div class="settings__title">应用设置</div>
      <div class="settings__actions">
        <span v-if="store.dirty" class="dirty-badge">有未保存的更改</span>
        <button class="btn btn--ghost" @click="store.reset()">恢复默认</button>
        <button class="btn btn--primary" :disabled="store.loading" @click="store.save()">保存</button>
      </div>
    </div>

    <!-- 分组卡片 -->
    <div class="group-list">
      <section v-for="g in groups" :key="g.key" class="group-card">
        <header class="group-card__head">
          <span class="group-card__icon">{{ g.icon }}</span>
          <span class="group-card__title">{{ g.label }}</span>
        </header>

        <div class="group-card__body">
          <!-- Switch 类设置（bool） -->
          <template v-if="g.key === 'security'">
            <SettingRow
              v-for="key in (['blockPrivateIps', 'maskCredentialsInLogs', 'sandboxSources'] as const)"
              :key="key"
              :label="descriptions.security[key]"
              :desc="(desc.security as Record<string, string>)[key] ?? ''"
            >
              <label class="switch">
                <input
                  type="checkbox"
                  :checked="store.config.security[key]"
                  @change="update('security', key, ($event.target as HTMLInputElement).checked)"
                />
                <span class="switch__slider" />
              </label>
            </SettingRow>
          </template>

          <template v-if="g.key === 'scheduler'">
            <SettingRow
              label="启用调度器"
              :desc="desc.scheduler.enabled"
            >
              <label class="switch">
                <input
                  type="checkbox"
                  :checked="store.config.scheduler.enabled"
                  @change="update('scheduler', 'enabled', ($event.target as HTMLInputElement).checked)"
                />
                <span class="switch__slider" />
              </label>
            </SettingRow>
            <SettingRow label="抓取 Cron" :desc="desc.scheduler.defaultScrapeCron">
              <input
                class="input input--mono"
                :value="store.config.scheduler.defaultScrapeCron"
                @input="update('scheduler', 'defaultScrapeCron', ($event.target as HTMLInputElement).value)"
              />
            </SettingRow>
            <SettingRow label="检测 Cron" :desc="desc.scheduler.defaultCheckCron">
              <input
                class="input input--mono"
                :value="store.config.scheduler.defaultCheckCron"
                @input="update('scheduler', 'defaultCheckCron', ($event.target as HTMLInputElement).value)"
              />
            </SettingRow>
          </template>

          <template v-if="g.key === 'checking'">
            <SettingRow label="超时（秒）" :desc="desc.checking.timeoutSecs">
              <input
                type="number" min="1" max="300"
                class="input input--sm"
                :value="store.config.checking.timeoutSecs"
                @input="update('checking', 'timeoutSecs', Number(($event.target as HTMLInputElement).value))"
              />
            </SettingRow>
            <SettingRow label="并发数" :desc="desc.checking.concurrency">
              <input
                type="number" min="1" max="1024"
                class="input input--sm"
                :value="store.config.checking.concurrency"
                @input="update('checking', 'concurrency', Number(($event.target as HTMLInputElement).value))"
              />
            </SettingRow>
            <SettingRow label="最低评分" :desc="desc.checking.minScore">
              <input
                type="number" min="0" max="1" step="0.05"
                class="input input--sm"
                :value="store.config.checking.minScore"
                @input="update('checking', 'minScore', Number(($event.target as HTMLInputElement).value))"
              />
            </SettingRow>
            <SettingRow label="连通性 URL" :desc="desc.checking.checkUrl">
              <input
                class="input"
                :value="store.config.checking.checkUrl"
                @input="update('checking', 'checkUrl', ($event.target as HTMLInputElement).value)"
              />
            </SettingRow>
            <SettingRow label="匿名度 URL" :desc="desc.checking.anonymityUrl">
              <input
                class="input"
                :value="store.config.checking.anonymityUrl"
                @input="update('checking', 'anonymityUrl', ($event.target as HTMLInputElement).value)"
              />
            </SettingRow>
          </template>

          <template v-if="g.key === 'scraping'">
            <SettingRow label="并发数" :desc="desc.scraping.concurrency">
              <input
                type="number" min="1" max="100"
                class="input input--sm"
                :value="store.config.scraping.concurrency"
                @input="update('scraping', 'concurrency', Number(($event.target as HTMLInputElement).value))"
              />
            </SettingRow>
            <SettingRow label="超时（秒）" :desc="desc.scraping.timeoutSecs">
              <input
                type="number" min="1" max="120"
                class="input input--sm"
                :value="store.config.scraping.timeoutSecs"
                @input="update('scraping', 'timeoutSecs', Number(($event.target as HTMLInputElement).value))"
              />
            </SettingRow>
            <SettingRow label="重试次数" :desc="desc.scraping.retries">
              <input
                type="number" min="0" max="10"
                class="input input--sm"
                :value="store.config.scraping.retries"
                @input="update('scraping', 'retries', Number(($event.target as HTMLInputElement).value))"
              />
            </SettingRow>
            <SettingRow label="User-Agent" :desc="desc.scraping.userAgent">
              <input
                class="input"
                :value="store.config.scraping.userAgent"
                @input="update('scraping', 'userAgent', ($event.target as HTMLInputElement).value)"
              />
            </SettingRow>
          </template>

          <template v-if="g.key === 'gui'">
            <SettingRow label="启动时自动抓取" :desc="desc.gui.autoScrapeOnStart">
              <label class="switch">
                <input
                  type="checkbox"
                  :checked="store.config.gui.autoScrapeOnStart"
                  @change="update('gui', 'autoScrapeOnStart', ($event.target as HTMLInputElement).checked)"
                />
                <span class="switch__slider" />
              </label>
            </SettingRow>
            <SettingRow label="日志保留行数" :desc="desc.gui.maxLogLines">
              <input
                type="number" min="100" max="100000" step="100"
                class="input input--sm"
                :value="store.config.gui.maxLogLines"
                @input="update('gui', 'maxLogLines', Number(($event.target as HTMLInputElement).value))"
              />
            </SettingRow>
            <SettingRow label="主题" :desc="desc.gui.theme">
              <select
                class="input input--sm"
                :value="store.config.gui.theme"
                @change="update('gui', 'theme', ($event.target as HTMLSelectElement).value)"
              >
                <option value="dark">深色</option>
                <option value="light">浅色</option>
                <option value="system">跟随系统</option>
              </select>
            </SettingRow>
            <SettingRow label="导出默认目录" :desc="desc.gui.exportDir">
              <input
                class="input"
                :value="store.config.gui.exportDir"
                @input="update('gui', 'exportDir', ($event.target as HTMLInputElement).value)"
                placeholder="exports"
              />
            </SettingRow>
          </template>
        </div>
      </section>
    </div>
  </div>
</template>

<script lang="ts">
import { h, defineComponent } from "vue";

// 轻量 SettingRow 组件
const SettingRow = defineComponent({
  props: {
    label: String,
    desc: String,
  },
  setup(props, { slots }) {
    return () =>
      h("div", { class: "setting-row" }, [
        h("div", { class: "setting-row__meta" }, [
          h("div", { class: "setting-row__label" }, props.label),
          props.desc ? h("div", { class: "setting-row__desc" }, props.desc) : null,
        ]),
        h("div", { class: "setting-row__control" }, slots["default"]?.()),
      ]);
  },
});

export default {
  components: { SettingRow },
  data() {
    return {
      descriptions: {
        security: {
          blockPrivateIps: "屏蔽私网 IP",
          maskCredentialsInLogs: "日志遮罩凭据",
          sandboxSources: "沙箱化来源",
        },
      },
    };
  },
};
</script>

<style scoped>
.settings { display: flex; flex-direction: column; gap: 20px; max-width: 900px; }

.settings__toolbar {
  background: #fff; border: 1px solid #eef0f6; border-radius: 12px;
  padding: 16px 20px; display: flex; justify-content: space-between; align-items: center;
}
.settings__title { font-size: 16px; font-weight: 700; color: #111827; }
.settings__actions { display: flex; gap: 10px; align-items: center; }
.dirty-badge { font-size: 11px; color: #d97706; background: rgba(245,158,11,0.1); padding: 4px 10px; border-radius: 10px; font-weight: 600; }

.btn {
  padding: 8px 16px; border-radius: 8px; font-size: 12px; font-weight: 600;
  border: 1px solid transparent; cursor: pointer; transition: all 150ms;
}
.btn--primary { background: #4f46e5; border-color: #4f46e5; color: #fff; }
.btn--primary:hover:not(:disabled) { background: #4338ca; }
.btn--primary:disabled { opacity: 0.5; cursor: not-allowed; }
.btn--ghost { background: transparent; border-color: #d1d5db; color: #374151; }
.btn--ghost:hover { background: #f3f4f6; }

.group-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }

.group-card {
  background: #fff; border: 1px solid #eef0f6; border-radius: 12px;
  padding: 18px 20px; display: flex; flex-direction: column; gap: 14px;
}
.group-card__head { display: flex; gap: 10px; align-items: center; padding-bottom: 12px; border-bottom: 1px solid #f3f4f6; }
.group-card__icon { font-size: 18px; }
.group-card__title { font-weight: 700; font-size: 14px; color: #111827; }
.group-card__body { display: flex; flex-direction: column; gap: 14px; }

/* SettingRow (渲染函数 + 样式) */
:deep(.setting-row) {
  display: flex; justify-content: space-between; align-items: center; gap: 16px;
}
:deep(.setting-row__meta) { flex: 1; }
:deep(.setting-row__label) { font-size: 13px; font-weight: 600; color: #111827; }
:deep(.setting-row__desc) { font-size: 11px; color: #9ca3af; margin-top: 2px; }
:deep(.setting-row__control) { flex-shrink: 0; }

.input {
  padding: 8px 12px; border-radius: 8px; border: 1px solid #d1d5db;
  background: #fff; font-size: 13px; color: #374151; outline: none; width: 100%;
}
.input:focus { border-color: #6366f1; box-shadow: 0 0 0 3px rgba(99,102,241,0.15); }
.input--sm { max-width: 120px; }
.input--mono { font-family: "SF Mono", Menlo, Consolas, monospace; }

/* Switch */
.switch { position: relative; display: inline-block; width: 40px; height: 22px; }
.switch input { opacity: 0; width: 0; height: 0; }
.switch__slider {
  position: absolute; cursor: pointer; inset: 0;
  background: #d1d5db; border-radius: 22px; transition: 200ms;
}
.switch__slider::before {
  content: ""; position: absolute; height: 16px; width: 16px; left: 3px; top: 3px;
  background: #fff; border-radius: 50%; transition: 200ms;
}
.switch input:checked + .switch__slider { background: #4f46e5; }
.switch input:checked + .switch__slider::before { transform: translateX(18px); }
</style>
