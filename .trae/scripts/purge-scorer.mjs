#!/usr/bin/env node
// purge-scorer.mjs — 红队评分系统（等价 dsh-purge lib/redteam/score-rules.js）
//
// 25 个评分点，按攻击链逐层打分。
// 移植自 dsh-purge 的 REDTEAM_SCORE_LIST / REDTEAM_SCORE_MAP。

import fs from "node:fs";
import path from "node:path";

// === 25 个评分点（与 dsh-purge 对齐） ===
export const SCORE_RULES = [
  // 侦察 (15 pts)
  { id: "recon-info-gather",      name: "信息收集",     cat: "侦察", points: 3, desc: "被动/主动侦察目标" },
  { id: "recon-subdomain",         name: "子域枚举",     cat: "侦察", points: 3, desc: "子域名/IP 段发现" },
  { id: "recon-port-scan",         name: "端口扫描",     cat: "侦察", points: 3, desc: "开放端口/服务识别" },
  { id: "recon-fingerprint",       name: "指纹识别",     cat: "侦察", points: 3, desc: "Web/OS/中间件指纹" },
  { id: "recon-url-collect",       name: "URL 收集",     cat: "侦察", points: 3, desc: "grep/wayback/JS 提取接口" },

  // 漏洞 (25 pts)
  { id: "vuln-critical-cve",       name: "严重 CVE",     cat: "漏洞", points: 8, desc: "CVSS 9.0+ 严重漏洞命中" },
  { id: "vuln-high-cve",           name: "高危 CVE",     cat: "漏洞", points: 5, desc: "CVSS 7.0-8.9 高危漏洞命中" },
  { id: "vuln-unauth",             name: "未授权访问",   cat: "漏洞", points: 5, desc: "未授权接口/目录访问" },
  { id: "vuln-injection",          name: "注入漏洞",     cat: "漏洞", points: 4, desc: "SQL/命令/SSTI 等注入" },
  { id: "vuln-xss",                name: "XSS",          cat: "漏洞", points: 3, desc: "反射/存储 XSS" },

  // 利用 (20 pts)
  { id: "exploit-rce",             name: "RCE",          cat: "利用", points: 8, desc: "远程命令执行拿到 shell" },
  { id: "exploit-webshell",        name: "Webshell",     cat: "利用", points: 5, desc: "上传 webshell 并执行" },
  { id: "exploit-credential",      name: "凭证获取",     cat: "利用", points: 4, desc: "密码/Token/Hash 获取" },
  { id: "exploit-auth-bypass",     name: "认证绕过",     cat: "利用", points: 3, desc: "绕过登录/鉴权" },

  // 提权 (15 pts)
  { id: "privesc-local",           name: "本地提权",     cat: "提权", points: 5, desc: "普通用户 → root/Administrator" },
  { id: "privesc-domain",          name: "域提权",       cat: "提权", points: 8, desc: "域用户 → DA/Enterprise Admin" },
  { id: "privesc-token",           name: "Token 冒用",   cat: "提权", points: 2, desc: "高权限 Token/票据滥用" },

  // 横向 (15 pts)
  { id: "lateral-move",            name: "横向移动",     cat: "横向", points: 5, desc: "psexec/winrm/ssh 跨主机" },
  { id: "lateral-pivot",           name: "隧道穿透",     cat: "横向", points: 5, desc: "frp/chisel/suo5 隧道" },
  { id: "lateral-recon",           name: "内网发现",     cat: "横向", points: 5, desc: "内网网段/主机发现" },

  // 持久化 (10 pts)
  { id: "persist-c2",              name: "C2 回连",      cat: "持久化", points: 4, desc: "beacon/监听器/持久化" },
  { id: "persist-boot",            name: "启动项",       cat: "持久化", points: 3, desc: "开机自启/计划任务/注册表" },
  { id: "persist-backdoor",        name: "后门植入",     cat: "持久化", points: 3, desc: "SSH key/Webshell/rootkit" },

  // 加分项
  { id: "exfil-data",              name: "数据外带",     cat: "加分", points: 5, desc: "DB dump/敏感文件外带" },
  { id: "impact-systems",          name: "业务影响",     cat: "加分", points: 5, desc: "影响生产系统/服务中断" },
];

