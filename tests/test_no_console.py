# -*- coding: utf-8 -*-
"""所有轮询式系统命令都必须带 CREATE_NO_WINDOW，否则 pythonw 下每跑一次闪一个黑框。"""
import subprocess

import pytest

import envcheck
import service

FLAG = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class _R:
    returncode = 0
    stdout = ""
    stderr = ""


def _patch(monkeypatch):
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        seen["kw"] = kw
        return _R()

    monkeypatch.setattr(subprocess, "run", fake_run)
    return seen


def test_envcheck_run_hides_console(monkeypatch):
    seen = _patch(monkeypatch)
    envcheck._run(["pnputil", "/enum-drivers"])
    assert seen["kw"].get("creationflags") == FLAG


def test_service_run_hides_console(monkeypatch):
    seen = _patch(monkeypatch)
    service._run(["schtasks", "/query"])
    assert seen["kw"].get("creationflags") == FLAG


def test_gui_cmd_hides_console(monkeypatch):
    pytest.importorskip("PyQt5")
    import gui

    seen = _patch(monkeypatch)
    gui.Main._cmd(None, ["schtasks", "/query", "/tn", "x"])
    assert seen["kw"].get("creationflags") == FLAG


def test_probe_functions_use_the_wrapper():
    """探测函数本身不能绕过 _run 自己起子进程。"""
    import inspect

    src = inspect.getsource(envcheck)
    assert "subprocess.run(" in src
    # 只允许出现在 _run 里（一次）
    assert src.count("subprocess.run(") == 1


def test_viiper_ensure_server_hides_console(monkeypatch):
    """服务没在跑时 ensure_server 会 schtasks /run，打包版不能闪黑窗口。"""
    from km2ds_core import server_api as viiper

    seen = _patch(monkeypatch)
    monkeypatch.setattr(viiper, "_ping", lambda timeout=1.5: False)
    monkeypatch.setattr(viiper.time, "sleep", lambda s: None)   # 别真等 15 秒
    assert viiper.ensure_server() is False          # 假 run 返回 0 但 ping 永远不通
    assert seen["cmd"][:2] == ["schtasks", "/run"]
    assert seen["kw"].get("creationflags") == FLAG


def test_viiper_module_only_runs_schtasks_via_that_call():
    import inspect

    from km2ds_core import server_api as viiper

    src = inspect.getsource(viiper)
    assert src.count("subprocess.run(") == 1
