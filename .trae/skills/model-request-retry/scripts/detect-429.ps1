<#
  检测 Trae renderer.log 中最近的模型请求 429 限流错误。

  输出 JSON：
    found        : 窗口期内是否存在 429
    latestTime   : 最近一次 429 的时间（本地时间字符串）
    ageMinutes   : 距今多少分钟
    count        : 窗口期内命中条数
    logFile      : 实际检查的日志文件

  用法：
    powershell -NoProfile -ExecutionPolicy Bypass -File detect-429.ps1 [-WindowMinutes 10]
#>
param(
    # 只关心最近 N 分钟内的 429（超出视为陈旧，不触发重试）
    [int]$WindowMinutes = 10,
    # 从日志尾部读取的行数，避免读取整份大日志
    [int]$TailLines = 5000
)

$ErrorActionPreference = 'SilentlyContinue'

$logsRoot = 'G:\trae\Trae\.trae-cn\Roaming\Trae CN\logs'

# 定位最新一次启动的日志目录（命名格式 YYYYMMDDTHHMMSS）
$dir = Get-ChildItem -Path $logsRoot -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match '^\d{8}T\d{6}$' } |
    Sort-Object Name -Descending |
    Select-Object -First 1

if (-not $dir) {
    Write-Output '{"found":false,"reason":"no-log-dir","count":0}'
    exit 0
}

$file = Join-Path $dir.FullName 'window1\renderer.log'
if (-not (Test-Path $file)) {
    Write-Output ('{"found":false,"reason":"no-renderer-log","logFile":"' + ($file -replace '\\','\\\\') + '","count":0}')
    exit 0
}

$now = Get-Date
$hits = @()

# 429 的实际日志形态（已验证）：
# [trae-chat-core] [ErrorHandler] Handling error event {...,"errorCode":4028,
#   "errorMessage":"{\"status\":429,\"title\":\"Too Many Requests\"} (HTTP Status: 429)"}
# 注意 errorCode 是 4028，真正的 429 藏在 errorMessage 里，故按 "Too Many Requests" 匹配。
Get-Content -Path $file -Tail $TailLines -ErrorAction SilentlyContinue | ForEach-Object {
    $line = $_
    if ($line -notmatch '\[ErrorHandler\]') { return }
    if ($line -notmatch 'Too Many Requests') { return }

    # 行首时间戳：2026-11-23T12:51:54.870+08:00
    if ($line -notmatch '^(\d{4}-\d{2}-\d{2}T[\d:.]+\+\d{2}:\d{2})') { return }

    $ts = $null
    try { $ts = [datetime]::Parse($Matches[1]) } catch { return }
    if (-not $ts) { return }

    $ageMin = ($now - $ts).TotalMinutes
    if ($ageMin -le $WindowMinutes -and $ageMin -ge 0) {
        $hits += [pscustomobject]@{ Age = $ageMin; Time = $ts }
    }
}

# 取「最近一次」429（Age 最小者），用于判断是否仍在限流窗口内
$newest = $hits | Sort-Object Age | Select-Object -First 1

$result = [ordered]@{
    found        = ($hits.Count -gt 0)
    count        = $hits.Count
    ageMinutes   = $(if ($newest) { [math]::Round($newest.Age, 1) } else { $null })
    latestTime   = $(if ($newest) { $newest.Time.ToString('yyyy-MM-dd HH:mm:ss') } else { $null })
    logFile      = $file
    windowMin    = $WindowMinutes
}

Write-Output ($result | ConvertTo-Json -Compress)
