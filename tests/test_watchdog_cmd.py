# -*- coding: utf-8 -*-
"""光标守护进程的命令行：打包后必须是 exe 自己带 --km2ds，不能是 exe 套 exe。"""
import os
import sys

import pytest

from km2ds_core import config


def test_source_mode_uses_python_and_script():
    cmd = config.watchdog_cmd(4321)
    assert cmd[-2:] == ["--watchdog", "4321"]
    assert cmd[1].endswith("km2ds.py")
    assert os.path.normcase(cmd[0]) == os.path.normcase(sys.executable)


def test_frozen_mode_uses_exe_itself(monkeypatch, tmp_path):
    exe = tmp_path / "KM2DS.exe"
    exe.write_bytes(b"")
    monkeypatch.setattr(config.paths, "is_frozen", lambda: True)
    monkeypatch.setattr(sys, "executable", str(exe))
    cmd = config.watchdog_cmd(4321)
    assert cmd == [str(exe), "--km2ds", "--watchdog", "4321"]
    # 不允许出现 "exe exe --watchdog"
    assert str(exe) not in cmd[1:]
    assert os.path.normcase(cmd[0]) == os.path.normcase(str(exe))


def test_entry_dispatches_watchdog_to_backend(monkeypatch):
    """entry.py 收到 --watchdog 必须落到 km2ds，而不是 GUI。"""
    import entry
    import km2ds

    seen = {}
    monkeypatch.setattr(km2ds, "main", lambda argv: seen.setdefault("argv", argv) or 0)
    entry.main(["KM2DS.exe", "--km2ds", "--watchdog", "77"])
    assert seen["argv"] == ["--watchdog", "77"]


def test_entry_dispatches_bare_watchdog(monkeypatch):
    """旧命令行（没有 --km2ds）也不能掉进 GUI。"""
    import entry
    import km2ds

    seen = {}
    monkeypatch.setattr(km2ds, "main", lambda argv: seen.setdefault("argv", argv) or 0)
    entry.main(["KM2DS.exe", "--watchdog", "78"])
    assert seen["argv"] == ["--watchdog", "78"]
