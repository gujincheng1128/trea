// Node.js 内置测试 — node --test .trae/tests/redteam-store.test.mjs
// 覆盖 3 个修复点：credential-add 别名 / init engagement+scope / webshell-add --key
// 以及 genReport 新格式验证
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { spawnSync } from "node:child_process";

// 被测模块 — 走 CLI 子进程（避免 import 执行 main()）
const MJS = path.resolve(".trae", "scripts", "redteam-store.mjs");

// ========= 工具函数 =========

function cli(args, opts = {}) {
  const result = spawnSync(process.execPath, [MJS, ...args], {
    encoding: "utf8",
    timeout: 10_000,
    ...opts,
  });
  const out = (result.stdout || "") + (result.stderr || "");
  return { code: result.status ?? -1, out, error: result.error };
}

// 从 store 文件直接读（CLI 子进程落盘后的真实状态）
function readStoreFile() {
  const f = path.resolve(".trae", "redteam-store.json");
  if (!fs.existsSync(f)) throw new Error("store file missing: " + f);
  return JSON.parse(fs.readFileSync(f, "utf8"));
}

function storePath(tmpDir) {
  return path.join(tmpDir, "redteam-store.json");
}

function cliIn(tmpDir, args) {
  // 通过 cwd 隔离：MJS 内部 PROJECT_ROOT = __dirname/../..
  // 改不了，所以直接给 STORE_FILE 覆写靠 env 不行
  // 方案：改 CWD 无效 — 只能 mock？不行。
  // 简单方案：CLI 测试用真实 STORE_FILE，测试完 reset；纯函数测试直接 import
  return cli(args);
}

// ========= A. 纯函数测试（直接 import） =========
// 因为 main() 在模块加载时执行，动态 import 并劫持 process.argv

async function loadPure() {
  // 劫持 argv + process.exit，阻止 main 实际跑
  const origArgv = process.argv;
  const origExit = process.exit;
  process.argv = ["node", "redteam-store.mjs", "--help"]; // help 不修改 store
  process.exit = (code) => { throw new Error("exit:" + code); };
  try {
    const mod = await import("../scripts/redteam-store.mjs");
    return mod;
  } finally {
    process.argv = origArgv;
    process.exit = origExit;
  }
}

// 懒加载模块（首次 test 前初始化）
let modCache = null;
async function mod() {
  if (!modCache) modCache = await loadPure();
  return modCache;
}

// ========= 1. credentialAdd 别名修复 =========

test("credentialAdd: --user 与 --username 都能写入 username 字段", async () => {
  const { emptyStore, credentialAdd } = await mod();
  const s = emptyStore();

  credentialAdd(s, { host: "10.0.0.1", user: "root", pass: "pw1", source: "弱口令" });
  credentialAdd(s, { host: "10.0.0.2", username: "admin", pass: "pw2", source: "默认口令" });
  credentialAdd(s, { host: "10.0.0.3", user: "tomcat" }); // pass 省略

  assert.equal(s.credentials.length, 3);
  assert.equal(s.credentials[0].username, "root", "--user 别名");
  assert.equal(s.credentials[1].username, "admin", "--username 原写法");
  assert.equal(s.credentials[2].username, "tomcat", "--user 无 pass");
  assert.equal(s.credentials[0].secret_value, "pw1");
  assert.equal(s.credentials[2].secret_value, "", "空 pass 默认为空串");
});

test("credentialAdd: host 或 user 缺失 → 返回 null，不写入", async () => {
  const { emptyStore, credentialAdd } = await mod();
  const s = emptyStore();

  const r1 = credentialAdd(s, { username: "x", pass: "y" }); // 缺 host
  const r2 = credentialAdd(s, { host: "10.0.0.1", pass: "y" }); // 缺 user/username

  assert.equal(r1, null);
  assert.equal(r2, null);
  assert.equal(s.credentials.length, 0);
});

