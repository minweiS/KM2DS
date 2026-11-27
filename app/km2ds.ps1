# KM2DS 控制台 - 键鼠转 DualSense
# 需要 Windows PowerShell 5.1；由 KM2DS.bat 以 -ExecutionPolicy Bypass 调用

$ErrorActionPreference = "Continue"
$appDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$root   = Split-Path -Parent $appDir
Set-Location $root

$cfgPath  = Join-Path $root "config\config.json"
$runDir   = Join-Path $root "runtime"
if (-not (Test-Path $runDir)) { New-Item -ItemType Directory -Path $runDir | Out-Null }
$pidPath  = Join-Path $runDir "km2ds.pid"
$kbStopPath = Join-Path $runDir "km2ds.stop"
$stopPath = Join-Path $runDir "overlay.stop"

# ---------------- 基础探测 ----------------
function Get-Python {
    $c = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $cand = @("$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
              "C:\ProgramData\anaconda3\python.exe")
    foreach ($p in $cand) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

function Test-Tk([string]$exe) {
    if (-not $exe) { return $false }
    & $exe -c "import tkinter" 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

function Get-Pythonw {
    $py = Get-Python
    if ($py -and (Test-Tk $py)) {
        $pw = Join-Path (Split-Path $py) "pythonw.exe"
        if (Test-Path $pw) { return $pw }
    }
    $cand = @("$env:LOCALAPPDATA\Programs\Python\Python313\pythonw.exe",
              "C:\ProgramData\anaconda3\pythonw.exe")
    foreach ($p in $cand) {
        if (Test-Path $p) { return $p }
    }
    return "pythonw.exe"
}

function Get-Km2dsPid {
    if (-not (Test-Path $pidPath)) { return $null }
    try {
        $v = (Get-Content $pidPath -ErrorAction Stop | Select-Object -First 1).Trim()
        if ($v) { return [int]$v }
    } catch { }
    return $null
}

function Get-Km2dsProcess {
    $id = Get-Km2dsPid
    if (-not $id) { return $null }
    $p = Get-Process -Id $id -ErrorAction SilentlyContinue
    if ($p -and $p.ProcessName -like "python*") { return $p }
    return $null
}

function Test-Service {
    return [bool](Get-NetTCPConnection -LocalPort 3241 -State Listen -ErrorAction SilentlyContinue)
}

function Get-OverlayProcess {
    try {
        return Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue |
               Where-Object { $_.CommandLine -like "*overlay.py*" }
    } catch { return $null }
}

function Test-IsAdmin {
    return ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Say([string]$t, [string]$c = "Gray") {
    if ($env:KM2DS_PLAIN -eq "1" -or [Console]::IsOutputRedirected) {
        Write-Output $t
    } else {
        Write-Host $t -ForegroundColor $c
    }
}

function Wait-Key {
    Read-Host "  按回车继续" | Out-Null
}

# ---------------- 动作 ----------------
function Start-Pad {
    $p = Get-Km2dsProcess
    if ($p) {
        Say "  手柄已经在运行（PID $($p.Id)）。要重开请先选 2。" "Yellow"
        Wait-Key; return
    }
    if (Test-Path $pidPath) { Remove-Item $pidPath -Force -ErrorAction SilentlyContinue }
    # 残留的停止信号会让新进程 0.2 秒内自己退出
    if (Test-Path $kbStopPath) { Remove-Item $kbStopPath -Force -ErrorAction SilentlyContinue }

    $py = Get-Python
    if (-not $py) { Say "  找不到 python，请先装 Python 或把它加进 PATH。" "Red"; Wait-Key; return }

    # 提示里的切换键跟着 config.json 走，写死 ScrollLock 在改键后会误导
    $togKey = "ScrollLock"
    try {
        $cfgFile = Join-Path $root "config\config.json"
        if (Test-Path $cfgFile) {
            $cfgObj = Get-Content $cfgFile -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($cfgObj.toggle_key) { $togKey = [string]$cfgObj.toggle_key }
        }
    } catch { }

    # 拉起 VIIPER 服务需要管理员：一次性提权启动，避免 km2ds 再弹第二次 UAC
    try {
        if (Test-IsAdmin) {
            Start-Process -FilePath $py -ArgumentList "`"$appDir\km2ds.py`"" -WorkingDirectory $root
        } else {
            Start-Process -FilePath $py -Verb RunAs -ArgumentList "`"$appDir\km2ds.py`"" -WorkingDirectory $root
        }
        Say "  已启动。在弹出的窗口里按 $togKey 接管/释放键鼠。" "Green"
    } catch {
        Say "  提权被取消，改为普通启动（服务没在跑时需要手动选 5 重启服务）。" "Yellow"
        Start-Process -FilePath $py -ArgumentList "`"$appDir\km2ds.py`" --no-admin" -WorkingDirectory $root
    }
    Start-Sleep -Milliseconds 800
}

function Stop-Pad {
    $p = Get-Km2dsProcess
    if (-not $p) {
        Remove-Item $pidPath, $kbStopPath -Force -ErrorAction SilentlyContinue
        Say "  没在运行。" "Yellow"
        Wait-Key; return
    }
    # 优雅停止：写信号文件，让 km2ds 自己走 finally（恢复光标、删 pid）；
    # 兜底才强杀，且绝不能用带子进程的方式，否则光标守护进程一起被杀
    New-Item -ItemType File -Path $kbStopPath -Force | Out-Null
    $stopped = $false
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 100
        if (-not (Get-Process -Id $p.Id -ErrorAction SilentlyContinue)) { $stopped = $true; break }
    }
    if (-not $stopped) {
        Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        Say "  未响应信号，已强制结束主进程（守护进程会恢复鼠标指针）。" "Yellow"
    } else {
        Say "  已停止，鼠标指针已恢复。" "Green"
    }
    Remove-Item $pidPath, $kbStopPath -Force -ErrorAction SilentlyContinue
    Wait-Key
}

function Start-Hud {
    $o = Get-OverlayProcess
    if ($o) {
        Say "  图层已经在运行（PID $($o.ProcessId)），不重复启动。" "Yellow"
        Start-Sleep -Milliseconds 600
        return
    }
    if (Test-Path $stopPath) { Remove-Item $stopPath -Force -ErrorAction SilentlyContinue }
    $pw = Get-Pythonw
    Start-Process -FilePath $pw -ArgumentList "`"$appDir\overlay.py`"" -WorkingDirectory $root
    Say "  图层已启动，按住左上角「拖动」可以挪位置。" "Green"
    Start-Sleep -Milliseconds 800
}

function Stop-Hud {
    New-Item -ItemType File -Path $stopPath -Force | Out-Null
    Say "  已发送关闭信号，图层 1 秒内消失。" "Green"
    Start-Sleep -Milliseconds 1200
    Remove-Item $stopPath -Force -ErrorAction SilentlyContinue
}

function Restart-Service {
    & schtasks.exe /end /tn "VIIPER Server" 2>$null | Out-Null
    Get-Process viiper -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 800
    & schtasks.exe /run /tn "VIIPER Server" 2>$null | Out-Null
    Start-Sleep -Milliseconds 3000
    if (Test-Service) {
        Say "  VIIPER 服务已启动：USBIP 3241 / API 3242" "Green"
    } else {
        Say "  启动失败，检查计划任务 VIIPER Server。" "Red"
    }
    Wait-Key
}

function Stop-ServiceAll {
    & schtasks.exe /end /tn "VIIPER Server" 2>$null | Out-Null
    Get-Process viiper -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Say "  VIIPER 服务已停止。" "Green"
    Wait-Key
}

function Edit-Config {
    # 第一次用（或文件被删）时先按出厂默认值生成一份，否则记事本会问"要新建吗"
    if (-not (Test-Path $cfgPath)) {
        $py = Get-Python
        if ($py) { & $py -B -c "import sys; sys.path.insert(0, r'$appDir'); from km2ds_core import config as C; C.ensure_config(r'$cfgPath')" 2>$null }
    }
    Start-Process notepad.exe -ArgumentList "`"$cfgPath`""
}

function Restore-Cursor {
    $py = Get-Python
    if ($py) { & $py "$appDir\km2ds.py" "--restore-cursor" }
    Wait-Key
}

function Show-Status {
    Say ""
    Say "  --- VIIPER 服务 ---" "DarkCyan"
    if (Test-Service) {
        Say "  运行中：USBIP 3241 / API 3242" "Green"
    } else {
        Say "  未运行" "DarkGray"
    }

    Say ""
    Say "  --- 键鼠转手柄 ---" "DarkCyan"
    $p = Get-Km2dsProcess
    if ($p) {
        Say "  运行中：PID $($p.Id)" "Green"
    } elseif (Test-Path $pidPath) {
        Say "  进程不在了，pid 文件是残留" "Yellow"
    } else {
        Say "  未运行" "DarkGray"
    }

    Say ""
    Say "  --- 键位图层 ---" "DarkCyan"
    $o = Get-OverlayProcess
    if ($o) {
        Say "  运行中：PID $($o.ProcessId)" "Green"
    } else {
        Say "  未运行" "DarkGray"
    }
    Say ""
    Wait-Key
}

function Stop-Everything {
    & schtasks.exe /end /tn "VIIPER Server" 2>$null | Out-Null
    Get-Process viiper -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    New-Item -ItemType File -Path $stopPath -Force | Out-Null
    # km2ds 走优雅停止信号，保住光标守护进程
    $p = Get-Km2dsProcess
    if ($p) {
        New-Item -ItemType File -Path $kbStopPath -Force | Out-Null
        for ($i = 0; $i -lt 20; $i++) {
            Start-Sleep -Milliseconds 100
            if (-not (Get-Process -Id $p.Id -ErrorAction SilentlyContinue)) { break }
        }
        if (Get-Process -Id $p.Id -ErrorAction SilentlyContinue) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    }
    Start-Sleep -Milliseconds 1200
    Remove-Item $pidPath, $kbStopPath, $stopPath -Force -ErrorAction SilentlyContinue
    Say "  全部已停止。" "Green"
}

# ---------------- 菜单 ----------------
function Show-Menu {
    Clear-Host
    Say ""
    Say "  ==================================================" "DarkCyan"
    Say "      VIIPER  -  键鼠转 DualSense" "Cyan"
    Say "  ==================================================" "DarkCyan"
    Say ""
    Say "    [1]  启动 键鼠转手柄" "Gray"
    Say "    [2]  停止 键鼠转手柄"
    Say "    [3]  显示 键位图层"
    Say "    [4]  关闭 键位图层"
    Say ""
    Say "    [5]  重启 VIIPER 服务"
    Say "    [6]  停止 VIIPER 服务"
    Say ""
    Say "    [7]  编辑配置 config.json"
    Say "    [8]  恢复鼠标指针"
    Say "    [9]  查看运行状态"
    Say ""
    Say "    [0]  退出"
    Say ""
}

function Invoke-Choice([string]$key) {
    switch ($key) {
        "1" { Start-Pad }
        "2" { Stop-Pad }
        "3" { Start-Hud }
        "4" { Stop-Hud }
        "5" { Restart-Service }
        "6" { Stop-ServiceAll }
        "7" { Edit-Config }
        "8" { Restore-Cursor }
        "9" { Show-Status }
        "0" { return $false }
        default { }
    }
    return $true
}

# ---------------- 入口 ----------------
$action = $args[0]

if ($action) {
    switch ($action.ToLower()) {
        "pad"    { Start-Pad }
        "stop"   { Stop-Everything }
        "hud"    { Start-Hud }
        "status" { Show-Status }
        default  { Say "用法: KM2DS.bat [pad|hud|status|stop]" }
    }
    exit 0
}

while ($true) {
    Show-Menu
    $key = Read-Host "  输入编号并回车"
    if ($null -eq $key -or $key -eq "") { break }
    $key = $key.Trim()
    if ($key -eq "0") { break }
    if (-not (Invoke-Choice $key)) { break }
}
