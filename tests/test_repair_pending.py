# -*- coding: utf-8 -*-
"""安装器被拉起 ≠ 装好了：repair 要报"请在安装器的窗口里完成"，不能自己判全绿+需重启。"""

import i18n
import service


def _fake_env(monkeypatch, launch_ok=True, launch_msg="installer started"):
    monkeypatch.setattr(service, "register_task", lambda d, log=None: (True, "registered"))
    monkeypatch.setattr(service, "run_task", lambda: (0, ""))
    monkeypatch.setattr(service, "ensure_firewall", lambda probe=None: (True, ["add:x"]))
    monkeypatch.setattr(service, "launch_installer",
                        lambda p: (launch_ok, launch_msg))


def test_installer_launched_is_pending_not_reboot(tmp_path, monkeypatch):
    _fake_env(monkeypatch)
    exe = tmp_path / "USBip.exe"
    exe.write_bytes(b"x")
    i18n.set_lang("zh")
    data = service.repair(str(tmp_path), None, str(exe))

    drv = [s for s in data["steps"] if s["name"] == "driver"][0]
    assert drv["ok"] is None, "拉起安装器不等于装好"
    assert "安装程序已打开" in drv["detail"]
    assert data["need_reboot"] is False, "不能因为拉起安装器就要求重启"
    assert data["pending"] == ["driver"]
    assert data["ok"] is True, "待完成不算失败，服务部分确实做好了"
    # 普通步骤仍是明确的 True
    assert all(s["ok"] is True for s in data["steps"] if s["name"] != "driver")


def test_installer_failure_is_failure(tmp_path, monkeypatch):
    _fake_env(monkeypatch, launch_ok=False, launch_msg="boom")
    exe = tmp_path / "USBip.exe"
    exe.write_bytes(b"x")
    i18n.set_lang("zh")
    data = service.repair(str(tmp_path), None, str(exe))
    drv = [s for s in data["steps"] if s["name"] == "driver"][0]
    assert drv["ok"] is False
    assert data["ok"] is False
    assert data["pending"] == []


def test_no_driver_means_plain_success(tmp_path, monkeypatch):
    _fake_env(monkeypatch)
    i18n.set_lang("zh")
    data = service.repair(str(tmp_path), None, None)
    assert data["ok"] is True
    assert data["pending"] == []
    assert data["need_reboot"] is False
    assert [s["name"] for s in data["steps"]] == ["register", "start", "firewall"]


def test_pending_text_follows_language(tmp_path, monkeypatch):
    _fake_env(monkeypatch)
    exe = tmp_path / "USBip.exe"
    exe.write_bytes(b"x")
    i18n.set_lang("en")
    try:
        data = service.repair(str(tmp_path), None, str(exe))
        drv = [s for s in data["steps"] if s["name"] == "driver"][0]
        assert not any("\u4e00" <= c <= "\u9fff" for c in drv["detail"])
        assert "installer" in drv["detail"].lower()
    finally:
        i18n.set_lang("zh")
