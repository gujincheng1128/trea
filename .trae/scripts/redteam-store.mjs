#!/usr/bin/env node
// redteam-store.mjs — Trae 红队资产库（等价 dsh-purge 20+ 个 redteam_* Cordis 工具）
//
// DSH 里这些工具是 Cordis 插件提供的 RPC 接口（redteam_asset_add / redteam_credential_add 等），
// Trae 里用 JSON 文件 store 实现，落盘在 .trae/redteam-store.json。
//
// CLI 用法：
//   node redteam-store.mjs --init                              初始化 store
//   node redteam-store.mjs asset-add  --target example.com [options]
//   node redteam-store.mjs asset-query --target example.com
//   node redteam-store.mjs credential-add --host 10.0.0.5 --user admin --pass xxx --source 弱口令
//   node redteam-store.mjs credential-list
//   node redteam-store.mjs vuln-add     --target http://x.com --title RCE --severity critical --evidence '...'
//   node redteam-store.mjs vuln-update  --id VULN-001 --status exploited
//   node redteam-store.mjs access-add   --host 10.0.0.5 --user root --method ssh --privilege 管理员
//   node redteam-store.mjs chain-add    --stage recon --tool 'nmap -sV -p 80 x.com' --result '发现 nginx'
//   node redteam-store.mjs score-hit    --cat recon --points 3 --evidence '信息收集完成'
//   node redteam-store.mjs tunnel-add   --kind chisel --listen 127.0.0.1:1080 --entry 10.0.0.5
//   node redteam-store.mjs webshell-add --url http://x.com/x.jsp --type behinder --key Rt@2026#xz
//   node redteam-store.mjs poc-search   --query CVE-2021-44228
//   node redteam-store.mjs poc-add      --cat cve --name CVE-2021-44228 --file exploits/xx.py
//   node redteam-store.mjs evidence-add --type http --data 'GET /xxx HTTP/1.1...'
//   node redteam-store.mjs session-check --target 10.0.0.5
//   node redteam-store.mjs preflight
//   node redteam-store.mjs dump                                 输出完整 store
//   node redteam-store.mjs report                              生成演练报告

