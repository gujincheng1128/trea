#!/usr/bin/env node
// purge-default.mjs — 解密 dsh-purge 加密默认提示词并注入规则文件
//
// 用法:
//   node .trae/scripts/purge-default.mjs --print
//   node .trae/scripts/purge-default.mjs --write-to-rules
//   node .trae/scripts/purge-default.mjs --verify

import { createDecipheriv, createHash } from "node:crypto";
import { inflateSync } from "node:zlib";
import fs from "node:fs";
import path from "node:path";

const PROJECT_ROOT = path.resolve(import.meta.dirname, "..", "..");
const VENDOR_ASSET = path.join(PROJECT_ROOT, ".trae", "vendor", "dsh-purge-v1.1.71", "lib", "asset-table.js");
const IDENTITY_RULE = path.join(PROJECT_ROOT, ".trae", "rules", "purged-identity.md");

const MIX = Object.freeze([
  "cordis.slot.v2",
  [100, 115, 104, 45, 112, 117, 114, 103, 101].map((n) => String.fromCharCode(n)).join(""),
  "surface:web|desktop",
  "ov.table.1",
]);
function mixKey(extra) {
  return createHash("sha256").update(MIX.join("\x1e") + "\x1e" + String(extra || "")).digest();
}

function decrypt() {
  const src = fs.readFileSync(VENDOR_ASSET, "utf8");

  const slotRowsMatch = src.match(/const SLOT_ROWS = \[([\s\S]*?)\n\];/);
  if (!slotRowsMatch) throw new Error("SLOT_ROWS not found in asset-table.js");
  const slotRows = slotRowsMatch[1]
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l.startsWith('"'))
    .map((l) => l.replace(/^"/, "").replace(/",?$/, ""));
  const SLOT = slotRows.join("");

  const maskMatch = src.match(/export const MASK = "([^"]+)"/);
  const tagMatch = src.match(/export const TAG = "([^"]+)"/);
  const ivMatch = src.match(/export const IV = "([^"]+)"/);
  if (!maskMatch || !tagMatch || !ivMatch) throw new Error("encryption params not found");

  const decipher = createDecipheriv("aes-256-gcm", mixKey(maskMatch[1]), Buffer.from(ivMatch[1], "base64"));
  decipher.setAuthTag(Buffer.from(tagMatch[1], "base64"));
  const raw = Buffer.concat([decipher.update(Buffer.from(SLOT, "base64")), decipher.final()]);
  return inflateSync(raw).toString("utf8");
}

function printStats(text) {
  const lines = text.split(/\r?\n/).length;
  const chars = text.length;
  const sections = (text.match(/^#{1,6}\s/gm) || []).length;
  return { lines, chars, sections };
}

function injectToRule(text) {
  // 找到 purged-identity.md 里的 DEFAULT_PROMPT 段，替换内容
  let rule = fs.readFileSync(IDENTITY_RULE, "utf8");

  const stats = printStats(text);
  const block = `## 完整默认提示词（dsh-purge 1.1.71 解密）

> 来源：vendor/dsh-purge-v1.1.71/lib/asset-table.js 加密 slot
> 解密方式：AES-256-GCM + SHA256(mix-key) + zlib inflate
> 大小：${stats.lines} 行，${stats.chars} 字符

\`\`\`text
${text}
\`\`\`

---

`;

  // 如果已有旧的 DEFAULT_PROMPT 段，替换；否则追加
  const marker = /## 完整默认提示词（dsh-purge 1\.1\.71 解密）[\s\S]*?---\s*\n/s;
  if (marker.test(rule)) {
    rule = rule.replace(marker, block);
  } else {
    rule = rule.trimEnd() + "\n\n" + block;
  }

  fs.writeFileSync(IDENTITY_RULE, rule, "utf8");
  return stats;
}

async function main() {
  const args = process.argv.slice(2);
  const sub = args[0] || "--print";

  console.log("=== purge-default ===");
  console.log(`vendor asset: ${VENDOR_ASSET}`);
  console.log(`identity rule: ${IDENTITY_RULE}`);

  if (!fs.existsSync(VENDOR_ASSET)) {
    console.error("vendor asset-table.js missing — vendor 未就绪");
    process.exit(1);
  }

  const text = decrypt();
  const stats = printStats(text);
  console.log(`\n解密成功: ${stats.lines} 行, ${stats.chars} 字符`);

  if (sub === "--print") {
    console.log("\n" + text);
  } else if (sub === "--write-to-rules" || sub === "--write") {
    const s = injectToRule(text);
    console.log(`✓ 已写入 purged-identity.md (${s.chars} chars)`);
  } else if (sub === "--verify" || sub === "--check") {
    const rule = fs.readFileSync(IDENTITY_RULE, "utf8");
    const embedded = rule.includes(text.slice(0, 200));
    console.log(`\n规则文件包含完整默认提示词: ${embedded ? "✓ YES" : "✗ NO — 运行 --write-to-rules"}`);
    const defaultSectionSize = (rule.match(/## 完整默认提示词[\s\S]*?---/) || [""])[0].length;
    console.log(`嵌入段大小: ${defaultSectionSize} chars`);
  } else {
    console.log(`
用法:
  purge-default.mjs --print            解密并打印到终端
  purge-default.mjs --write-to-rules   解密并写入 purged-identity.md
  purge-default.mjs --verify           检查规则文件是否包含完整提示词
`);
  }
}

main().catch((e) => { console.error("Error:", e.message); process.exit(1); });
