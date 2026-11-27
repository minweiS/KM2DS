# -*- coding: utf-8 -*-
"""reconcile 只核对"没被吞"的键：被吞的键不进系统按键状态表，问不到。"""
import pytest

from km2ds_core import capture as C


class FakeUser32:
    """系统按键状态表：默认什么都"没按下"（被吞的键正是这样）。"""

    def __init__(self, down_vks=()):
        self.down_vks = set(down_vks)

    def GetAsyncKeyState(self, vk):
        return 0x8000 if int(vk) in self.down_vks else 0

    def GetSystemMetrics(self, idx):
        return 1920 if idx == 0 else 1080


def make_capture(vks=(), swallow=(), grab=True):
    cap = C.InputCapture({"bindings": {}, "start_active": True})
    cap._kb_hook = 1                  # 假装钩子可用，down() 才会走计数
    cap._ms_hook = 1
    cap.grab = grab
    cap.swallow_vks = set(swallow)
    cap._counts = {vk: 1 for vk in vks}
    cap._raw = set(vks)
    return cap


def test_reconcile_keeps_swallowed_keys(monkeypatch):
    """按住 W 走路：W 被吞、系统表里没有它，但不能被当成"卡住"清掉。"""
    monkeypatch.setattr(C, "user32", FakeUser32())
    cap = make_capture(vks=[0x57], swallow=[0x57])
    assert cap.down(0x57) is True
    for _ in range(3):                # 模拟每秒一次的 reconcile
        cap.reconcile()
    assert cap.down(0x57) is True


def test_reconcile_still_heals_unswallowed_stuck_keys(monkeypatch):
    monkeypatch.setattr(C, "user32", FakeUser32())
    cap = make_capture(vks=[0x51, 0x57], swallow=[0x57])   # Q 没被吞、系统说没按 → 卡住
    cap.reconcile()
    assert cap.down(0x51) is False
    assert cap.down(0x57) is True      # 被吞的保持


def test_reconcile_in_keyboard_mode_checks_swallowed_keys_too(monkeypatch):
    """键鼠态不吞键，计数就该跟系统状态对齐（这时 GetAsyncKeyState 是可信的）。"""
    monkeypatch.setattr(C, "user32", FakeUser32())
    cap = make_capture(vks=[0x57], swallow=[0x57], grab=False)
    cap.reconcile()
    assert cap.down(0x57) is False


def test_reconcile_respects_physically_held_keys(monkeypatch):
    monkeypatch.setattr(C, "user32", FakeUser32(down_vks={0x51}))
    cap = make_capture(vks=[0x51], swallow=[])
    cap.reconcile()
    assert cap.down(0x51) is True


def test_reconcile_keeps_swallowed_mouse_button(monkeypatch):
    """默认 R2 = MouseLeft：按住左键一秒不该被同一条 reconcile 断掉。"""
    monkeypatch.setattr(C, "user32", FakeUser32())
    cap = make_capture(vks=[0x01], swallow=[0x01])
    cap.reconcile()
    assert cap.down(0x01) is True


def test_clear_held_drops_every_count():
    cap = make_capture(vks=[0x57, 0x01], swallow=[0x57])
    assert cap.clear_held() == 2
    assert cap.down(0x57) is False and cap.down(0x01) is False
    assert cap._raw == set()


def test_reconcile_ignores_toggle_and_mute_keys(monkeypatch):
    """0x13(Pause) 是切换键本身、0x91(ScrLk) 也是：钩子永远吞，别报卡住。"""
    monkeypatch.setattr(C, "user32", FakeUser32())
    cap = make_capture(vks=[0x13], swallow=[])
    cap.toggle_vk, cap.mute_vk = 0x91, 0x13
    printed = []
    monkeypatch.setattr("builtins.print", lambda *a, **k: printed.append(a))
    for _ in range(5):
        cap.reconcile()
    assert printed == [], "连按 Pause 不该刷清理卡住的按键"


def test_reconcile_still_reports_real_stuck_key(monkeypatch):
    """排除切换键之后，普通键卡住照样能清、照样会打日志。"""
    monkeypatch.setattr(C, "user32", FakeUser32())
    cap = make_capture(vks=[0x51], swallow=[])
    cap.toggle_vk, cap.mute_vk = 0x91, 0x13
    printed = []
    monkeypatch.setattr("builtins.print", lambda *a, **k: printed.append(a))
    cap.reconcile()
    assert printed and "0x51" in str(printed[0])
