#!/usr/bin/env node
/**
 * PURGE 演练台 GUI Dashboard
 * Node 内置 http 模块 + vanilla HTML，零依赖，port 9988
 * 启动: node .trae/scripts/redteam-gui.mjs [--port 9988]
 */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..", "..");
const STORE_FILE = path.join(ROOT, ".trae", "redteam-store.json");
const PORT = Number(process.argv.includes("--port") ? process.argv[process.argv.indexOf("--port") + 1] : 9988);
const VERSION = "2.1.0";

function readStore() {
  if (!fs.existsSync(STORE_FILE)) return {};
  try { return JSON.parse(fs.readFileSync(STORE_FILE, "utf8")); } catch { return {}; }
}

function countItems(obj, key) { return (obj[key] || []).length; }

function summary(s) {
  const scores = s.scores || [];
  const points = scores.reduce((a, b) => a + (b.points || 0), 0);
  const vulns = s.vulnerabilities || [];
  const bySev = { critical: 0, high: 0, medium: 0, low: 0 };
  vulns.forEach(v => { if (bySev[v.severity] !== undefined) bySev[v.severity]++; });
  return {
    assets: countItems(s, "assets"),
    vulns: vulns.length,
    creds: countItems(s, "credentials"),
    accesses: countItems(s, "accesses"),
    tunnels: countItems(s, "tunnels"),
    webshells: countItems(s, "webshells"),
    chains: countItems(s, "attack-chains"),
    http_evid: countItems(s, "http_evidences"),
    pocs: countItems(s, "pocs"),
    score_hits: scores.length,
    score_points: points,
    bySev,
  };
}