// ========= 2. init engagement + scope =========
// init 是 CLI 分支，测 parseArgs 行为 + CLI 子进程实际落盘

test("parseArgs: --engagement --scope 逗号分隔解析", async () => {
  const { parseArgs } = await mod();

  const r = parseArgs([
    "--engagement", "2026-CTF",
    "--scope", "10.0.0.0/24,172.16.0.0/16",
  ]);
  assert.equal(r.engagement, "2026-CTF");
  assert.equal(r.scope, "10.0.0.0/24,172.16.0.0/16"); // parseArgs 保持原串，CLI 分支里 split
});

test("CLI: init 写入 engagement + scope 到 store", () => {
  cli(["reset"]);
  cli(["init", "--engagement", "UNIT-TEST", "--scope", "10.0.0.0/24,192.168.1.0/24"]);

  const store = readStoreFile();
  assert.equal(store.engagement, "UNIT-TEST");
  assert.deepEqual(store.scope, ["10.0.0.0/24", "192.168.1.0/24"]);

  cli(["reset"]);
});

test("CLI: init 无 engagement/scope 也不崩溃", () => {
  cli(["reset"]);
  cli(["init"]);
  const store = readStoreFile();
  assert.equal(store.engagement, "");
  assert.deepEqual(store.scope, []);
  cli(["reset"]);
});

// ========= 3. webshellAdd --key 别名修复 =========

test("webshellAdd: --key 能写入 pass_key", async () => {
  const { emptyStore, webshellAdd } = await mod();
  const s = emptyStore();

  webshellAdd(s, { url: "http://a/x.jsp", type: "behinder", key: "Rt@2026" });
  webshellAdd(s, { url: "http://b/y.jsp", type: "godzilla", pass_key: "Godz123!" });
  webshellAdd(s, { url: "http://c/z.jsp", type: "antsword", password: "Ant@2026" });
  webshellAdd(s, { url: "http://d/w.jsp", type: "eval", pass: "Eva@2026" });
  webshellAdd(s, { url: "http://e/v.jsp", type: "cmd" }); // 没 key

  assert.equal(s.webshells.length, 5);
  assert.equal(s.webshells[0].pass_key, "Rt@2026", "--key help 文档写法");
  assert.equal(s.webshells[1].pass_key, "Godz123!", "--pass_key 内部字段名");
  assert.equal(s.webshells[2].pass_key, "Ant@2026", "--password 老别名");
  assert.equal(s.webshells[3].pass_key, "Eva@2026", "--pass 简写");
  assert.equal(s.webshells[4].pass_key, "", "无 key → 空串");
});

test("webshellAdd: --type 与 --shell_type 都能写入 shell_type", async () => {
  const { emptyStore, webshellAdd } = await mod();
  const s = emptyStore();

  webshellAdd(s, { url: "http://a/x.jsp", type: "behinder", key: "k" });
  webshellAdd(s, { url: "http://b/y.jsp", shell_type: "godzilla", key: "k" });

  assert.equal(s.webshells[0].shell_type, "behinder");
  assert.equal(s.webshells[1].shell_type, "godzilla");
});

test("webshellAdd: url 或 type 缺失 → 返回 null", async () => {
  const { emptyStore, webshellAdd } = await mod();
  const s = emptyStore();

  const r1 = webshellAdd(s, { type: "behinder", key: "k" }); // 缺 url
  const r2 = webshellAdd(s, { url: "http://a/x.jsp", key: "k" }); // 缺 type

  assert.equal(r1, null);
  assert.equal(r2, null);
  assert.equal(s.webshells.length, 0);
});

// ========= 4. genReport 新格式 =========

