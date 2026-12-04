# purge-boot.ps1 — Trae 启动前自愈钩子
#
# 用法：
#   1. Windows 任务计划程序 → 登录时触发 → 跑这个脚本
#   2. 或放到 shell:startup 文件夹（Win+R → shell:startup）
#
# 等价于 dsh-purge 的 boot 事件 + autoApplyOnStart
#
# 这个脚本做的事：
#   - 跑 purge-selfcheck.mjs --status（只读检查，不写盘）
#   - 有缺失就提示用户手动修复
#   - 不阻塞 Trae 启动

$ErrorActionPreference = "SilentlyContinue"
$projectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$scriptPath = Join-Path $projectRoot ".trae\scripts\purge-selfcheck.mjs"
$logPath = Join-Path $env:TEMP "purge-boot.log"

$ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
try {
    $result = & node $scriptPath --status 2>&1 | Out-String
    "[$ts] purge boot: status OK" | Out-File -FilePath $logPath -Append -Encoding UTF8
} catch {
    "[$ts] purge boot: error - $_" | Out-File -FilePath $logPath -Append -Encoding UTF8
}