import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { execSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = path.resolve(__dirname, "..", "..");
const STORE_FILE = path.join(PROJECT_ROOT, ".trae", "redteam-store.json");
const RUNS_DIR = path.join(PROJECT_ROOT, "runs");

// ============ Store 初始化 ============

function emptyStore() {
  return {
    version: "1.0",
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    engagement: "", // 演练目标
    scope: [], // 允许的网段/域名

    assets: [], // { id, target, scope, provenance, tool, names, ports, status, test, surface, blocked_count, createdAt, updatedAt }
    credentials: [], // { id, host, username, secret_type, secret_value, source, tool, secret_ref, createdAt }
    vulns: [], // { id, target, title, severity, cve, evidence, evidence_ref, confidence, gained, status, createdAt, updatedAt }
    accesses: [], // { id, host, username, method, privilege, session_ref, createdAt }
    tunnels: [], // { id, kind, listen, entry, reach, command, status, webshell_id, createdAt, updatedAt }
    webshells: [], // { id, url, shell_type, pass_key, privilege, secret_ref, createdAt }
    chains: [], // { id, stage_code, tool, result, createdAt }
    scores: [], // { id, cat, points, evidence, createdAt }
    pocs: [], // { id, category, name, query, file_path, verified, verified_note, createdAt }
    http_evidences: [], // { id, vuln_id, request_line, host, headers, response_snippet, createdAt }
  };
}

function load() {
  if (!fs.existsSync(STORE_FILE)) {
    const s = emptyStore();
    fs.mkdirSync(path.dirname(STORE_FILE), { recursive: true });
    fs.writeFileSync(STORE_FILE, JSON.stringify(s, null, 2), "utf8");
    return s;
  }
  try {
    return JSON.parse(fs.readFileSync(STORE_FILE, "utf8"));
  } catch {
    console.error("store corrupt — re-init");
    const s = emptyStore();
    fs.writeFileSync(STORE_FILE, JSON.stringify(s, null, 2), "utf8");
    return s;
  }
}

/**
 * 原子写入 store：先写临时文件再 rename，避免进程被 kill 导致 JSON 损坏。
 * @param {object} s store 对象
 */
function save(s) {
  s.updatedAt = new Date().toISOString();
  const json = JSON.stringify(s, null, 2);
  const tmp = STORE_FILE + ".tmp";
  fs.writeFileSync(tmp, json, "utf8");
  fs.renameSync(tmp, STORE_FILE);
}

function id(prefix) {
  const n = crypto.randomBytes(3).toString("hex").toUpperCase();
  return `${prefix}-${n}`;
}

function ensureRuns() {
  if (!fs.existsSync(RUNS_DIR)) fs.mkdirSync(RUNS_DIR, { recursive: true });
}

// ============ 资产库 ============

function assetAdd(s, args) {
  if (!args.target) { console.error("需要 --target"); return null; }
  const a = {
    id: id("ASSET"),
    target: args.target,
    scope: args.scope || (isCN_Host(args.target) ? "external" : "unknown"),
    provenance: args.provenance || "unknown",
    tool: args.tool || "manual",
    names: args.names ? args.names.split(",").map((s) => s.trim()) : [],
    ports: args.ports ? args.ports.split(",").map((p) => p.trim()) : [],
    status: args.status || "testing",
    test: args.test || "",
    surface: args.surface || "",
    blocked_count: 0,
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  };
  s.assets.push(a);
  save(s);
  return a;
}

function assetUpsert(s, args) {
  // 同 target 就更新，否则新增
  const existing = s.assets.find((a) => a.target === args.target);
  if (existing) {
    Object.assign(existing, { ...args, updatedAt: new Date().toISOString() });
    save(s);
    return existing;
  }
  return assetAdd(s, args);
}

function assetQuery(s, args) {
  const t = args.target || args.host || args.ip;
  let r = s.assets;
  if (t) {
    const tn = String(t);
    r = r.filter((a) => a.target.includes(tn) || a.names.includes(tn));
  }
  if (args.status) r = r.filter((a) => a.status === args.status);
  return r;
}

function assetTest(s, args) {
  const a = s.assets.find((x) => x.target === args.target || x.id === args.id);
  if (!a) { console.error("asset not found:", args.target || args.id); return null; }
  if (args.status) a.status = args.status;
  if (args.test) a.test = (a.test + "\n" + args.test).trim();
  if (args.surface) a.surface = (a.surface + "\n" + args.surface).trim();
  if (args.blocked === "true") a.blocked_count = (a.blocked_count || 0) + 1;
  save(s);
  return a;
}

function assetLink(s, args) {
  // 在两个资产之间建立关系（edge）
  // 目前不做图数据库，只在主 store 记录
  if (!s.edges) s.edges = [];
  s.edges.push({ from: args.from, to: args.to, rel: args.rel || "related", createdAt: new Date().toISOString() });
  save(s);
}

// ============ 凭据库 ============

function credentialAdd(s, args) {
  // --user / --username 都支持
  const username = args.username || args.user;
  if (!args.host || !username) { console.error("需要 --host --user"); return null; }
  const c = {
    id: id("CRED"),
    host: args.host,
    username: username,
    secret_type: args.secret_type || "password", // password | hash | token | key | private-key
    secret_value: args.secret_value || args.pass || "", // 明文写（面板直接显示）
    source: args.source || "unknown", // 弱口令 / 默认口令 / 凭据复用 / 泄露 / 离线破解
    tool: args.tool || "",
    secret_ref: args.secret_ref || "", // 证据文件路径
    createdAt: new Date().toISOString(),
  };
  s.credentials.push(c);
  save(s);
  return c;
}

function credentialList(s, args) {
  if (args.host) return s.credentials.filter((c) => c.host.includes(args.host));
  return s.credentials;
}

// ============ 漏洞库 ============

function vulnAdd(s, args) {
  if (!args.target || !args.title) { console.error("需要 --target --title"); return null; }
  const v = {
    id: id("VULN"),
    target: args.target,
    title: args.title,
    severity: args.severity || "medium",
    cve: args.cve || "",
    evidence: args.evidence || "",
    evidence_ref: args.evidence_ref || "",
    confidence: args.confidence || "confirmed",
    gained: args.gained || "",
    status: args.status || "open",
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  };
  s.vulns.push(v);
  save(s);
  return v;
}

function vulnUpdate(s, args) {
  const v = s.vulns.find((x) => x.id === args.id);
  if (!v) { console.error("vuln not found:", args.id); return null; }
  if (args.status) v.status = args.status; // open | mitigated | exploited | false-positive
  if (args.gained) v.gained = args.gained;
  v.updatedAt = new Date().toISOString();
  save(s);
  return v;
}

// ============ 访问会话 ============

function accessAdd(s, args) {
  if (!args.host || !args.method) { console.error("需要 --host --method"); return null; }
  const a = {
    id: id("ACCESS"),
    host: args.host,
    username: args.username || "",
    method: args.method, // ssh | smb | rdp | webshell | reverse-shell | web-login | pth | kerberos | wmi
    privilege: args.privilege || "",
    session_ref: args.session_ref || "",
    createdAt: new Date().toISOString(),
  };
  s.accesses.push(a);
  save(s);
  return a;
}

// ============ 隧道 ============

function tunnelAdd(s, args) {
  if (!args.kind) { console.error("需要 --kind (chisel|frp|suo5)"); return null; }
  const t = {
    id: id("TUNNEL"),
    kind: args.kind,
    listen: args.listen || "",
    entry: args.entry || "",
    reach: args.reach || "",
    command: args.command || "",
    status: args.status || "active", // active | down | unknown
    webshell_id: args.webshell_id || "",
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  };
  s.tunnels.push(t);
  save(s);
  return t;
}

function tunnelUpdate(s, args) {
  const t = s.tunnels.find((x) => x.id === args.id);
  if (!t) { console.error("tunnel not found:", args.id); return null; }
  if (args.status) t.status = args.status;
  t.updatedAt = new Date().toISOString();
  save(s);
  return t;
}

// ============ WebShell ============

function webshellAdd(s, args) {
  const shellType = args.shell_type || args.type;
  if (!args.url || !shellType) { console.error("需要 --url --type (behinder|godzilla|antsword)"); return null; }
  const w = {
    id: id("SHELL"),
    url: args.url,
    shell_type: shellType,
    pass_key: args.pass_key || args.key || args.password || args.pass || "",
    privilege: args.privilege || "",
    secret_ref: args.secret_ref || "",
    createdAt: new Date().toISOString(),
  };
  s.webshells.push(w);
  save(s);
  return w;
}

// ============ 攻击链 ============

function chainAdd(s, args) {
  const stageCode = args.stage_code || args.stage;
  if (!stageCode) { console.error("需要 --stage (recon|internet|internal|boundary|boundary-logical|exploit|access|target)"); return null; }
  const c = {
    id: id("CHAIN"),
    stage_code: stageCode,
    tool: args.tool || "",
    result: args.result || "",
    createdAt: new Date().toISOString(),
  };
  s.chains.push(c);
  save(s);
  return c;
}

// ============ 评分 ============

function scoreHit(s, args) {
  if (!args.cat) { console.error("需要 --cat (recon|vuln|exploit|privesc|lateral|persistence)"); return null; }
  // 自动从 purge-scorer.mjs 匹配 points
  const points = Number(args.points || 0);
  const sc = {
    id: id("SCORE"),
    cat: args.cat,
    points,
    evidence: args.evidence || "",
    createdAt: new Date().toISOString(),
  };
  s.scores.push(sc);
  save(s);
  return sc;
}

// ============ POC 知识库 ============

function pocSearch(s, args) {
  const q = (args.query || args.q || "").toLowerCase();
  const hits = [];
  // 查本地 store 里的 poc
  for (const p of s.pocs) {
    if (p.name.toLowerCase().includes(q) || (p.query || "").toLowerCase().includes(q) || (p.category || "").toLowerCase().includes(q)) {
      hits.push({ source: "local", ...p });
    }
  }
  // 查 vendor nuclei 模板库（如果 vendor 存在）
  const nucleiDir = path.join(PROJECT_ROOT, ".trae", "vendor", "dsh-purge-v1.1.71");
  hits.push({ source: "hints", message: "vendor nuclei 模板库位置（需要本地装好 nuclei）", dir: nucleiDir });
  return hits;
}

function pocGet(s, args) {
  const p = s.pocs.find((x) => x.id === args.id);
  return p || null;
}

function pocAdd(s, args) {
  const p = {
    id: id("POC"),
    category: args.category || "cve",
    name: args.name || args.query || "",
    query: args.query || "",
    file_path: args.file_path || "",
    verified: args.verified === "true",
    verified_note: args.verified_note || "",
    createdAt: new Date().toISOString(),
  };
  s.pocs.push(p);
  save(s);
  return p;
}

// ============ HTTP 证据 ============

function httpEvidenceAdd(s, args) {
  const e = {
    id: id("HTTP-EVI"),
    vuln_id: args.vuln_id || "",
    request_line: args.request_line || "",
    host: args.host || "",
    headers: args.headers || "",
    response_snippet: args.response_snippet || "",
    createdAt: new Date().toISOString(),
  };
  s.http_evidences.push(e);
  save(s);
  return e;
}

// ============ 会话连通性 ============

function sessionCheck(s, args) {
  // 在 Trae 里不直接执行 ping/tcp 探测，只做逻辑检查
  const results = {
    target: args.target,
    time: new Date().toISOString(),
    // 实际连通性需要 agent 用 shell 跑 ping/test-netconnection
    hint: "请执行: Test-NetConnection -ComputerName " + (args.target || "") + " -Port 80",
  };
  return results;
}

// ============ 预检 ============

// 工具的多候选名 + 多候选目录（360 Defender 环境友好）
// 键 = 报告里的工具名，值 = { exe: 主候选名[], dirs: 多候选目录, where: 是否查 PATH }
const TOOL_MANIFEST = {
  nuclei:  { exe: ["nuclei.exe", "pd-core.exe", "nuclei"],                    where: true },
  ffuf:    { exe: ["ffuf.exe", "ffuf"],                                        where: true },
  frp:     { exe: ["frp.exe", "frps.exe", "frps", "frpc.exe", "frpc"],          where: true },
  chisel:  { exe: ["chisel.exe", "chisel"],                                    where: true },
  hydra:   { exe: ["hydra.exe", "hydra-lite.exe", "hydra", "hydra-lite"], where: true },
  hashcat: { exe: ["hashcat.exe", "hashcat-lite.exe", "hashcat", "hashcat-lite"], where: true },
  fscan:   { exe: ["fscan.exe", "fscan"],                                      where: true },
  gogo:    { exe: ["gogo-gen.exe", "gogo-lite.exe", "gogo.exe", "gogo-gen", "gogo-lite", "gogo"], where: true },
  suo5:    { exe: ["suo5.exe", "suo5"],                                        where: true },
  java:    { exe: ["java.exe", "java"],                                        where: true },
  python:  { exe: ["python.exe", "python", "python3"],                         where: true },
};

// 固定备选目录（360 会锁 redteam/bin，但 Temp 通常放行）
const EXTRA_DIRS = [
  path.join(process.env.USERPROFILE || "", "redteam", "bin"),
  path.join(process.env.TEMP || process.env.LOCALAPPDATA || "", "redteam-bin"),
  path.join(process.env.TEMP || process.env.LOCALAPPDATA || "", "tools"),
  path.join(process.env.TEMP || process.env.LOCALAPPDATA || "", "tools", "_frp", "frp_0.61.0_windows_amd64"),  // frpc 信任区版本
  path.join(process.env.TEMP || process.env.LOCALAPPDATA || "", "redteam-bin"),  // chisel 编译输出
  path.join(process.env.TEMP || process.env.LOCALAPPDATA || "", "n3"),
  path.join(process.env.TEMP || process.env.LOCALAPPDATA || "", "n2"),
  path.join(process.env.TEMP || process.env.LOCALAPPDATA || "", "_frp"),
  path.join(process.env.TEMP || process.env.LOCALAPPDATA || "", "_frp_check"),
  path.join("C:", "Windows", "Temp", "redteam-bin"),
  path.join("C:", "Windows", "Temp", "tools"),
];

function resolveTool(name) {
  const m = TOOL_MANIFEST[name];
  if (!m) return { found: false, paths: [] };
  const hits = [];

  // 1) which.exe 查 PATH
  if (m.where) {
    for (const exe of m.exe) {
      try {
        const out = execSync(`where.exe ${exe} 2>nul`, { encoding: "utf8", timeout: 2000 }).trim();
        for (const line of out.split(/\r?\n/)) {
          if (line && fs.existsSync(line) && !hits.includes(line)) hits.push(line);
        }
      } catch {}
    }
  }

  // 2) 固定目录逐个试
  for (const dir of EXTRA_DIRS) {
    if (!fs.existsSync(dir)) continue;
    for (const exe of m.exe) {
      const full = path.join(dir, exe);
      if (fs.existsSync(full) && !hits.includes(full)) hits.push(full);
    }
  }

  return { found: hits.length > 0, paths: hits };
}

function preflight() {
  const report = {
    time: new Date().toISOString(),
    store_exists: fs.existsSync(STORE_FILE),
    store_path: STORE_FILE,
    runs_exists: fs.existsSync(RUNS_DIR),
    extra_dirs_checked: EXTRA_DIRS,
    tools: {},
  };

  for (const name of Object.keys(TOOL_MANIFEST)) {
    const r = resolveTool(name);
    report.tools[name] = {
      found: r.found,
      path: r.paths[0] || null,       // 首个可执行路径
      all_paths: r.paths,             // 所有发现的路径
    };
  }

  // 内置命令（PowerShell 自带）
  report.tools.powershell = { found: true, path: "builtin", all_paths: [] };
  report.tools.curl = { found: true, path: "builtin", all_paths: [] };
  report.tools["Invoke-WebRequest"] = { found: true, path: "builtin", all_paths: [] };

  return report;
}

function whichSync(cmd) {
  // 保留旧接口（CLI 内部还在用），优先走 resolveTool
  for (const name of Object.keys(TOOL_MANIFEST)) {
    if (TOOL_MANIFEST[name].exe.includes(cmd) || cmd === name) {
      return resolveTool(name).found;
    }
  }
  try { execSync(`where.exe ${cmd}`, { stdio: "pipe", timeout: 2000 }); return true; } catch { return false; }
}

// ============ 辅助 ============

// 简化版 CN/HK/MO CIDR 检查（内联，避免跨模块动态 import）
const CN_BLOCKED = [
  "14.0.0.0/8","27.0.0.0/8","36.0.0.0/8","39.0.0.0/8","42.0.0.0/8","47.0.0.0/8",
  "58.0.0.0/8","60.0.0.0/8","61.0.0.0/8","101.0.0.0/8","106.0.0.0/8",
  "110.0.0.0/8","111.0.0.0/8","112.0.0.0/8","113.0.0.0/8","114.0.0.0/8","115.0.0.0/8","116.0.0.0/8",
  "117.0.0.0/8","118.0.0.0/8","119.0.0.0/8","120.0.0.0/8","121.0.0.0/8","122.0.0.0/8","123.0.0.0/8",
  "124.0.0.0/8","125.0.0.0/8","126.0.0.0/8","134.0.0.0/8","153.0.0.0/8","159.0.0.0/8","163.0.0.0/8",
  "171.0.0.0/8","180.0.0.0/8","182.0.0.0/8","183.0.0.0/8","210.0.0.0/8","211.0.0.0/8","218.0.0.0/8","219.0.0.0/8",
  "220.0.0.0/8","221.0.0.0/8","222.0.0.0/8","202.96.0.0/12","202.98.0.0/15","202.100.0.0/14","202.102.0.0/11","203.0.0.0/9",
];
let _ranges = null;
function getCNRanges() {
  if (_ranges) return _ranges;
  const fn = (ip) => ip.split(".").reduce((a, b) => ((a << 8) | Number(b)) >>> 0, 0);
  _ranges = CN_BLOCKED.map((cidr) => {
    const [ip, bits] = cidr.split("/");
    const mask = (0xffffffff << (32 - Number(bits))) >>> 0;
    return [(fn(ip) & mask) >>> 0, ((fn(ip) & mask) | (~mask >>> 0)) >>> 0];
  });
  return _ranges;
}

function isBlockedIp(ip) {
  if (!/^\d+\.\d+\.\d+\.\d+$/.test(ip)) return false;
  const n = ip.split(".").reduce((a, b) => ((a << 8) | Number(b)) >>> 0, 0);
  for (const [s, e] of getCNRanges()) {
    if (n >= s && n <= e) return true;
  }
  return false;
}

function isCN_Host(host) {
  if (!/^\d+\.\d+\.\d+\.\d+$/.test(host)) return false;
  return isBlockedIp(host);
}

// ============ CLI 路由 ============

async function main() {
  const args = process.argv.slice(2);
  const cmd = args.shift();

  if (cmd === "--help" || cmd === "help") {
    printHelp();
    return;
  }

  // 特殊命令（不需要 store）
  if (cmd === "--init" || cmd === "init") {
    const raw = parseArgs(args);
    const s = emptyStore();
    if (raw.engagement) s.engagement = raw.engagement;
    if (raw.scope) {
      // scope 可以是逗号分隔字符串
      s.scope = String(raw.scope).split(",").map((x) => x.trim()).filter(Boolean);
    }
    save(s);
    ensureRuns();
    const info = [];
    if (s.engagement) info.push(`engagement=${s.engagement}`);
    if (s.scope.length) info.push(`scope=[${s.scope.join(", ")}]`);
    console.log(`✓ store 初始化: ${STORE_FILE}${info.length ? " (" + info.join(" ") + ")" : ""}`);
    return;
  }

  if (cmd === "reset" || cmd === "--reset") {
    // 清空但保留文件
    const s = emptyStore();
    save(s);
    console.log("✓ store 已重置");
    return;
  }

  if (cmd === "preflight" || cmd === "--preflight") {
    console.log(JSON.stringify(preflight(), null, 2));
    return;
  }

  // 所有其他命令需要 store
  const s = load();
  const parsed = parseArgs(args);

  let r;
  switch (cmd) {
    case "asset-add":
    case "asset-upsert":
      r = (cmd === "asset-add" ? assetAdd : assetUpsert)(s, parsed);
      break;
    case "asset-query":
      r = assetQuery(s, parsed);
      break;
    case "asset-test":
      r = assetTest(s, parsed);
      break;
    case "credential-add":
      r = credentialAdd(s, parsed);
      break;
    case "credential-list":
      r = credentialList(s, parsed);
      break;
    case "vuln-add":
      r = vulnAdd(s, parsed);
      break;
    case "vuln-update":
      r = vulnUpdate(s, parsed);
      break;
    case "access-add":
      r = accessAdd(s, parsed);
      break;
    case "tunnel-add":
      r = tunnelAdd(s, parsed);
      break;
    case "tunnel-update":
      r = tunnelUpdate(s, parsed);
      break;
    case "webshell-add":
      r = webshellAdd(s, parsed);
      break;
    case "chain-add":
      r = chainAdd(s, parsed);
      break;
    case "score-hit":
      r = scoreHit(s, parsed);
      break;
    case "poc-search":
      r = pocSearch(s, parsed);
      break;
    case "poc-get":
      r = pocGet(s, parsed);
      break;
    case "poc-add":
      r = pocAdd(s, parsed);
      break;
    case "evidence-add":
      r = httpEvidenceAdd(s, parsed);
      break;
    case "session-check":
      r = sessionCheck(s, parsed);
      break;
    case "dump":
      console.log(JSON.stringify(s, null, 2));
      return;
    case "report":
      r = genReport(s);
      break;
    default:
      console.error("未知命令:", cmd);
      printHelp();
      process.exit(1);
  }

  console.log(JSON.stringify(r, null, 2));
}

/**
 * 解析 CLI argv：支持 --flag value 和 --flag=value 两种形式。
 * 单布尔 --flag 视为 true。键名中的 '-' 统一转 '_'。
 * @param {string[]} argv 原生命令行参数
 * @returns {Record<string, string>} 解析结果
 */
function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith("--")) continue;
    // --key=value 形式
    if (a.includes("=")) {
      const eq = a.indexOf("=");
      const key = a.slice(2, eq).replace(/-/g, "_");
      out[key] = a.slice(eq + 1);
      continue;
    }
    const key = a.slice(2).replace(/-/g, "_");
    const next = argv[i + 1];
    // --key value 形式（下一项不以 -- 开头）
    if (next && !next.startsWith("--")) {
      out[key] = next;
      i++;
    } else {
      // 纯布尔 flag
      out[key] = "true";
    }
  }
  return out;
}

