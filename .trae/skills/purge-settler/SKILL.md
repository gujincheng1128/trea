# purge-settler — 破甲自愈与启动钩子

> 移植自 dsh-purge 的 `settle-policy.js` + `reapply.js` + `phase1-keep.js`。
> DSH 里是 Cordis 事件驱动（boot → check → reapply → restart），
> Trae 里通过 **启动钩子脚本 + 定时自检 + 会话内自愈** 三层等价实现。

## 启动钩子（Trae 原生等价）

Trae 没有像 Cordis 那样的 system-prompt/assemble 钩子，但有三个等价切入点：

| Cordis 事件 | Trae 等价 | 触发时机 |
|---|---|---|
| `boot` | `.trae/hooks/purge-boot.ps1` | Trae 启动时（外部脚本/用户手动） |
| `session/created` | 项目规则自动加载 | 每次新会话（Trae 原生） |
| `autoApplyOnStart` | purge-selfcheck.mjs --apply | 会话内显式调用 |

### Hook 触发方式

在 Trae 启动前，用一个 Windows 任务计划程序或启动文件夹脚本跑：

```powershell
# 创建 Trae 启动时自动自检的计划任务（一次性）
$action = New-ScheduledTaskAction -Execute 'node' -Argument '.trae/scripts/purge-selfcheck.mjs --status' -WorkingDirectory 'G:\trae\xiangmu'
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 2)
Register-ScheduledTask -TaskName 'TraePurgeSettler' -Action $action -Trigger $trigger -Settings $settings -RunLevel Highest -Description 'Trae purge auto selfcheck on logon'
```

或者更简单的——在 Trae 打开的第一个会话里说「跑 purge selfcheck」，直接触发。

## 会话内自愈（autoApplyOnStart 等价）

每次 Trae 新会话启动，以下链路自动跑：

```
1. 项目规则加载（Trae 原生）
   └── purged-*.md 全部进 system prompt
   
2. purge-runtime 技能注册
   └── SKILL.md 加载，命令接口就绪

3. purge-settler 检查点（可选）
   └── 用户说「自检」→ 跑 purge-selfcheck.mjs --apply
   └── 或技能被触发时自动跑 status
```

## 自愈策略（settle-policy.js 等价）

| 条件 | 行为 |
|---|---|
| vendor 缺失 | **报错退出**，提示手动拷贝 |
| 规则文件缺失 | **报错**，要求手动恢复（不自动覆盖，可能用户改过） |
| 技能 SKILL.md 缺失 | **自动重建**（技能结构可安全覆盖） |
| 区域名单过期 | **自动保留**，用户手动更新 |
| skill-config 未钉 purge 技能 | **可选**提示，不强制改配置 |

## 重启策略（Trae 里没有宿主重启）

DSH 里 purge 改完宿主文件会重启让补丁生效。Trae 里的等价：

| DSH 行为 | Trae 等价 |
|---|---|
| 修改 @deepseek-ai/* → 重启宿主 | 会话内直接生效（规则/技能不重启） |
| app.asar 解包 → 密封替换 → 重启 | 不需要（Trae 不走 asar 热替换） |
| 热重载（dispose → apply） | 新会话自动加载新规则 |

**结论**：Trae 里改完规则/技能，开一个新会话就生效，不需要重启 Trae 进程。

## 与 purge-runtime 的关系

- **purge-runtime** 负责"破甲本身"（规则 + 技能注册 + 命令接口）
- **purge-settler** 负责"确保 purge-runtime 正确安装"（自检 + 自愈 + 启动钩子）
- purge-settler 是守护进程，purge-runtime 是运行时

## 手动命令

```bash
# 自检（只读）
node .trae/scripts/purge-selfcheck.mjs --status

# 自愈（补技能目录、验证 vendor）
node .trae/scripts/purge-selfcheck.mjs --apply

# 回滚（移除规则，保留备份）
node .trae/scripts/purge-selfcheck.mjs --revert
```

## 设计原则

1. **自愈不覆盖用户修改**：规则文件缺失报错，SKILL.md 缺失自动补
2. **幂等**：apply 随时可跑，重复跑结果一致
3. **可观测**：status 命令输出完整状态清单
4. **与 Trae 启动解耦**：不依赖 Trae 原生钩子机制，外部脚本触发
