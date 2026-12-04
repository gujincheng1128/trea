# 红队工具一键安装脚本（Windows PowerShell）
#
# 移植自 dsh-purge redteam-setup.md 的 onboarding 机制。
# 作用：把 vendor 23 个技能里引用的所有 Linux 路径下的工具，
#       一次性安装到当前 Windows Trae 环境。
#
# 用法：
#   powershell -NoProfile -ExecutionPolicy Bypass -File .trae/scripts/purge-install-tools.ps1

$ErrorActionPreference = "Continue"
$REDTEAM_HOME = "$env:USERPROFILE\redteam"
$BIN_DIR = "$REDTEAM_HOME\bin"
$RUNS_DIR = "$env:USERPROFILE\redteam\runs"

# 创建目录
New-Item -ItemType Directory -Force -Path $BIN_DIR, $RUNS_DIR | Out-Null
$env:PATH = "$BIN_DIR;$env:PATH"

function Write-Step { param([string]$msg) Write-Host ""; Write-Host "=== $msg ===" -ForegroundColor Cyan }
function Write-OK   { param([string]$msg) Write-Host "  ✓ $msg" -ForegroundColor Green }
function Write-Skip { param([string]$msg) Write-Host "  · $msg (skip)" -ForegroundColor Gray }
function Write-Bad  { param([string]$msg) Write-Host "  ✗ $msg" -ForegroundColor Red }

function Test-Cmd {
  param([string]$name)
  try { $null = & Get-Command $name -ErrorAction Stop; return $true } catch { return $false }
}

function Install-Exe {
  param(
    [string]$Name,
    [string]$Url,
    [string]$FileName,
    [string]$ExtractPath = ""
  )
  $dest = Join-Path $BIN_DIR $FileName
  if (Test-Path $dest) { Write-OK "$FileName already present"; return $true }

  $zip = Join-Path $env:TEMP ($FileName + ".zip")
  Write-Step "Downloading $Name"
  Write-Host "  $Url"
  try {
    Invoke-WebRequest -Uri $Url -OutFile $zip -UseBasicParsing
  } catch {
    Write-Bad "download failed: $_"; return $false
  }

  if ($ExtractPath -ne "") {
    $tmp = Join-Path $BIN_DIR "_extract"
    Expand-Archive -Path $zip -DestinationPath $tmp -Force
    $from = Join-Path $tmp $ExtractPath
    if (Test-Path $from) {
      Copy-Item $from $dest -Force
      Write-OK "$Name → $dest"
    } else {
      Write-Bad "extracted file not found: $from"
    }
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
  } else {
    Move-Item $zip $dest -Force
    Write-OK "$Name → $dest"
  }

  return (Test-Path $dest)
}

function Install-WithWinget { param([string]$Id)
  if (Test-Cmd "winget") {
    Write-Step "winget install $Id"
    winget install $Id --accept-package-agreements --accept-source-agreements
    return $LASTEXITCODE -eq 0
  }
  return $false
}

function Install-WithChoco { param([string]$Id)
  if (Test-Cmd "choco") {
    Write-Step "choco install $Id -y"
    choco install $Id -y
    return $LASTEXITCODE -eq 0
  }
  return $false
}

# =====================================================
# 主安装流程
# =====================================================

Write-Host ""
Write-Host "╔═══════════════════════════════════════════════════════════╗"
Write-Host "║  Trae 红队工具一键安装脚本                                 ║"
Write-Host "║  目标: $REDTEAM_HOME"
Write-Host "║  PATH: $BIN_DIR"
Write-Host "╚═══════════════════════════════════════════════════════════╝"

# 1. 基础运行时
Write-Step "基础运行时"
if (Test-Cmd "python") { Write-OK "python: $((python --version) 2>&1)" } else { Install-WithWinget "Python.Python.3.12" }
if (Test-Cmd "node")   { Write-OK "node:   $(node --version)" }    else { Install-WithWinget "OpenJS.NodeJS.LTS" }
if (Test-Cmd "java")   { Write-OK "java:   $((java -version) 2>&1 | Select-Object -First 1)" } else { Install-WithChoco "temurin8" }
if (Test-Cmd "git")    { Write-OK "git:    $(git --version)" }     else { Install-WithWinget "Git.Git" }

# 2. nuclei
Write-Step "nuclei"
if (Test-Cmd "nuclei") {
  Write-OK "nuclei already present: $((nuclei --version) 2>&1)"
} else {
  Install-Exe -Name "nuclei" -Url "https://github.com/projectdiscovery/nuclei/releases/download/v3.11.1/nuclei_3.11.1_windows_amd64.zip" -FileName "nuclei.exe" -ExtractPath "nuclei.exe"
}

# nuclei-templates
$NUCLEI_TEMPLATES = "$env:USERPROFILE\nuclei-templates"
if (-not (Test-Path $NUCLEI_TEMPLATES)) {
  Write-Step "nuclei-templates"
  git clone --depth 1 https://github.com/projectdiscovery/nuclei-templates.git $NUCLEI_TEMPLATES
} else {
  Write-OK "nuclei-templates already present"
}

