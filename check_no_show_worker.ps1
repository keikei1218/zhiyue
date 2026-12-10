# ============================================================
#  智约平台 - NO_SHOW worker 状态检查
#  用法：powershell -ExecutionPolicy Bypass -File .\check_no_show_worker.ps1
#  检查项：进程 / advisory lock 状态文件 / 统计 / 最近成功扫描 / 日志
# ============================================================

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $ProjectRoot "backend"
$StatusFile = Join-Path $BackendDir ".no_show_worker_status.json"
$LogFile = Join-Path $BackendDir "logs\no_show_worker.log"
$Python = Join-Path $BackendDir ".venv\Scripts\python.exe"
$PidHelper = Join-Path $BackendDir "find_no_show_worker_pid.py"

Write-Host ""
Write-Host "============================================================"
Write-Host "  智约 NO_SHOW Worker 状态检查"
Write-Host "============================================================"
Write-Host ""

function Write-Result {
    param([string]$Name, [bool]$Pass, [string]$Detail = "")
    if ($Pass) {
        Write-Host ("  [PASS] " + $Name) -ForegroundColor Green
    } else {
        Write-Host ("  [FAIL] " + $Name) -ForegroundColor Red
    }
    if ($Detail -ne "") {
        Write-Host ("         " + $Detail) -ForegroundColor Gray
    }
}

# ---- 1. 进程 ----
Write-Host "[1] 检查 NO_SHOW worker 进程 ..."
$pids = @()
if (Test-Path $Python) {
    $raw = & $Python $PidHelper 2>$null
    foreach ($line in $raw) {
        if ($line -match '^\d+$') { $pids += $line.Trim() }
    }
}
if ($pids.Count -gt 0) {
    Write-Result "worker 进程存在" $true ("PID=" + ($pids -join ","))
} else {
    Write-Result "worker 进程存在" $false "未运行。请执行 start_no_show_worker.bat"
}

# ---- 2. 状态文件 ----
Write-Host "[2] 检查状态文件 ..."
if (Test-Path $StatusFile) {
    try {
        $st = Get-Content -Raw -Encoding UTF8 $StatusFile | ConvertFrom-Json
        Write-Result "状态文件可读" $true ("health=" + $st.health + ", app_env=" + $st.app_env)
        Write-Host ("         started_at         = " + $st.started_at) -ForegroundColor Gray
        Write-Host ("         last_success_scan  = " + $st.last_success_scan_at) -ForegroundColor Gray
        Write-Host ("         scans              = " + $st.scans) -ForegroundColor Gray
        Write-Host ("         settled/skipped/fail = " + $st.settled + "/" + $st.skipped + "/" + $st.failed) -ForegroundColor Gray
        Write-Host ("         exit_code/reason   = " + $st.exit_code + "/" + $st.exit_reason) -ForegroundColor Gray
        if ($pids.Count -gt 0 -and $st.health -eq "running") {
            Write-Result "进程与健康状态一致" $true ""
        } elseif ($pids.Count -eq 0 -and $st.health -eq "stopped") {
            Write-Result "进程与健康状态一致" $true "worker 已正常退出"
        } else {
            Write-Result "进程与健康状态一致" $false "进程与状态文件不一致，建议重启 worker"
        }
    } catch {
        Write-Result "状态文件可读" $false ("解析失败: " + $_.Exception.Message)
    }
} else {
    Write-Result "状态文件可读" $false "未找到 $StatusFile"
}

# ---- 3. 日志 ----
Write-Host "[3] 检查结构化日志 ..."
if (Test-Path $LogFile) {
    $item = Get-Item $LogFile
    Write-Result "日志文件存在" $true ("大小=" + $item.Length + " bytes, 更新=" + $item.LastWriteTime)
    Write-Host "         最近 5 行：" -ForegroundColor Gray
    Get-Content -Tail 5 -Encoding UTF8 $LogFile | ForEach-Object { Write-Host ("           " + $_) -ForegroundColor DarkGray }
} else {
    Write-Result "日志文件存在" $false "尚未生成日志"
}

# ---- 4. FastAPI 不受影响 ----
Write-Host "[4] 检查 FastAPI 是否仍可用 ..."
try {
    $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 5
    Write-Result "FastAPI /api/health" ($resp.code -eq 0) ("status=" + $resp.data.status)
} catch {
    Write-Host "  [INFO] FastAPI 未启动或不可达（与 worker 停止无关）" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "============================================================"
Write-Host "  检查完成"
Write-Host "============================================================"
Write-Host ""