test("genReport: 包含 Engagement / Scope / 所有区块标题", async () => {
  const { emptyStore, genReport } = await mod();
  const s = emptyStore();
  s.engagement = "REPORT-TEST";
  s.scope = ["10.0.0.0/24", "172.16.0.0/16"];

  // 最小数据
  s.assets.push({ id: "ASSET-001", target: "10.0.0.5:80" });
  s.vulns.push({ id: "VULN-001", target: "http://10.0.0.5:80", title: "Ghostcat", severity: "critical", cve: "CVE-2020-1938", evidence: "web.xml 泄露" });
  s.credentials.push({ id: "CRED-001", host: "10.0.0.1", username: "root", secret_value: "admin123", source: "弱口令", secret_type: "password" });
  s.accesses.push({ id: "ACC-001", host: "10.0.0.8", username: "root", method: "mysql", privilege: "DB Admin" });
  s.tunnels.push({ id: "TUN-001", kind: "frp", listen: "0.0.0.0:4443", entry: "10.0.0.5", command: "frps -p 4443", status: "active" });
  s.webshells.push({ id: "SHELL-001", url: "http://10.0.0.5/x.jsp", shell_type: "behinder", pass_key: "Rt@2026" });
  s.http_evidences.push({ id: "HTTP-001", vuln_id: "VULN-X", request_line: "GET /x HTTP/1.1", host: "10.0.0.5", response_snippet: "200 OK" });
  s.pocs.push({ id: "POC-001", category: "cve", name: "CVE-2020-1938", file_path: "exploits/ghostcat.py", verified: true });
  s.scores.push({ id: "SC-001", cat: "recon", points: 3, evidence: "资产发现" });
  s.scores.push({ id: "SC-002", cat: "credential", points: 5, evidence: "弱口令" });

  const r = genReport(s);

  const mustContain = [
    "REPORT-TEST", "10.0.0.0/24", "172.16.0.0/16",
    "## 概览", "## 得分分项", "## 漏洞详情", "## 凭据库",
    "## 访问会话", "## 隧道", "## WebShell", "## HTTP 证据", "## POC 知识库",
    "admin123", "Rt@2026", "ghostcat.py",
  ];
  for (const kw of mustContain) {
    assert.ok(r.includes(kw), `report 应包含 "${kw}"`);
  }

  // 得分分项表：按 points 降序（credential 5 在 recon 3 前）
  const credIdx = r.indexOf("credential");
  const reconIdx = r.indexOf("recon");
  assert.ok(credIdx < reconIdx, "得分分项应按 points 降序");
});

test("genReport: 空 store 不崩溃", async () => {
  const { emptyStore, genReport } = await mod();
  const s = emptyStore();
  const r = genReport(s);
  assert.ok(r.length > 100, "空 store 也应输出头部");
  assert.ok(r.includes("(未设置)"));
});

// ========= 5. CLI 端到端 =========

test("CLI: 全流程写入后 dump 包含所有字段", () => {
  cli(["reset"]);
  cli(["init", "--engagement", "E2E", "--scope", "10.0.0.0/24"]);
  cli(["credential-add", "--host", "10.0.0.1", "--user", "root", "--pass", "pw", "--source", "弱口令"]);
  cli(["webshell-add", "--url", "http://x/x.jsp", "--type", "behinder", "--key", "Rt@2026"]);
  cli(["vuln-add", "--target", "http://x", "--title", "V", "--severity", "critical", "--cve", "CVE-2020-1938"]);

  const store = readStoreFile();
  assert.equal(store.engagement, "E2E");
  assert.equal(store.credentials.length, 1);
  assert.equal(store.credentials[0].username, "root");
  assert.equal(store.webshells[0].pass_key, "Rt@2026");
  assert.equal(store.vulns[0].cve, "CVE-2020-1938");

  // report 验证
  const { out: rep } = cli(["report"]);
  assert.ok(rep.includes("E2E"));
  assert.ok(rep.includes("Rt@2026"));
  assert.ok(rep.includes("admin123") === false); // 这条 credential pass 是 "pw"
  assert.ok(rep.includes("弱口令"));

  cli(["reset"]);
});

// ========= 测试汇总信息（运行后看） =========
test.suite("redteam-store 单元测试", () => {
  // 占位 — 上面的 test() 会自动跑
});
