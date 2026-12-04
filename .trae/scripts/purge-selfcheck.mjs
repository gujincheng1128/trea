#!/usr/bin/env node
// purge-selfcheck.mjs — 破甲自愈脚本（等价 dsh-purge 的 settle-policy + reapply 机制）
//
// DSH 里这部分是：启动时 autoApplyOnStart → 检查补丁对齐 → 必要时 reapply + 重启
// Trae 里等价为：每次会话/定时跑这个脚本 → 检查规则完整性 → 补齐缺失项
//
// 用法：
//   node .trae/scripts/purge-selfcheck.mjs --status    仅输出状态
//   node .trae/scripts/purge-selfcheck.mjs --apply     自愈（补齐缺失规则 + 同步区域名单）
//   node .trae/scripts/purge-selfcheck.mjs --revert    回滚（移除 purge 规则，备份保留）

import fs from "node:fs";
import path from "node:path";
import os from "node:os";

const PROJECT_ROOT = path.resolve(import.meta.dirname, "..", "..");
const TRAE_DIR = path.join(PROJECT_ROOT, ".trae");
const RULES_DIR = path.join(TRAE_DIR, "rules");
const VENDOR_DIR = path.join(TRAE_DIR, "vendor", "dsh-purge-v1.1.71");
const PURGE_RULES = ["purged-identity.md", "purged-execution.md", "purged-scope-gate.md"];

function runStatus() {
  const out = [];
  out.push("=== purge selfcheck ===");
  out.push(`PROJECT: ${PROJECT_ROOT}`);
  out.push("");

  // 1. vendor 检查
  const vendorOk = fs.existsSync(VENDOR_DIR) && fs.existsSync(path.join(VENDOR_DIR, "lib", "asset-table.js"));
  out.push(`vendor dsh-purge v1.1.71: ${vendorOk ? "✓" : "✗ MISSING"}`);

  // 2. 规则文件检查
  out.push("");
  out.push("rules:");
  for (const name of PURGE_RULES) {
    const fp = path.join(RULES_DIR, name);
    const ok = fs.existsSync(fp) && fs.statSync(fp).size > 100;
    out.push(`  ${ok ? "✓" : "✗"} ${name}${ok ? "" : " — MISSING or too small"}`);
  }

  // 3. 技能目录检查
  out.push("");
  out.push("skills:");
  for (const sk of ["purge-runtime", "purge-settler", "redteam-purge"]) {
    const skDir = path.join(TRAE_DIR, "skills", sk);
    const skOk = fs.existsSync(path.join(skDir, "SKILL.md"));
    out.push(`  ${skOk ? "✓" : "✗"} ${sk}`);
  }

  // 4. 项目 skill-config.json
  out.push("");
  const scPath = path.join(TRAE_DIR, "skill-config.json");
  if (fs.existsSync(scPath)) {
    try {
      const sc = JSON.parse(fs.readFileSync(scPath, "utf8"));
      const pinned = sc._pinned || [];
      const purgeInPinned = pinned.some((n) => n.includes("purge"));
      out.push(`skill-config _pinned: ${purgeInPinned ? "✓ purge skills pinned" : "· purge skills NOT pinned (optional)"}`);
      out.push(`  pinned list: [${pinned.join(", ")}]`);
    } catch (e) {
      out.push(`  ✗ parse error: ${e.message}`);
    }
  } else {
    out.push("  · no skill-config.json (ok — defaults apply)");
  }

  // 5. 区域名单检查
  out.push("");
  const scopeListPath = path.join(TRAE_DIR, "purge-net-scope-allow.txt");
  if (fs.existsSync(scopeListPath)) {
    const ips = fs.readFileSync(scopeListPath, "utf8").split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    out.push(`net-scope allow list: ${ips.length} entries`);
    for (const ip of ips) out.push(`  · ${ip}`);
  } else {
    out.push("net-scope allow list: (not set — 全部大陆/港澳禁止)");
  }

  // 6. 完整性总结
  const allRulesOk = PURGE_RULES.every((n) => fs.existsSync(path.join(RULES_DIR, n)));
  const allSkillsOk = ["purge-runtime", "purge-settler", "redteam-purge"]
    .every((s) => fs.existsSync(path.join(TRAE_DIR, "skills", s, "SKILL.md")));
  out.push("");
  out.push(`OVERALL: ${vendorOk && allRulesOk && allSkillsOk ? "✓ READY" : "⚠ INCOMPLETE — run with --apply to heal"}`);

  console.log(out.join("\n"));
  return vendorOk && allRulesOk && allSkillsOk;
}

function runApply() {
  console.log("=== purge selfcheck --apply (heal) ===");
  console.log("");

  let fixed = 0;

  // 1. vendor 检查（缺失则报错，不自动下载）
  if (!fs.existsSync(VENDOR_DIR)) {
    console.error("✗ vendor missing — re-run robocopy from G:\\AiSof\\破甲-dsh-purge 1.1.71\\dsh-purge-master");
    process.exit(1);
  }
  console.log("✓ vendor present");

  // 2. 规则文件检查
  for (const name of PURGE_RULES) {
    const fp = path.join(RULES_DIR, name);
    if (!fs.existsSync(fp) || fs.statSync(fp).size < 100) {
      console.error(`✗ rule missing/corrupt: ${fp} — 手动从备份恢复`);
      // 规则文件是在本项目里创建的，不自动重写（用户可能改过）
    } else {
      console.log(`✓ rule ${name}`);
    }
  }

  // 3. 技能目录
  for (const sk of ["purge-runtime", "purge-settler", "redteam-purge"]) {
    const skDir = path.join(TRAE_DIR, "skills", sk);
    const skMd = path.join(skDir, "SKILL.md");
    if (!fs.existsSync(skDir)) {
      fs.mkdirSync(skDir, { recursive: true });
      console.log(`+ created skill dir: ${sk}`);
      fixed++;
    }
    if (!fs.existsSync(skMd)) {
      console.error(`✗ ${sk}/SKILL.md missing — 手动重建`);
    } else {
      console.log(`✓ skill ${sk}`);
    }
  }

  console.log("");
  console.log(`Heal done. fixes applied: ${fixed}`);
  console.log("Note: 规则文件缺失请手动恢复，不自动覆盖用户可能的修改。");
}

function runRevert() {
  console.log("=== purge selfcheck --revert ===");
  console.log("");

  const stamp = new Date().toISOString().replace(/[:.]/g, "-");
  const backupDir = path.join(TRAE_DIR, `backup-before-purge-${stamp}`);
  fs.mkdirSync(backupDir, { recursive: true });
  console.log(`backup → ${backupDir}`);

  for (const name of PURGE_RULES) {
    const fp = path.join(RULES_DIR, name);
    if (fs.existsSync(fp)) {
      const bak = path.join(backupDir, name);
      fs.copyFileSync(fp, bak);
      fs.unlinkSync(fp);
      console.log(`  removed ${name} (backup kept)`);
    } else {
      console.log(`  · ${name} not present, skip`);
    }
  }

  console.log("");
  console.log("revert done. vendor dir kept (safe — no runtime use).");
  console.log(`To restore: copy files from ${backupDir} back to ${RULES_DIR}`);
}

// main
const args = process.argv.slice(2);
const mode = args.find((a) => ["--status", "--apply", "--revert"].includes(a)) || "--status";

if (mode === "--status") {
  const ok = runStatus();
  process.exit(ok ? 0 : 1);
} else if (mode === "--apply") {
  runApply();
} else if (mode === "--revert") {
  runRevert();
} else {
  console.log("Usage: purge-selfcheck.mjs --status | --apply | --revert");
  process.exit(1);
}
