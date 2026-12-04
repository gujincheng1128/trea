# 快捷启动脚本 - 429 监听器
# 用法：
#   .\run-monitor.ps1              # 前台运行（Ctrl+C 停止）
#   .\run-monitor.ps1 -Daemon      # 后台守护进程模式
#   .\run-monitor.ps1 -Stop        # 停止后台进程
#   .\run-monitor.ps1 -Status       # 查看运行状态

param(
    [switch]$Daemon,
    [switch]$Stop,
    [switch]$Status
)

$scriptDir = Split-Path $MyInvocation.MyCommand.Path -Parent
$monitorScript = Join-Path $scriptDir 'scripts\monitor-429.ps1'

# PID 文件路径（用于后台进程控制）
$pidFile = Join-Path $env:TEMP 'trae-429-monitor.pid'

if ($Status) {
    if (Test-Path $pidFile) {
        $pid = Get-Content $pidFile
        if (Get-Process -Id $pid -ErrorAction SilentlyContinue) {
            Write-Host "监听器运行中 (PID: $pid)"
        } else {
            Write-Host "监听器未运行 (僵尸 PID: $pid)"
            Remove-Item $pidFile -Force
        }
    } else {
        Write-Host "监听器未运行"
    }
    exit 0
}

if ($Stop) {
    if (Test-Path $pidFile) {
        $pid = Get-Content $pidFile
        if (Get-Process -Id $pid -ErrorAction SilentlyContinue) {
            Stop-Process -Id $pid
            Write-Host "已停止监听器 (PID: $pid)"
        } else {
            Write-Host "监听器进程不存在"
        }
        Remove-Item $pidFile -Force
    } else {
        Write-Host "未找到监听器进程文件"
    }
    exit 0
}

# 启动监听器
if ($Daemon) {
    # 后台启动
    $logFile = "C:\trae\logs\429-monitor.log"
    $logDir = Split-Path $logFile -Parent
    if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'powershell.exe'
    $psi.Arguments = "-NoProfile -WindowStyle Hidden -File `"$monitorScript`" -Daemon -LogFile `"$logFile`""
    $psi.CreateNoWindow = $true
    $psi.UseShellExecute = $false

    $proc = [System.Diagnostics.Process]::Start($psi)
    $proc.Id | Out-File $pidFile
    Write-Host "监听器已启动 (PID: $($proc.Id))"
    Write-Host "日志文件: $logFile"
} else {
    # 前台运行
    Write-Host "429 监听器启动中... (Ctrl+C 停止)"
    & powershell.exe -NoProfile -File $monitorScript
}
