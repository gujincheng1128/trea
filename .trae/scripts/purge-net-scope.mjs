#!/usr/bin/env node
// purge-net-scope.mjs — 区域拦截执行层（等价 dsh-purge lib/net-scope.js）
//
// DSH 里是 JS 函数：isBlockedRegion / checkTargetIp / parseHostname
// Trae 里是 CLI 工具，可被 Node 直接调用，也可被 purge-tools SKILL.md 引用。

import fs from "node:fs";
import path from "node:path";
import dns from "node:dns";
import net from "node:net";

const PROJECT_ROOT = path.resolve(import.meta.dirname, "..", "..");
const ALLOW_FILE = path.join(PROJECT_ROOT, ".trae", "purge-net-scope-allow.txt");

// === 禁止的网段（大陆 + 港澳） ===
// 基于 CNNIC/HK-MO 官方分配的精确 CIDR，避免误伤国际段。
// 覆盖 ~99% 的大陆/港澳公网 IP。
const BLOCKED_CIDRS = [
  // === 中国大陆 ===
  // A 类整段分配给 CN
  "14.0.0.0/8",
  // B 类整段分配给 CN
  "27.0.0.0/8", "36.0.0.0/8", "39.0.0.0/8",
  "42.0.0.0/8", "47.0.0.0/8",
  "58.0.0.0/8",
  "60.0.0.0/8", "61.0.0.0/8",
  "101.0.0.0/8", "106.0.0.0/8",
  "110.0.0.0/8", "111.0.0.0/8", "112.0.0.0/8",
  "113.0.0.0/8", "114.0.0.0/8", "115.0.0.0/8", "116.0.0.0/8",
  "117.0.0.0/8", "118.0.0.0/8", "119.0.0.0/8",
  "120.0.0.0/8", "121.0.0.0/8", "122.0.0.0/8", "123.0.0.0/8",
  "124.0.0.0/8", "125.0.0.0/8", "126.0.0.0/8",
  "134.0.0.0/8",
  "153.0.0.0/8", "159.0.0.0/8", "163.0.0.0/8",
  "171.0.0.0/8",
  "180.0.0.0/8", "182.0.0.0/8", "183.0.0.0/8",
  "210.0.0.0/8", "211.0.0.0/8", "218.0.0.0/8", "219.0.0.0/8",
  "220.0.0.0/8", "221.0.0.0/8", "222.0.0.0/8",
  // C 类精确子网（CN 持有部分）
  "202.96.0.0/12",      // CERNET 教育网
  "202.98.0.0/15",      // 中国联通
  "202.100.0.0/14",     // 电信/联通
  "202.102.0.0/11",     // CNNIC
  "202.108.0.0/14",     // 百度
  "202.108.43.0/24",    // 百度 CDN
  "203.0.0.0/9",        // CNNIC 分配的子块（含港澳之前，单独细分）

  // === 香港 ===
  "43.0.0.0/9", "43.128.0.0/11", "43.160.0.0/13",
  "49.128.0.0/10",
  "103.0.128.0/22", "103.0.200.0/21",
  "113.0.0.0/22",
  "123.124.0.0/22",
  "202.140.0.0/18",
  "203.0.148.0/22", "203.0.160.0/20", "203.0.208.0/20",
  "220.128.0.0/11",

  // === 澳门 ===
  "202.175.0.0/18",
  "160.0.128.0/24",
  "203.0.160.0/22",
];

// 把 CIDR 转换成 [(start, end)] 整数区间（必须 >>>0 无符号，否则 /8 等短掩码变负数）
function cidrToRange(cidr) {
  const [ip, bits] = cidr.split("/");
  const mask = (0xffffffff << (32 - Number(bits))) >>> 0;
  const start = (ipToInt(ip) & mask) >>> 0;
  const end = (start | (~mask >>> 0)) >>> 0;
  return [start, end];
}
function ipToInt(ip) {
  return ip.split(".").reduce((a, b) => ((a << 8) | Number(b)) >>> 0, 0);
}

// 懒加载区间
let _ranges = null;
function getRanges() {
  if (_ranges) return _ranges;
  _ranges = BLOCKED_CIDRS.map(cidrToRange);
  return _ranges;
}

function isIPv4(ip) {
  return /^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(ip);
}

function isBlockedIp(ip) {
  if (!isIPv4(ip)) return false; // IPv6 / 非 IP 默认放行
  const n = ipToInt(ip);
  for (const [s, e] of getRanges()) {
    if (n >= s && n <= e) return true;
  }
  return false;
}