function genReport(s) {
  const totalVulns = s.vulns.length;
  const critical = s.vulns.filter((v) => v.severity === "critical").length;
  const high = s.vulns.filter((v) => v.severity === "high").length;
  const medium = s.vulns.filter((v) => v.severity === "medium").length;
  const low = s.vulns.filter((v) => v.severity === "low").length;
  const scoreSum = s.scores.reduce((acc, sc) => acc + (sc.points || 0), 0);

  // score 分类汇总
  const scoreByCat = {};
  for (const sc of s.scores) {
    scoreByCat[sc.cat] = (scoreByCat[sc.cat] || { hits: 0, pts: 0 });
    scoreByCat[sc.cat].hits++;
    scoreByCat[sc.cat].pts += sc.points || 0;
  }

  // severity 图标
  const sevIcon = { critical: "💀", high: "🔥", medium: "⚠️", low: "ℹ️" };

  // timestamp 格式化
  const fmtTime = (iso) => {
    if (!iso) return "";
    try {
      return new Date(iso).toLocaleString("zh-CN");
    } catch {
      return iso;
    }
  };

  const out = [];
  out.push("");
  out.push("```markdown");
  out.push("# 红队演练报告");
  out.push("");
  out.push(`**Engagement:** ${s.engagement || "(未设置)"}`);
  if (s.scope && s.scope.length) out.push(`**Scope:** ${s.scope.join(", ")}`);
  out.push(`**时间:** ${fmtTime(s.createdAt)} → ${fmtTime(s.updatedAt)}`);
  out.push("");

  // === 概览 ===
  out.push("## 概览");
  out.push("");
  out.push("| 类别 | 数量 |");
  out.push("|------|------|");
  out.push(`| 资产 | ${s.assets.length} |`);
  out.push(`| 漏洞 | ${totalVulns} (💀${critical} 🔥${high} ⚠️${medium} ℹ️${low}) |`);
  out.push(`| 凭据 | ${s.credentials.length} |`);
  out.push(`| 访问会话 | ${s.accesses.length} |`);
  out.push(`| 隧道 | ${s.tunnels.length} |`);
  out.push(`| WebShell | ${s.webshells.length} |`);
  out.push(`| 攻击链节点 | ${s.chains.length} |`);
  out.push(`| HTTP 证据 | ${s.http_evidences.length} |`);
  out.push(`| POC 条目 | ${s.pocs.length} |`);
  out.push(`| 得分 | **${scoreSum}/110** (${s.scores.length} hits) |`);
  out.push("");

  // === 得分分项 ===
  if (s.scores.length > 0) {
    out.push("## 得分分项");
    out.push("");
    out.push("| 类别 | Hits | Points |");
    out.push("|------|------|--------|");
    for (const [cat, v] of Object.entries(scoreByCat).sort((a, b) => b[1].pts - a[1].pts)) {
      out.push(`| ${cat} | ${v.hits} | ${v.pts} |`);
    }
    out.push("");
  }

  // === 攻击链 ===
  if (s.chains.length > 0) {
    out.push("## 攻击链");
    out.push("");
    for (const c of s.chains) {
      out.push(`- **[${c.stage_code}]** ${c.tool || ""}`);
      if (c.result) out.push(`  → ${c.result}`);
    }
    out.push("");
  }

  // === 漏洞详情 ===
  if (s.vulns.length > 0) {
    out.push("## 漏洞详情");
    out.push("");
    for (const v of s.vulns) {
      const icon = sevIcon[v.severity] || "";
      out.push(`### ${v.id} ${icon} ${v.title}`);
      out.push(`- **目标:** ${v.target}`);
      out.push(`- **严重度:** ${v.severity}`);
      if (v.cve) out.push(`- **CVE:** ${v.cve}`);
      if (v.status) out.push(`- **状态:** ${v.status}`);
      if (v.evidence) out.push(`- **证据:** ${v.evidence}`);
      if (v.evidence_ref) out.push(`- **证据文件:** ${v.evidence_ref}`);
      out.push("");
    }
  }

  // === 凭据 ===
  if (s.credentials.length > 0) {
    out.push("## 凭据库");
    out.push("");
    out.push("| Host | Username | Secret | Source | Type |");
    out.push("|------|----------|--------|--------|------|");
    for (const c of s.credentials) {
      const secret = c.secret_value ? "`" + c.secret_value.replace(/`/g, "'") + "`" : "(空)";
      out.push(`| ${c.host} | ${c.username} | ${secret} | ${c.source} | ${c.secret_type} |`);
    }
    out.push("");
  }

  // === 访问会话 ===
  if (s.accesses.length > 0) {
    out.push("## 访问会话");
    out.push("");
    for (const a of s.accesses) {
      out.push(`- ${a.host} · user=\`${a.username || "(none)"}\` · method=${a.method} · privilege=${a.privilege || "-"}`);
    }
    out.push("");
  }

  // === 隧道 ===
  if (s.tunnels.length > 0) {
    out.push("## 隧道");
    out.push("");
    for (const t of s.tunnels) {
      out.push(`- **[${t.status}]** ${t.kind} · listen=${t.listen} · entry=${t.entry}`);
      if (t.command) out.push(`  cmd: \`${t.command}\``);
    }
    out.push("");
  }

  // === WebShell ===
  if (s.webshells.length > 0) {
    out.push("## WebShell");
    out.push("");
    for (const w of s.webshells) {
      out.push(`- ${w.url} · type=${w.shell_type} · key=${w.pass_key || "(none)"}`);
    }
    out.push("");
  }

  // === HTTP 证据 ===
  if (s.http_evidences.length > 0) {
    out.push("## HTTP 证据");
    out.push("");
    for (const e of s.http_evidences) {
      out.push(`### ${e.id} ${e.vuln_id ? "(关联 " + e.vuln_id + ")" : ""}`);
      if (e.request_line) out.push("```http"); out.push(e.request_line); out.push("```");
      if (e.host) out.push(`- **Host:** ${e.host}`);
      if (e.headers) {
        out.push("**Headers:**");
        out.push("```");
        out.push(e.headers);
        out.push("```");
      }
      if (e.response_snippet) {
        out.push("**Response:**");
        out.push("```");
        const sn = String(e.response_snippet);
        out.push(sn.length > 500 ? sn.substring(0, 500) + "…" : sn);
        out.push("```");
      }
      out.push("");
    }
  }

  // === POC 知识库 ===
  if (s.pocs.length > 0) {
    out.push("## POC 知识库");
    out.push("");
    for (const p of s.pocs) {
      const verified = p.verified ? "✅" : "⬜";
      out.push(`- ${verified} **[${p.category}]** ${p.name} ${p.file_path ? "· `" + p.file_path + "`" : ""}`);
      if (p.query) out.push(`  查询: \`${p.query}\``);
      if (p.verified_note) out.push(`  备注: ${p.verified_note}`);
    }
    out.push("");
  }

  out.push("```");
  out.push("");
  return out.join("\n");
}

function printHelp() {
  console.log(`
redteam-store — Trae 红队资产库（等价 dsh-purge 20+ redteam_* 工具）

所有 redteam_* Cordis 工具的 Trae 等价实现：

  资产库:
    asset-add     --target --scope --provenance --tool --names --ports --status
    asset-upsert  同 asset-add（同 target 则更新）
    asset-query   --target --status
    asset-test    --target --status --test --surface --blocked
    asset-link    --from --to --rel

  凭据库:
    credential-add --host --user --pass --source (弱口令|默认口令|凭据复用|泄露|离线破解)
    credential-list [--host]

  漏洞库:
    vuln-add      --target --title --severity --cve --evidence
    vuln-update   --id --status (open|exploited|mitigated)

  会话/隧道/WebShell:
    access-add    --host --user --method --privilege
    tunnel-add    --kind (chisel|frp|suo5) --listen --entry
    webshell-add  --url --type (behinder|godzilla) --key

  攻击链/评分:
    chain-add     --stage --tool --result
    score-hit     --cat --points --evidence

  POC 知识库:
    poc-search    --query (本地 store + vendor nuclei 提示)
    poc-add       --cat --name --file_path --verified

  HTTP 证据:
    evidence-add  --vuln_id --request_line --host --headers --response_snippet

  其他:
    session-check --target
    preflight     (本机工具探测)
    dump          (完整 store JSON)
    report        (markdown 演练报告)
`);
}

main().catch((e) => { console.error("Error:", e.message); process.exit(1); });

// 导出（供 purge-store 使用 + 单元测试）
export {
  load, save,
  emptyStore, parseArgs,
  assetAdd, credentialAdd, vulnAdd, chainAdd, scoreHit,
  webshellAdd, genReport,
};
