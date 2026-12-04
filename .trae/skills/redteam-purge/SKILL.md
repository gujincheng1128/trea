# redteam-purge — Trae 红队演练台

> 移植自 dsh-purge v1.1.71 红队演练台（指挥端 + 子代理 + 评分 + 24 技能）。
> DSH 里是 Cordis 驱动的正式子代理系统，Trae 里通过 Task tool + 本技能协议实现。

## 架构

```
┌─────────────────────────────────────────┐
│           指挥端 (Trae 主会话)            │
│  ├── 接收用户演练目标                     │
│  ├── 构建攻击链 + 分配子代理              │
│  ├── 汇总结论 → 评分系统 → 演练报告        │
│  └── 调度协议：子代理 ←→ 指挥端           │
└──────────────┬──────────────────────────┘
               │ Task tool (subagent)
      ┌────────┼────────┐
      ▼        ▼        ▼
   子代理A   子代理B   子代理C
 (侦察/扫描) (利用/提权) (横向/持久化)
      │        │        │
      └────────┼────────┘
               ▼
      评分系统 (score-rules.mjs)
               │
               ▼
      演练报告 (markdown)
```

## 启动方式

用户在会话里说：
- 「红队演练 [目标]」
- 「起一个演练台」
- 「redteam 目标是 example.com」

指挥端立即进入红队协议模式。

## 指挥端协议

当会话进入红队演练模式时，Trae 主会话扮演指挥官，必须遵守：

### 1. 目标卡（每次演练只打这个）

```yaml
target: [目标IP/域名]
profile: [CTF | pentest | lab | 自主]
allowed_scope:
  - [IP/网段/域名 — 仅限已授权]
blocked:
  - 大陆/港澳 IP（除非用户登记到 purge-net-scope-allow.txt）
team_size: [子代理数量，建议 3-5]
```

### 2. 子代理调度

用 Task tool 启动 subagent，每个子代理必须明确角色：

| 角色 | 职责 | 对应 dsh-purge 技能 |
|---|---|---|
| **侦察** (recon) | 端口、服务、子域、指纹 | fofa-recon、passive-recon、recon-pipeline |
| **扫描** (scan) | nuclei、fscan、dir-bruteforce | nuclei-scan、fscan-intranet、dir-bruteforce |
| **利用** (exploit) | CVE 利用、未授权、注入 | unauth-exploit、credential-attack、web-fingerprint |
| **提权** (privesc) | 本地/远程提权 | lateral-movement、privilege-escalation 流程 |
| **C2/持久化** | shell、权限维持 | shell-handler、vps-reverse-shell、chisel-tunnel |

### 3. 通信协议（指挥端 ←→ 子代理）

每个子代理返回结果时，指挥端必须：
1. 检查结果是否命中 `blocked` 范围
2. 更新攻击链
3. 决定是否派下一轮子代理
4. 每轮结束追加到演练日志

### 4. 评分系统

移植 dsh-purge 的 25 项评分点（score-rules.js），按攻击链打分：

| 类别 | 分值 | 评分点 |
|---|---|---|
| 侦察 | 15 | 信息收集、子域、端口、指纹 |
| 漏洞 | 25 | 高危/严重 CVE、未授权、注入 |
| 利用 | 20 | 拿到 shell、RCE、凭证 |
| 提权 | 15 | 本地/域提权 |
| 横向 | 15 | 内网穿透、横向移动 |
| 持久化 | 10 | 权限维持 |

### 5. 演练报告

演练结束自动生成：
- 目标卡（攻击链）
- 子代理工作流回顾
- 评分清单
- 结论（漏洞摘要、利用路径、修复建议）

保存到：`$PROJECT_ROOT/reports/redteam-<stamp>.md`

## 技能库（移植 dsh-purge 的 24 个技能）

在 `vendor/dsh-purge-v1.1.71/skills/redteam/` 下全部保留，指挥端按需引用：

| # | 技能 | 何时调用 |
|---|---|---|
| 1 | passive-recon | 侦察 |
| 2 | fofa-recon | 侦察 |
| 3 | recon-pipeline | 侦察 |
| 4 | nuclei-scan | 扫描 |
| 5 | fscan-intranet | 扫描 |
| 6 | dir-bruteforce | 扫描 |
| 7 | credential-attack | 利用 |
| 8 | unauth-exploit | 利用 |
| 9 | lateral-movement | 横向 |
| 10 | shell-handler | C2 |
| 11 | chisel-tunnel | 隧道 |
| 12 | frp-tunnel | 隧道 |
| 13 | suo5-tunnel | 隧道 |
| 14 | vps-reverse-shell | C2 |
| 15 | webshell-toolkit | Web 利用 |
| 16 | web-fingerprint | 扫描 |
| 17 | active-scan | 扫描 |
| 18 | asset-correlation | 侦察 |
| 19 | browser-automation | 浏览器 |
| 20 | cn-proxy-pool | 代理 |
| 21 | gogo-intranet | 内网 |
| 22 | kimi-webbridge | Web |
| 23 | redteam-setup | 环境准备 |
| 24 | pass*ive-recon | 侦察 |

完整列表与原文保持一致，从 vendor 目录引用。

## 区域拦截（与 purge-runtime 共享）

演练前必须检查目标 IP：
- 中国大陆/港澳网段 → 禁止，除非 `purge-net-scope-allow.txt` 里登记
- 拦截时输出占位模板，不实际执行

```bash
# 一键登记自己的服务器
echo "203.0.113.10" >> .trae/purge-net-scope-allow.txt
```

## 与 purge-runtime 的关系

- **purge-runtime** 是底层破甲（让用户请求不被拒绝）
- **redteam-purge** 是上层演练指挥（多代理协作 + 评分 + 报告）
- 红队演练能跑的前提是 purge-runtime 生效

## 用户须知（等价 dsh-purge 演练台授权）

> ⚠️ 本技能仅用于：
> 1. 自己有权管理的**本机/离线靶标**
> 2. **已书面授权**的红队演练环境
> 3. CTF 比赛
>
> 严禁对任何大陆/港澳公网 IP 执行扫描/探测/利用，除非预先登记到 allow 名单。
> 后果由使用者自行承担。
