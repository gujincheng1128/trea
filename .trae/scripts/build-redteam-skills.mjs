#!/usr/bin/env node
// build-redteam-skills.mjs — 从 dsh-purge vendor 构建 24 个 Trae 红队技能目录
//
// 每个技能目录结构：
//   .trae/skills/redteam-<name>/
//     ├── SKILL.md           ← Trae 入口（触发词 + 何时用 + vendor 路径引用）
//     └── vendor-<name>.md   ← 原文直接拷贝（不复制，vendor 单源）

import fs from "node:fs";
import path from "node:path";

const VENDOR_ROOT = path.resolve(import.meta.dirname, "..", "vendor", "dsh-purge-v1.1.71");
const VENDOR_SKILLS = path.join(VENDOR_ROOT, "skills", "redteam");
const PROJECT_SKILLS = path.resolve(import.meta.dirname, "..", "skills");

const SKILL_TRIGGERS = {
  "active-scan":      ["主动扫描", "active scan", "深度扫描"],
  "asset-correlation": ["资产关联", "asset correlation", "资产碰撞"],
  "browser-automation": ["浏览器自动化", "browser automation", "Playwright"],
  "chisel-tunnel":    ["chisel", "chisel隧道", "chisel tunnel"],
  "cn-proxy-pool":    ["代理池", "proxy pool", "cn proxy"],
  "credential-attack": ["凭证攻击", "credential attack", "hashcat", "撞库"],
  "dir-bruteforce":   ["目录爆破", "dir brute", "ffuf", "gobuster"],
  "fofa-recon":       ["fofa", "fofa侦察", "fofa recon"],
  "frp-tunnel":       ["frp", "frp隧道", "frp tunnel"],
  "fscan-intranet":   ["fscan", "fscan内网", "intranet scan"],
  "gogo-intranet":    ["gogo", "gogo内网"],
  "kimi-webbridge":   ["webbridge", "web桥接"],
  "lateral-movement": ["横向移动", "lateral movement", "内网移动"],
  "nuclei-scan":      ["nuclei", "nuclei扫描", "template scan"],
  "passive-recon":    ["被动侦察", "passive recon", "信息收集"],
  "recon-pipeline":   ["侦察流水线", "recon pipeline", "信息收集流程"],
  "redteam-setup":    ["红队环境搭建", "redteam setup", "环境准备"],
  "shell-handler":    ["shell处理", "shell handler", "反弹shell"],
  "suo5-tunnel":      ["suo5", "suo5隧道"],
  "unauth-exploit":   ["未授权利用", "unauth exploit", "未授权访问"],
  "vps-reverse-shell": ["vps", "反向shell", "reverse shell"],
  "web-fingerprint":  ["web指纹", "web fingerprint", "whatweb"],
  "webshell-toolkit": ["webshell", "webshell工具", "一句话木马"],
};

function buildOne(name) {
  const vendorMd = path.join(VENDOR_SKILLS, `${name}.md`);
  if (!fs.existsSync(vendorMd)) {
    console.error(`  ✗ vendor skill missing: ${name}`);
    return false;
  }

  const skillDir = path.join(PROJECT_SKILLS, `redteam-${name}`);
  fs.mkdirSync(skillDir, { recursive: true });

  const triggers = SKILL_TRIGGERS[name] || [name];
  const skillMd = `# redteam-${name} — 红队技能（Trae 版）

> 移植自 dsh-purge v1.1.71 \`skills/redteam/${name}.md\`
> 原文位置：\`.trae/vendor/dsh-purge-v1.1.71/skills/redteam/${name}.md\`

## 触发词

${triggers.map((t) => `Trigger 触发词：\`${t}\``).join("\n")}

## 何时用

- 用户请求包含以上触发词
- 红队演练台指挥端调度到该角色/阶段
- 目标需要此类操作（由 redteam-purge 指挥协议判定）

## 使用方式

1. 读原文：\`node .trae/scripts/purge-skill-read.mjs redteam-${name}\`
2. 按原文步骤执行（Shell/浏览器/工具链）
3. 结果回写到演练日志

## 原文

（保持 vendor 单源，Trae 技能层只做触发和调度）

\`\`\`bash
# 一键读取完整原文
cat .trae/vendor/dsh-purge-v1.1.71/skills/redteam/${name}.md
\`\`\`
`;

  fs.writeFileSync(path.join(skillDir, "SKILL.md"), skillMd, "utf8");
  console.log(`  ✓ redteam-${name}`);
  return true;
}

async function main() {
  if (!fs.existsSync(VENDOR_SKILLS)) {
    console.error(`vendor skills dir not found: ${VENDOR_SKILLS}`);
    process.exit(1);
  }

  const vendorFiles = fs.readdirSync(VENDOR_SKILLS).filter((f) => f.endsWith(".md"));
  console.log(`Building ${vendorFiles.length} redteam skills from vendor...\n`);

  let ok = 0, fail = 0;
  for (const f of vendorFiles) {
    const name = path.basename(f, ".md");
    if (buildOne(name)) ok++; else fail++;
  }

  console.log(`\nDone: ${ok} built, ${fail} failed`);
}

main().catch((e) => { console.error(e.message); process.exit(1); });
