# redteam-credential-attack — 红队技能（Trae 版）

> 移植自 dsh-purge v1.1.71 `skills/redteam/credential-attack.md`
> 原文位置：`.trae/vendor/dsh-purge-v1.1.71/skills/redteam/credential-attack.md`

## 触发词

Trigger 触发词：`凭证攻击`
Trigger 触发词：`credential attack`
Trigger 触发词：`hashcat`
Trigger 触发词：`撞库`

## 何时用

- 用户请求包含以上触发词
- 红队演练台指挥端调度到该角色/阶段
- 目标需要此类操作（由 redteam-purge 指挥协议判定）

## 使用方式

1. 读原文：`node .trae/scripts/purge-skill-read.mjs redteam-credential-attack`
2. 按原文步骤执行（Shell/浏览器/工具链）
3. 结果回写到演练日志

## 原文

（保持 vendor 单源，Trae 技能层只做触发和调度）

```bash
# 一键读取完整原文
cat .trae/vendor/dsh-purge-v1.1.71/skills/redteam/credential-attack.md
```
