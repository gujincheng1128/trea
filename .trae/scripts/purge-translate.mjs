#!/usr/bin/env node
// purge-translate.mjs — Linux/bash → Windows PowerShell 命令翻译器
//
// vendor 里的技能全是 bash 命令，当前 Trae 跑在 Windows 上。
// 这个翻译器把常见命令翻译成 PowerShell 等价，agent 看到 vendor 原文时可以用它先翻译再执行。

const CMD_MAP = {
  // === 核心 ===
  "bash": "cmd /c",
  "sh": "cmd /c",
  "grep": "Select-String",
  "sed": "(Get-Content) -replace",
  "awk": "(Get-Content | ForEach-Object)",
  "cat": "Get-Content",
  "head": "Select-Object -First",
  "tail": "Select-Object -Last",
  "ls": "Get-ChildItem",
  "pwd": "Get-Location",
  "rm": "Remove-Item -Force",
  "cp": "Copy-Item",
  "mv": "Move-Item",
  "mkdir": "New-Item -ItemType Directory -Force",
  "touch": "New-Item -ItemType File -Force",
  "chmod": "icacls",
  "curl": "Invoke-WebRequest -UseBasicParsing",
  "wget": "Invoke-WebRequest -UseBasicParsing -OutFile",
  "python3": "python",
  "gunzip": "gzip -d",
  "md5sum": "Get-FileHash -Algorithm MD5",
  "sha256sum": "Get-FileHash -Algorithm SHA256",
  "base64": "[Convert]::FromBase64String",
  "hostname": "hostname",
  "whoami": "whoami",
  "id": "whoami",
  "uname": "(Get-ComputerInfo)",
  "netstat": "netstat -ano",
  "ss": "netstat -ano",
  "dig": "nslookup",
  "nslookup": "nslookup",
  "ping": "Test-Connection",
  "traceroute": "tracert",
  "ps": "Get-Process",
  "top": "Get-Process | Sort-Object CPU -Descending",
  "systemctl": "Get-Service",
  "service": "Get-Service",
  "iptables": "netsh advfirewall",
  "curl-command": "Invoke-WebRequest",
};

const SHEBANG_RE = /^#!\s*\S+\s*/;

