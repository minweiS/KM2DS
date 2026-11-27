# 在仓库根目录运行：一键打包
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    # 不写死某个安装路径：先看 $env:PYTHON，再试 PATH 里的 python / py -3。
    # 谁能 import PyInstaller 与 PyQt5 就用谁（退出码为 0 才算能）。
    $cands = @()
    if ($env:PYTHON) { $cands += @{ exe = $env:PYTHON; args = @() } }
    $cands += @{ exe = "python"; args = @() }
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $cands += @{ exe = "py"; args = @("-3") }
    }
    $py = $null
    foreach ($c in $cands) {
        $argv = @($c.args) + @("-c", "import PyInstaller, PyQt5")
        & $c.exe @argv 2>$null
        if ($LASTEXITCODE -eq 0) { $py = $c; break }
    }
    if (-not $py) {
        throw "需要带 PyInstaller 与 PyQt5 的 Python（pip install pyinstaller PyQt5），或用 `$env:PYTHON 指定解释器"
    }
    $argv = @($py.args) + @("-m", "PyInstaller", "-y", "packaging/km2ds.spec")
    & $py.exe @argv
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 失败（退出码 $LASTEXITCODE）" }
    Write-Host "`n产物：dist\KM2DS.exe（同目录 exe 通过 --km2ds / --overlay / --selftest 分派）"
}
finally { Pop-Location }
