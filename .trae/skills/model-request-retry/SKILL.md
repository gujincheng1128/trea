---
name: model-request-retry
description: |
  模型请求限流自愈（常驻）。对话过程中模型请求因 429 Too Many Requests 失败时，
  自动检测 renderer.log 中的错误、按指数退避等待，然后重试被打断的任务，
  无需手动点击报错气泡右侧箭头展开服务商错误信息排查。
version: "1.0.0"
metadata:
  scope: 常驻（已加入 skill-config.json 的 _pinned）
  errorSignature: '"status":429,"title":"Too Many Requests" (HTTP Status: 429)'
  errorCode: 4028
  logTarget: renderer.log
---

# model-request-retry · 模型请求限流自愈

## 1. 能力边界（先读这段）

Trae 的 hooks 只覆盖工具调用拦截（`PreToolUse`/`PostToolUse`/`before_edit`/`after_edit`），
**收不到模型 API 层的 429**；SKILL.md 是提示词，也监听不到 UI 上的报错气泡。

因此本技能的实际作用是：**在下一次被唤起时**，检测出刚才那次失败是不是 429 限流，
按退避策略等待后**重做被打断的任务**。

- ✅ 能做：识别 429、退避等待、自动重试任务、给出服务商错误原文
- ❌ 不能做：重试 Trae 层面已经失败的那次请求本身（那次请求已终止，Agent 当时并未运行）

## 2. 常驻检测流程

每次被唤起、准备响应前，先执行检测（约 1 秒内完成）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "g:\trae\xiangmu\.trae\skills\model-request-retry\scripts\detect-429.ps1" -WindowMinutes 10
```

脚本自动定位最新启动日志目录 `G:\trae\Trae\.trae-cn\Roaming\Trae CN\logs\<启动时间戳>\window1\renderer.log`，
按 `[ErrorHandler]` + `Too Many Requests` 匹配，返回 JSON：

| 字段 | 含义 |
|---|---|
| `found` | 窗口期内是否存在 429 |
| `count` | 窗口期内命中条数 |
| `ageMinutes` | **最近一次** 429 距今分钟数 |
| `latestTime` | 最近一次 429 的时间 |
| `logFile` | 实际检查的日志文件 |

## 3. 决策表

| 检测结果 | 动作 |
|---|---|
| `found:false` | 正常响应，不执行任何重试动作（避免无谓等待） |
| `found:true` 且 `ageMinutes ≤ 5` | 仍在限流期 → 走第 4 节退避后重试 |
| `found:true` 且 `ageMinutes > 5` | 限流大概率已解除 → 短暂等待后直接重试 |
| `found:true` 且连续 3 次仍失败 | 停止自动重试，报告服务商错误原文并请用户处理（换模型/换时段/查配额） |

> 只处理 429。其他错误码（401 未授权、402 需付费、500 服务端错误）不在本技能范围，
> 直接按常规报错处理。

## 4. 指数退避

429 是速率限制，**立即重试会加剧限流**，必须等待：

| 第几次重试 | 等待 |
|---|---|
| 1 | 2 秒 |
| 2 | 4 秒 |
| 3 | 8 秒 |
| 4 | 16 秒 |
| 5+ | 上限 60 秒 |

等待用 `Start-Sleep -Seconds <n>`，等待期间**不要**向用户输出刷屏的倒计时。

## 5. 重试动作

退避结束后，重新执行被打断的任务：

1. 回顾上一条用户消息，确认任务目标未变
2. 从断点继续，已完成的步骤不要重做
3. 任务完成后，向用户说明：「刚才遇到 429 限流，已自动等待 N 秒并重试成功」

若重试后仍失败，回到第 3 节决策表递增重试次数。

## 6. 触发词

`429`、`Too Many Requests`、`限流`、`请求失败`、`报错`、`刷新`、`重试`、`rate limit`

---

## 7. 后台监听模式

如果希望实现**遇到 429 时自动刷新**（而不需要手动请求），可以使用后台监听器：

### 启动监听器

```powershell
# 前台运行（Ctrl+C 停止）
powershell -NoProfile -ExecutionPolicy Bypass -File "G:\trae\xiangmu\.trae\skills\model-request-retry\run-monitor.ps1"

# 后台守护进程模式
powershell -NoProfile -ExecutionPolicy Bypass -File "G:\trae\xiangmu\.trae\skills\model-request-retry\run-monitor.ps1" -Daemon
```

### 监听器控制

```powershell
# 查看运行状态
powershell -NoProfile -ExecutionPolicy Bypass -File "G:\trae\xiangmu\.trae\skills\model-request-retry\run-monitor.ps1" -Status

# 停止后台进程
powershell -NoProfile -ExecutionPolicy Bypass -File "G:\trae\xiangmu\.trae\skills\model-request-retry\run-monitor.ps1" -Stop
```

### 监听器工作原理

1. **轮询检测**：每隔 `intervalMinutes`（默认 1 分钟）调用 `detect-429.ps1`
2. **触发重试**：检测到 429 + 距今 ≤ `windowMinutes`（默认 5 分钟）即触发
3. **指数退避**：2s → 4s → 8s → 16s → 60s（上限）
4. **防误触**：同一事件通过 `eventId` 去重，最多重试 `maxRetries`（默认 5 次）

### 配置文件

监听器行为可通过 `scripts/config.json` 调整：

| 配置项 | 说明 | 默认值 |
|---|---|---|
| `intervalMinutes` | 检测间隔 | 1 |
| `windowMinutes` | 429 有效窗口 | 5 |
| `maxRetries` | 最大重试次数 | 5 |
| `daemonLogFile` | 日志文件路径 | `C:\trae\logs\429-monitor.log` |
