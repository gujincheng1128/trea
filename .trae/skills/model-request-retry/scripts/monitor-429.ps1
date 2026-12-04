# 背景版 429 监听器
# 持续监控 renderer.log，检测到 429 限流后按指数退避并触发重试
# 用法：
#   .\monitor-429.ps1                    # 前台运行（Ctrl+C 停止）
#   .\monitor-429.ps1 -Daemon           # 后台运行（写日志）
#   .\monitor-429.ps1 -IntervalMinutes 1 # 自定义检查间隔

param(
    [switch]$Daemon,
    [int]$IntervalMinutes = 1,
    [string]$LogFile = "",
    [switch]$NoRetry  # 仅检测不重试
)

$ErrorActionPreference = 'Stop'
$skillRoot = Split-Path $MyInvocation.MyCommand.Path -Parent

# 配置文件路径
$configFile = Join-Path $skillRoot 'config.json'
if (Test-Path $configFile) {
    $cfg = Get-Content $configFile -Raw | ConvertFrom-Json
    if ($cfg.PSObject.Properties.Match('intervalMinutes')) { $IntervalMinutes = $cfg.intervalMinutes }
    if ($cfg.PSObject.Properties.Match('windowMinutes')) { $WindowMinutes = $cfg.windowMinutes }
    if ($cfg.PSObject.Properties.Match('maxRetries')) { $MaxRetries = $cfg.maxRetries }
    if ($cfg.PSObject.Properties.Match('daemonLogFile')) { $DaemonLogFile = $cfg.daemonLogFile }
} else {
    $WindowMinutes = 10  # 检测窗口
    $MaxRetries = 5
    $DaemonLogFile = "$env:TEMP\trae-429-monitor.log"
}

if ($LogFile) { $DaemonLogFile = $LogFile }

# 计数器：同一 429 事件最多重试次数
$retryCount = 0
$lastEventId = ""

# 写日志函数
function Write-Log {
    param($msg, $level='INFO')
    $ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    $line = "[$ts] [$level] $msg"
    if ($Daemon) { $line | Out-File -FilePath $DaemonLogFile -Append -Encoding UTF8 }
    if ($level -eq 'ERROR' -or $level -eq 'WARN') { Write-Host $line }
}

# 指数退避等待
function Wait-Backoff {
    param($attempt)
    if ($attempt -gt $MaxRetries) { $attempt = $MaxRetries }
    $seconds = [Math]::Min(60, [Math]::Pow(2, $attempt))  # 2^n ≤ 60
    $seconds = [Math]::Round($seconds)
    Write-Log "等待 $seconds 秒（第 $attempt 次重试，指数退避）" "INFO"
    Start-Sleep -Seconds $seconds
}

# 检测 429 脚本
function Invoke-Detect429 {
    & (Join-Path $skillRoot 'detect-429.ps1') -WindowMinutes $WindowMinutes
}

# 主循环
Write-Log "429 监听器启动（间隔 $IntervalMinutes 分钟，窗口 $WindowMinutes 分钟，最大重试 $MaxRetries 次）"

while ($true) {
    try {
        $resultJson = Invoke-Detect429 2>$null
        $result = $resultJson | ConvertFrom-Json

        if ($result.found -and $result.ageMinutes -le $WindowMinutes -and $result.ageMinutes -ge 0) {
            # 生成唯一事件ID，防止同一 429 重复触发
            $eventId = "$($result.latestTime)_$($result.ageMinutes)"

            if ($eventId -ne $lastEventId) {
                $lastEventId = $eventId
                $retryCount = 0
                Write-Log "检测到最近一次 429：$($result.latestTime)，距今 $($result.ageMinutes) 分钟" "WARN"
            }

            if (-not $NoRetry -and $retryCount -lt $MaxRetries) {
                $retryCount++
                Wait-Backoff $retryCount

                # 触发重试：通过 VS Code extension 或直接调用
                # 这里示例为调用已注册的 SKILL.md
                try {
                    # 发送消息给当前会话，请求重试
                    $retryMsg = "/model-request-retry retry-last-task ageMinutes=$($result.ageMinutes) retryCount=$retryCount"
                    Write-Log "触发重试：$retryMsg" "INFO"
                    # TODO: 实际调用方式取决于 Trae 的消息派发 API
                } catch {
                    Write-Log "重试触发失败：$_" "ERROR"
                }
            }

            if ($retryCount -ge $MaxRetries) {
                Write-Log "连续 $MaxRetries 次重试仍失败，停止自动重试。请手动处理：换模型/换时段/检查配额" "ERROR"
            }
        }

        Start-Sleep -Seconds ($IntervalMinutes * 60)
    } catch {
        Write-Log "监听循环异常：$_" "ERROR"
        Start-Sleep -Seconds 30  # 出错后稍等再试
    }
}