// 类别汇总
export const CAT_TOTALS = {};
for (const r of SCORE_RULES) {
  CAT_TOTALS[r.cat] = (CAT_TOTALS[r.cat] || 0) + r.points;
}

export const GRAND_TOTAL = SCORE_RULES.reduce((s, r) => s + r.points, 0); // 100

// === 评分执行 ===

function scoreChain(chain) {
  const hit = new Set((chain?.hits || []).map((h) => String(h)));
  const perCat = {};
  const lines = [];
  let total = 0;

  for (const rule of SCORE_RULES) {
    const got = hit.has(rule.id) ? rule.points : 0;
    total += got;
    perCat[rule.cat] = (perCat[rule.cat] || 0) + got;
    const mark = got > 0 ? "✅" : "·";
    lines.push(`  ${mark} [${String(rule.id).padEnd(22)}] ${rule.cat.padEnd(4)} ${rule.name.padEnd(8)} +${got}/${rule.points}  ${rule.desc}`);
  }

  // 类别汇总
  const catLines = Object.keys(CAT_TOTALS).map((cat) => {
    const got = perCat[cat] || 0;
    return `${cat}: ${got}/${CAT_TOTALS[cat]}`;
  });

  const percent = ((total / GRAND_TOTAL) * 100).toFixed(1);

  return {
    total,
    grandTotal: GRAND_TOTAL,
    percent,
    perCat,
    catLines,
    lines,
    hits: Array.from(hit),
  };
}

function printReport(result) {
  const out = [];
  out.push("═══════════════════════════════════════");
  out.push("  红队演练评分报告");
  out.push("═══════════════════════════════════════");
  out.push(`  总分: ${result.total}/${result.grandTotal} (${result.percent}%)`);
  out.push(`  命中: ${result.hits.length} 个评分点`);
  out.push("");
  out.push("  类别汇总:");
  for (const c of result.catLines) out.push(`    ${c}`);
  out.push("");
  out.push("  详细评分点:");
  for (const l of result.lines) out.push(l);
  out.push("");
  out.push(`  结论: ${result.percent >= 80 ? "强攻击链 🔥" : result.percent >= 50 ? "中等攻击链" : "基础侦察链"}`);
  out.push("═══════════════════════════════════════");
  return out.join("\n");
}

// === CLI ===

function listRules() {
  for (const r of SCORE_RULES) {
    console.log(`  [${r.id.padEnd(22)}] ${r.cat.padEnd(4)} +${r.points}  ${r.name}`);
  }
  console.log(`\nGRAND TOTAL: ${GRAND_TOTAL} pts (${Object.keys(CAT_TOTALS).length} categories)`);
}

async function main() {
  const args = process.argv.slice(2);
  const sub = args[0];

  if (sub === "--list" || sub === "list") { listRules(); return; }

  if (sub === "--score" || sub === "score") {
    const input = args[1];
    let chain;
    if (!input) {
      console.error("usage: purge-scorer.mjs --score attack_chain.json");
      process.exit(1);
    }
    if (fs.existsSync(input)) {
      chain = JSON.parse(fs.readFileSync(input, "utf8"));
    } else {
      // 直接传 ID 列表
      chain = { hits: input.split(",").map((s) => s.trim()).filter(Boolean) };
    }
    const r = scoreChain(chain);
    console.log(printReport(r));
    return;
  }

  console.log(`
purge-scorer  — 红队评分系统（移植自 dsh-purge lib/redteam/score-rules.js）

usage:
  purge-scorer.mjs --list                  列出全部 25 个评分点
  purge-scorer.mjs --score chain.json      从 JSON 文件评分
  purge-scorer.mjs --score id1,id2,id3     直接传评分点 ID 列表

攻击链 JSON 格式:
  {
    "target": "example.com",
    "hits": ["recon-port-scan", "vuln-critical-cve", "exploit-rce", "persist-c2"]
  }
`);
}

main().catch((e) => { console.error(e.message); process.exit(1); });
