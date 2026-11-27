# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：单个 exe，界面无控制台窗口。

用法（在仓库根目录）：
    pyinstaller -y packaging/km2ds.spec
产物：dist/KM2DS.exe，同一个 exe 通过参数区分角色：
    无参数        → 控制台（GUI）
    --km2ds …     → 键鼠转手柄后端
    --overlay …   → 屏幕键位提示
    --selftest    → 一键检测

注意：不打包 bin/viiper.exe 与 usbip-win2 安装包（GPL 与体积原因），
首次运行由控制台按需下载（见 docs/QUICKSTART.md）。
"""

import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
APP = os.path.join(ROOT, "app")

a = Analysis(
    [os.path.join(APP, "entry.py")],
    pathex=[APP],
    binaries=[],
    datas=[],
    hiddenimports=["i18n", "paths", "km2ds_core", "km2ds", "overlay", "gui"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["numpy", "pandas", "matplotlib", "test", "unittest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="KM2DS",
    debug=False,
    strip=False,
    upx=False,
    console=False,        # 窗口程序：不弹黑框（后端日志照旧写 runtime\km2ds.log）
    icon=None,
)