function serveHTML(req, res) {
  const s = readStore();
  const m = summary(s);
  const esc = x => String(x ?? "").replace(/[<>&]/g, c => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;" }[c]));

  const rows = (arr, cols) => arr.map(item => "<tr>" + cols.map(c => `<td>${esc(item[c])}</td>`).join("") + "</tr>").join("");

  const sevs = [["critical", "💀"], ["high", "🔥"], ["medium", "⚠️"], ["low", "ℹ️"]]
    .filter(([k]) => (m.bySev[k] || 0) > 0)
    .map(([k, i]) => `${i}${m.bySev[k]}`).join(" ") || "—";

  const html = `<!DOCTYPE html><html lang=zh><head><meta charset=utf-8>
<title>PURGE 演练台 v${VERSION}</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,"Segoe UI",sans-serif;background:#0f1115;color:#e6e6e6;padding:24px}
h1{font-size:20px;margin-bottom:4px;color:#fff}
h2{font-size:14px;font-weight:600;margin:24px 0 12px;color:#8ab4f8;text-transform:uppercase;letter-spacing:.05em}
h3{font-size:13px;margin-bottom:8px;color:#ccc}
.tag{display:inline-block;background:#1f232b;padding:2px 6px;border-radius:4px;font-size:11px;color:#aaa;margin-left:6px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.card{background:#1a1d23;border:1px solid #2a2d33;border-radius:8px;padding:14px;transition:border-color .15s}
.card:hover{border-color:#8ab4f8}
.card .n{font-size:28px;font-weight:700;color:#8ab4f8}
.card .l{font-size:12px;color:#888;margin-top:2px;text-transform:uppercase;letter-spacing:.04em}
table{width:100%;border-collapse:collapse;font-size:13px;background:#1a1d23;border-radius:6px;overflow:hidden}
th,td{padding:8px 12px;text-align:left;border-bottom:1px solid #2a2d33}
th{background:#22262d;color:#888;font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.05em}
tr:last-child td{border-bottom:none}
tr:hover td{background:#22262d}
.badge{background:#2a2d33;padding:2px 8px;border-radius:10px;font-size:11px;color:#8ab4f8}
.footer{margin-top:40px;padding-top:16px;border-top:1px solid #2a2d33;color:#555;font-size:12px;text-align:center}
.btn{background:#8ab4f8;color:#0f1115;border:none;padding:6px 14px;border-radius:4px;cursor:pointer;font-size:12px;font-weight:600;text-decoration:none;display:inline-block;margin-right:8px}
.btn:hover{background:#a8c7ff}
.header{display:flex;justify-content:space-between;align-items:center;margin-bottom:20px}
</style></head>
<body>
<div class=header>
  <div>
    <h1>🔴 PURGE 演练台 <span class=tag>v${VERSION}</span></h1>
    <div style=color:#888;font-size:12px>
      Engagement: <b>${esc(s.engagement || "—")}</b>
      ${(s.scope || []).length ? ` · Scope: ${esc(s.scope.join(", "))}` : ""}
    </div>
  </div>
  <div>
    <a class=btn href=/refresh>刷新</a>
    <a class=btn href="http://localhost:${PORT}/data" target=_blank>原始 JSON</a>
  </div>
</div>

<h2>概览</h2>
<div class=grid>
  <div class=card><div class=n>${m.score_points}</div><div class=l>得分 / 110</div><div style=font-size:11px;color:#666>${m.score_hits} hits</div></div>
  <div class=card><div class=n>${m.assets}</div><div class=l>资产</div></div>
  <div class=card><div class=n>${m.vulns}</div><div class=l>漏洞 ${sevs}</div></div>
  <div class=card><div class=n>${m.creds}</div><div class=l>凭据</div></div>
  <div class=card><div class=n>${m.accesses}</div><div class=l>访问会话</div></div>
  <div class=card><div class=n>${m.tunnels}</div><div class=l>隧道</div></div>
  <div class=card><div class=n>${m.webshells}</div><div class=l>WebShell</div></div>
  <div class=card><div class=n>${m.chains}</div><div class=l>攻击链节点</div></div>
  <div class=card><div class=n>${m.http_evid}</div><div class=l>HTTP 证据</div></div>
  <div class=card><div class=n>${m.pocs}</div><div class=l>POC</div></div>
</div>

${m.creds ? `<h2>凭据库</h2><table><thead><tr><th>Host</th><th>Username</th><th>Secret</th><th>Source</th></tr></thead><tbody>${rows(s.credentials, ["host","username","secret","source"])}</tbody></table>` : ""}
${m.vulns ? `<h2>漏洞详情</h2><table><thead><tr><th>ID</th><th>Target</th><th>Title</th><th>CVE</th><th>Severity</th></tr></thead><tbody>${rows(s.vulnerabilities, ["id","target","title","cve","severity"])}</tbody></table>` : ""}
${m.tunnels ? `<h2>隧道</h2><table><thead><tr><th>Kind</th><th>Listen</th><th>Entry</th><th>Command</th></tr></thead><tbody>${rows(s.tunnels, ["kind","listen","entry","command"])}</tbody></table>` : ""}
${m.webshells ? `<h2>WebShell</h2><table><thead><tr><th>URL</th><th>Type</th><th>PassKey</th></tr></thead><tbody>${rows(s.webshells, ["url","shell_type","pass_key"])}</tbody></table>` : ""}

<div class=footer>
  PURGE 演练台 GUI v${VERSION} · Store: <code>${esc(STORE_FILE)}</code>
</div>
</body></html>`;

  res.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache" });
  res.end(html);
}

const server = http.createServer((req, res) => {
  if (req.url === "/" || req.url === "/refresh") return serveHTML(req, res);
  if (req.url === "/data") {
    res.writeHead(200, { "Content-Type": "application/json; charset=utf-8" });
    return res.end(JSON.stringify(readStore(), null, 2));
  }
  res.writeHead(404); res.end("Not Found");
});

server.listen(PORT, "127.0.0.1", () => {
  console.log(`PURGE GUI running: http://127.0.0.1:${PORT}`);
  console.log(`Store file: ${STORE_FILE}`);
  console.log(`Press Ctrl+C to stop`);
});