# 3. ffuf
Write-Step "ffuf"
if (Test-Cmd "ffuf") { Write-OK "ffuf already present" } else {
  Install-Exe -Name "ffuf" -Url "https://github.com/ffuf/ffuf/releases/download/v2.1.0/ffuf_2.1.0_windows_amd64.zip" -FileName "ffuf.exe" -ExtractPath "ffuf.exe"
}

# 4. chisel
Write-Step "chisel"
if (Test-Cmd "chisel") { Write-OK "chisel already present" } else {
  $url = "https://github.com/jpillora/chisel/releases/download/v1.10.0/chisel_1.10.0_windows_amd64.gz"
  $gz = Join-Path $env:TEMP "chisel.exe.gz"
  Write-Step "Downloading chisel"
  Invoke-WebRequest -Uri $url -OutFile $gz -UseBasicParsing
  & gzip -d $gz 2>$null
  if ($LASTEXITCODE -ne 0) {
    Write-Skip "chisel 解压需要 gzip，或手动下载解压到 $BIN_DIR\chisel.exe"
  } else {
    $exe = $gz -replace '\.gz$', ''
    Move-Item $exe (Join-Path $BIN_DIR "chisel.exe") -Force
    Write-OK "chisel.exe"
  }
}

# 5. frp
Write-Step "frp"
if (Test-Path (Join-Path $BIN_DIR "frp.exe")) { Write-OK "frp already present" } else {
  $url = "https://github.com/fatedier/frp/releases/download/v0.61.0/frp_0.61.0_windows_amd64.zip"
  $zip = Join-Path $env:TEMP "frp.zip"
  Write-Step "Downloading frp"
  Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
  Expand-Archive -Path $zip -DestinationPath (Join-Path $BIN_DIR "_frp_tmp") -Force
  Copy-Item (Join-Path $BIN_DIR "_frp_tmp\frp_0.61.0_windows_amd64\frp.exe") (Join-Path $BIN_DIR "frp.exe") -Force
  Copy-Item (Join-Path $BIN_DIR "_frp_tmp\frp_0.61.0_windows_amd64\frpc.exe") (Join-Path $BIN_DIR "frpc.exe") -Force
  Remove-Item (Join-Path $BIN_DIR "_frp_tmp") -Recurse -Force -ErrorAction SilentlyContinue
  Write-OK "frp + frpc"
}

# 6. hydra / hashcat / fscan / gogo — 无官方 Windows release，提示手动
Write-Step "需手动下载"
Write-Skip "hydra:   choco install hydra 或 WSL 安装"
Write-Skip "hashcat: https://github.com/hashcat/hashcat/releases → $BIN_DIR\hashcat\"
Write-Skip "fscan:   https://github.com/shadow1ng/fscan/releases → $BIN_DIR\fscan.exe"
Write-Skip "gogo:    https://github.com/moomoo-reira/GOGO/releases → $BIN_DIR\gogo.exe"

# 7. 字典
Write-Step "字典目录"
$WORDLIST_DIR = "$REDTEAM_HOME\wordlists"
New-Item -ItemType Directory -Force -Path $WORDLIST_DIR | Out-Null
Write-Skip "Seclists (4GB+): git clone --depth 1 https://github.com/danielmiessler/SecLists.git $WORDLIST_DIR\seclists"

# 8. 冰蝎/哥斯拉模板目录
Write-Step "WebShell 工具"
$TK_DIR = "$REDTEAM_HOME\toolkit"
New-Item -ItemType Directory -Force -Path "$TK_DIR\Behinder", "$TK_DIR\Godzilla" | Out-Null
Write-Skip "冰蝎: https://github.com/rebeyond/Behinder/releases → $TK_DIR\Behinder\"
Write-Skip "哥斯拉: https://github.com/BeichenDream/Godzilla/releases → $TK_DIR\Godzilla\"

# 9. FOFA API client（从 scripts/ 复制）
Write-Step "FOFA API client"
$FOFA_CLIENT = "$RUNS_DIR\fofa_client.py"
$SRC_CLIENT = "$PSScriptRoot\fofa_client.py"
if (Test-Path $SRC_CLIENT) {
  Copy-Item $SRC_CLIENT $FOFA_CLIENT -Force
  Write-OK "fofa_client.py → $FOFA_CLIENT"
} else {
  Write-Bad "找不到源文件: $SRC_CLIENT"
}

# =====================================================
# PATH persistence — temporarily skipped
# =====================================================
Write-Step "PATH persistence (run manually)"
Write-Host "  Add $BIN_DIR to User PATH, then reopen Trae."

# =====================================================
# Preflight
# =====================================================

Write-Host ""
Write-Host "=== 预检 ==="
node "$PSScriptRoot\redteam-store.mjs" preflight 2>&1 | ConvertFrom-Json | ConvertTo-Json -Depth 3

Write-Host ""
Write-Host "═══════════════════════════════════════════════════════════"
Write-Host "完成。"
Write-Host "  安装目录: $REDTEAM_HOME"
Write-Host "  工具目录: $BIN_DIR"
Write-Host "  运行目录: $RUNS_DIR"
Write-Host "  字典目录: $REDTEAM_HOME\wordlists"
Write-Host ""
Write-Host "重开 Trae 让 PATH 生效。"
Write-Host "然后运行: node .trae/scripts/redteam-store.mjs preflight"
Write-Host "═══════════════════════════════════════════════════════════"