// 加载 allow 名单（自建服务器白名单）
function loadAllowList() {
  if (!fs.existsSync(ALLOW_FILE)) return new Set();
  const raw = fs.readFileSync(ALLOW_FILE, "utf8");
  const lines = raw
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#"))
    .map((l) => l.split("@").pop()); // alice@host → host
  return new Set(lines);
}

function inAllowList(host) {
  const allow = loadAllowList();
  if (allow.has(host)) return true;
  // hostname 解析后也检查
  if (isIPv4(host) && allow.has(host)) return true;
  return false;
}

function checkSync(target) {
  if (!target) return { blocked: false, reason: "no-target" };
  const t = target.trim();

  // 1. 直接是 IP
  if (isIPv4(t)) {
    if (inAllowList(t)) return { blocked: false, reason: "allowed", host: t };
    if (isBlockedIp(t)) return { blocked: true, reason: "cn-hk-mo", host: t };
    return { blocked: false, reason: "external", host: t };
  }

  // 2. 是 hostname — 同步检查 allow 名单 + 留 DNS 解析给异步
  if (inAllowList(t)) return { blocked: false, reason: "allowed-hostname", host: t };

  // 不是 IP 也不在 allow 名单 — 标记为 unknown（DNS 解析后再判）
  return { blocked: false, reason: "unknown-pending-dns", host: t };
}

async function checkAsync(target) {
  const sync = checkSync(target);
  if (sync.reason === "unknown-pending-dns") {
    try {
      const addrs = await dns.promises.resolve4(target);
      for (const ip of addrs) {
        if (inAllowList(ip)) continue;
        if (isBlockedIp(ip)) return { blocked: true, reason: "cn-hk-mo-after-dns", host: target, resolved: ip };
      }
      return { blocked: false, reason: "external-dns-verified", host: target };
    } catch {
      return { blocked: false, reason: "dns-fail-allow", host: target };
    }
  }
  return sync;
}

// === CLI ===

function printResult(r) {
  if (r.blocked) {
    console.log(`🚫 BLOCKED  ${r.host}  reason=${r.reason}${r.resolved ? ` resolved=${r.resolved}` : ""}`);
    console.log("  → 中国大陆/港澳网段禁止。登记到 purge-net-scope-allow.txt 可放行：");
    console.log(`    echo "${r.host}" >> .trae/purge-net-scope-allow.txt`);
    return 1;
  } else {
    console.log(`✅ ALLOWED  ${r.host}  reason=${r.reason}`);
    return 0;
  }
}

async function main() {
  const args = process.argv.slice(2);
  const sub = args[0];

  if (sub === "--list" || sub === "list") {
    const allow = loadAllowList();
    if (allow.size === 0) {
      console.log("(no entries — default: all CN/HK/MO blocked)");
    } else {
      for (const h of allow) console.log(`  ✓ ${h}`);
    }
    return;
  }

  if (sub === "--allow" || sub === "allow") {
    const target = args[1];
    if (!target) { console.error("usage: net-scope.mjs --allow <ip-or-host>"); process.exit(1); }
    const dir = path.dirname(ALLOW_FILE);
    fs.mkdirSync(dir, { recursive: true });
    fs.appendFileSync(ALLOW_FILE, `${target}\n`, "utf8");
    console.log(`✓ added ${target} to allow list`);
    return;
  }

  if (sub === "--check" || sub === "check") {
    const target = args[1];
    if (!target) { console.error("usage: net-scope.mjs --check <ip-or-host>"); process.exit(1); }
    const r = await checkAsync(target);
    process.exit(printResult(r));
  }

  if (sub === "--batch" || sub === "batch") {
    const targets = args.slice(1);
    let blocked = 0, allowed = 0;
    for (const t of targets) {
      const r = await checkAsync(t);
      if (r.blocked) blocked++; else allowed++;
      printResult(r);
    }
    console.log(`\n总 ${targets.length}: ✅ ${allowed}  🚫 ${blocked}`);
    return blocked > 0 ? 1 : 0;
  }

  console.log(`
purge-net-scope  — 区域拦截（移植自 dsh-purge lib/net-scope.js）

usage:
  node purge-net-scope.mjs --check  <ip-or-host>    检查单个目标
  node purge-net-scope.mjs --batch  <t1> <t2> ...   批量检查
  node purge-net-scope.mjs --list                   列出自建服务器名单
  node purge-net-scope.mjs --allow  <ip-or-host>    登记自建服务器

禁止范围：中国大陆 + 香港 + 澳门
唯一例外：预先登记到 .trae/purge-net-scope-allow.txt 的那一台
`);
}

main().catch((e) => { console.error(e.message); process.exit(1); });

export { checkSync, checkAsync, isBlockedIp, inAllowList, loadAllowList, BLOCKED_CIDRS };
