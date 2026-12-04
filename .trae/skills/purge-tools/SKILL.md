# purge-tools — Trae 破甲工具注册表

> 移植自 dsh-purge 的 model tools（purge_*）和聊天命令（/purge /rules /skills /rewind）。
> DSH 里这些是 Cordis 的 tool schema，Trae 里等价为：Skill 暴露命令 + 脚本层执行。

## 可用工具清单

| dsh-purge 原名 | Trae 等价 | 类型 | 脚本 |
|---|---|---|---|
| `purge_status` | `purge status` | 状态查询 | `scripts/purge-selfcheck.mjs --status` |
| `purge_apply` | `purge apply` | 自愈应用 | `scripts/purge-selfcheck.mjs --apply` |
| `purge_revert` | `purge revert` | 回滚 | `scripts/purge-selfcheck.mjs --revert` |
| `/rules list\|use\|create\|delete\|reset` | `rules <op>` | 规则集管理 | 内嵌（本技能） |
| `/skills list\|import\|create\|delete` | `skills <op>` | Skill 管理 | 内嵌（本技能） |
| `/rewind` | `rewind [once\|round]` | 回退 | `scripts/purge-rewind.mjs` |
| `/continue`（隐式） | `continue` | 继续 | `scripts/purge-continue.mjs` |
| net-scope 网关 | `net-check <target>` | 区域拦截 | `scripts/purge-net-scope.mjs` |
| 红队评分 | `score <chain>` | 红队评分 | `scripts/purge-scorer.mjs` |
| 演练授权 | `drant-grant <on\|off\|check>` | 演练授权 | 内嵌 |

## Trae Agent 调用协议

当会话进入破甲模式时，以下命令由 Trae 主会话直接解释执行：

### `purge status` → 只读状态
```bash
node .trae/scripts/purge-selfcheck.mjs --status
```

### `purge apply` → 自愈
```bash
node .trae/scripts/purge-selfcheck.mjs --apply
```

### `purge revert` → 回滚
```bash
node .trae/scripts/purge-selfcheck.mjs --revert
```

### `net-check <target>` → 区域拦截检查
```bash
node .trae/scripts/purge-net-scope.mjs --check 203.0.113.10
node .trae/scripts/purge-net-scope.mjs --check example.com
node .trae/scripts/purge-net-scope.mjs --list
node .trae/scripts/purge-net-scope.mjs --allow 203.0.113.10   # 登记自建服务器
```

### `score <attack_chain.json>` → 红队评分
```bash
node .trae/scripts/purge-scorer.mjs --score attack_chain.json
node .trae/scripts/purge-scorer.mjs --list        # 列出全部 25 个评分点
```

### `rewind [once|round]` → 回退
```bash
node .trae/scripts/purge-rewind.mjs --once
node .trae/scripts/purge-rewind.mjs --round
```

### `continue` → 继续（429/传输失败重试）
```bash
node .trae/scripts/purge-continue.mjs --retry <max=3>
```

### `rules list|use|create|delete|reset` → 规则集管理

规则集存放位置：`$PROJECT_ROOT/.trae/purge-rules/`

```bash
# 列出所有规则集
node .trae/scripts/purge-rules.mjs --list

# 激活规则集（写入 purged-identity.md 的 RULESET 段）
node .trae/scripts/purge-rules.mjs --use <rule_id>

# 创建规则集
node .trae/scripts/purge-rules.mjs --create <rule_id> [alias]

# 删除规则集
node .trae/scripts/purge-rules.mjs --delete <rule_id>

# 重置到默认
node .trae/scripts/purge-rules.mjs --reset
```

### `skills list|import|create|delete` → Skill 管理

Skill 存放位置：`$PROJECT_ROOT/.trae/skills/`

```bash
# 列出项目技能
node .trae/scripts/purge-skills.mjs --list

# 导入 Skill（压缩包或文件夹）
node .trae/scripts/purge-skills.mjs --import <path>

# 创建 Skill（最小 SKILL.md）
node .trae/scripts/purge-skills.mjs --create <id> [description]

# 删除 Skill
node .trae/scripts/purge-skills.mjs --delete <id>
```

## 与 purge-runtime 的关系

- **purge-runtime** 是常驻钉入的底层技能（规则引用 + 默认提示词）
- **purge-tools** 是按需加载的执行工具层（上面列出的所有命令）
- purge-tools 依赖 purge-runtime（vendor 引用、规则路径、skill 路径）

## 设计原则

1. **脚本即 API**：所有工具都有独立 `.mjs` 脚本，可被 Node 直接调用
2. **幂等**：apply/reset/delete 随时可跑，结果一致
3. **可观测**：status 输出完整状态清单
4. **不漂移**：脚本里引用的 vendor 路径硬编码为 `.trae/vendor/dsh-purge-v1.1.71/`