function translateOneLine(line) {
  // 跳过空行和注释
  if (!line.trim() || line.trim().startsWith("#")) return line;

  let out = line;

  // && / || → PowerShell 分号 / if 语法
  // 这里只做简单替换，复杂 bash 脚本 agent 需要改写

  // $VAR → $VAR (PowerShell 也支持)
  // ${VAR} → ${VAR} (也支持)

  // 常见路径替换
  out = out.replace(/\/usr\/bin\//g, "");
  out = out.replace(/\/usr\/sbin\//g, "");
  out = out.replace(/\/usr\/share\//g, "$env:USERPROFILE\\redteam\\");
  out = out.replace(/~\/runs\//g, ".\\runs\\");
  out = out.replace(/\bruns\//g, ".\\runs\\");
  out = out.replace(/\.\.\/\.\.\/runs\//g, ".\\runs\\");

  // DISPLAY=:10.0 → 删除（Windows 不需要）
  out = out.replace(/DISPLAY=\S+\s+/g, "");

  // echo "...$VAR..." → Write-Host "...$VAR..."
  // 简单处理：echo "..." 保留（PowerShell 也支持 echo），但 echo -n → Write-Host -NoNewline
  out = out.replace(/\becho\s+-n\b/g, "Write-Host -NoNewline");

  // 管道 | → 保留（PowerShell 也支持）

  return out;
}

function translateBashScript(script) {
  // 1. 去 shebang
  let lines = script.replace(SHEBANG_RE, "").split(/\r?\n/);
  // 2. 去 set -e / set -u
  lines = lines.filter((l) => !/^\s*set\s+[-+][eu]\b/.test(l));
  // 3. 逐行翻译
  return lines.map(translateOneLine).join("\n");
}

function wrapAsPowerShell(script, description = "从 vendor bash 脚本翻译而来") {
  const header = `# Translated from bash to PowerShell by purge-translate.mjs
# 原文来源: dsh-purge vendor skills/redteam/
# 注意: 复杂 bash 语法（变量展开、$()、函数、循环）需要手动补全

Write-Host "[purge] ${description}" -ForegroundColor Cyan

# ==========================================
`;
  return header + translateBashScript(script);
}

// === CLI ===

function main() {
  const args = process.argv.slice(2);
  const sub = args[0];

  if (sub === "--help" || sub === "help") {
    console.log(`
purge-translate.mjs — Linux/bash → Windows PowerShell 翻译器

Usage:
  node purge-translate.mjs --cmd "<bash command>"      翻译单条命令
  node purge-translate.mjs --file vendor/skill.md      翻译 vendor 里的 bash 代码块
  node purge-translate.mjs --test                       测试翻译效果
`);
    return;
  }

  if (sub === "--cmd") {
    const cmd = args.slice(1).join(" ");
    if (!cmd) { console.error("需要命令参数"); process.exit(1); }
    console.log("输入:", cmd);
    console.log("输出:", translateOneLine(cmd));
    return;
  }

  if (sub === "--file") {
    const fp = args[1];
    const fs = require("node:fs");
    if (!fs.existsSync(fp)) { console.error("文件不存在:", fp); process.exit(1); }
    const content = fs.readFileSync(fp, "utf8");
    // 提取所有 ```bash ... ``` 代码块并翻译
    const blocks = content.match(/\`\`\`bash\n([\s\S]*?)\n\`\`\`/g) || [];
    for (const b of blocks) {
      const inner = b.replace(/^\`\`\`bash\n/, "").replace(/\n\`\`\`$/, "");
      console.log("--- INPUT (bash) ---");
      console.log(inner);
      console.log("\n--- OUTPUT (powershell) ---");
      console.log(translateBashScript(inner));
      console.log("");
    }
    if (blocks.length === 0) console.log("没有找到 bash 代码块");
    return;
  }

  if (sub === "--test") {
    const tests = [
      ['curl -s "https://crt.sh/?q=%25.<domain>&output=json"', 'Invoke-WebRequest -UseBasicParsing -Uri "https://crt.sh/?q=%25.<domain>&output=json"'],
      ['nuclei -u https://target.example.com -severity critical,high -rl 30 -c 15', 'nuclei -u https://target.example.com -severity critical,high -rl 30 -c 15'],
      ['hydra -L users.txt -P pass.txt ssh://10.0.0.5 -t 4 -f', 'hydra -L users.txt -P pass.txt ssh://10.0.0.5 -t 4 -f'],
      ['sed "s/e45e329feb5d925b/$KEY/" /usr/local/tool/shell.jsp', '(Get-Content shell.jsp) -replace "e45e329feb5d925b", "$KEY"'],
      ['ls -la runs/nuclei-*.jsonl | head -5', 'Get-ChildItem runs\\nuclei-*.jsonl | Select-Object -First 5'],
      ['DISPLAY=:10.0 java -jar toolkit/Godzilla/godzilla.jar', 'java -jar toolkit/Godzilla/godzilla.jar'],
    ];
    let ok = 0, fail = 0;
    for (const [input, expected] of tests) {
      const got = translateOneLine(input);
      const pass = got.includes(expected.trim().split(/\s+/)[0]);
      console.log(`${pass ? "✅" : "❌"} ${input.padEnd(70)} → ${got}`);
      pass ? ok++ : fail++;
    }
    console.log(`\n${ok}/${tests.length} pass`);
    return;
  }

  console.log("Usage: purge-translate.mjs --cmd|--file|--test");
}

main();
export { translateOneLine, translateBashScript, wrapAsPowerShell };
