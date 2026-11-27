# -*- coding: utf-8 -*-
"""驱动的「本地安装」入口：选 exe → 校验 → 交给一次 UAC 的修复流程。"""
import types

import pytest

pytest.importorskip("PyQt5")

import envui
import gui
import upstream


def _fake_self(admin=True):
    rec = {"repair": [], "log": [], "warn": []}

    obj = types.SimpleNamespace()
    obj._admin = admin
    obj.log = lambda msg: rec["log"].append(msg)
    obj.repair_all = lambda driver_exe=None: rec["repair"].append(driver_exe)
    return obj, rec


def test_local_driver_install_success_goes_through_one_uac(monkeypatch, tmp_path):
    exe = tmp_path / "USBip-0.9.8.1-x64.exe"
    exe.write_bytes(b"fake")
    monkeypatch.setattr(envui, "pick_local_file", lambda *a, **k: str(exe))
    monkeypatch.setattr(upstream, "install_usbip", lambda p: (True, p))
    monkeypatch.setattr(gui, "msg_warn", lambda *a, **k: "ok")
    me, rec = _fake_self()
    gui.Main.act_driver_local(me)
    assert rec["repair"] == [str(exe)]


def test_local_driver_install_bad_hash_does_not_repair(monkeypatch, tmp_path):
    exe = tmp_path / "wrong.exe"
    exe.write_bytes(b"bad")
    monkeypatch.setattr(envui, "pick_local_file", lambda *a, **k: str(exe))
    monkeypatch.setattr(upstream, "install_usbip", lambda p: (False, "哈希不对"))
    warned = []
    monkeypatch.setattr(gui, "msg_warn", lambda *a, **k: warned.append(a))
    me, rec = _fake_self()
    gui.Main.act_driver_local(me)
    assert rec["repair"] == []
    assert warned, "校验失败必须弹说明"
    assert rec["log"]


def test_local_driver_install_requires_admin(monkeypatch):
    called = []
    monkeypatch.setattr(envui, "pick_local_file", lambda *a, **k: called.append(1) or "")
    monkeypatch.setattr(gui, "msg_warn", lambda *a, **k: "ok")
    me, rec = _fake_self(admin=False)
    gui.Main.act_driver_local(me)
    assert called == [] and rec["repair"] == []


def test_cancel_does_nothing(monkeypatch):
    monkeypatch.setattr(envui, "pick_local_file", lambda *a, **k: "")
    me, rec = _fake_self()
    gui.Main.act_driver_local(me)
    assert rec["repair"] == []


def test_driver_row_has_local_button():
    me = types.SimpleNamespace(act_driver=lambda: None, act_driver_local=lambda: None,
                               ask_admin=lambda: None, act_viiper=lambda: None,
                               act_viiper_local=lambda: None, act_viiper_page=lambda: None,
                               start_service=lambda: None, repair_all=lambda: None)
    actions = gui.Main.check_actions(me)
    keys = [a[0] for a in actions["driver"]]
    assert "chk.btn.driver" in keys and "chk.btn.driver.local" in keys
