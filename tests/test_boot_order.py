# -*- coding: utf-8 -*-
"""启动顺序：先问权限，有了答复再开向导，两个窗口不叠。"""

import pytest

pytest.importorskip("PyQt5")

import envui  # noqa: E402
import gui  # noqa: E402


class _FakeTimer(object):
    """拦下 QTimer.singleShot，只记录 (延时, 回调)。"""

    def __init__(self):
        self.calls = []

    def singleShot(self, delay, fn):
        self.calls.append((delay, fn))


class _FakeMain(object):
    """只借 gui.Main 的三个启动方法，不建真窗口。"""

    _boot = gui.Main._boot
    _boot_admin_first = gui.Main._boot_admin_first
    _boot_wizard = gui.Main._boot_wizard

    def __init__(self, admin, quitting=False):
        self._admin = admin
        self._quitting = quitting
        self.events = []

    def ask_admin(self):
        self.events.append("ask")

    def open_wizard(self):
        self.events.append("wizard")


@pytest.fixture()
def timer(monkeypatch):
    t = _FakeTimer()
    monkeypatch.setattr(gui, "QTimer", t)
    monkeypatch.delenv("KM2DS_NO_ADMIN_PROMPT", raising=False)
    monkeypatch.delenv("KM2DS_NO_WIZARD", raising=False)
    return t


def test_asks_admin_before_wizard(timer, monkeypatch):
    monkeypatch.setattr(envui, "welcome_done", lambda: False)
    main = _FakeMain(admin=False)
    main._boot()
    # 第一件事只排了权限询问，向导还没排
    assert len(timer.calls) == 1
    assert main.events == []
    timer.calls[0][1]()                       # 200ms 到点：问权限
    assert main.events == ["ask"]
    # 问答结束之后才排向导（120ms 后）
    assert timer.calls[-1][0] == 120
    timer.calls[-1][1]()
    assert main.events == ["ask", "wizard"]


def test_skip_wizard_when_quitting(timer, monkeypatch):
    monkeypatch.setattr(envui, "welcome_done", lambda: False)
    main = _FakeMain(admin=False, quitting=True)
    main._boot()
    timer.calls[0][1]()
    assert main.events == ["ask"]
    assert len(timer.calls) == 1               # 没有排向导


def test_admin_run_goes_straight_to_wizard(timer, monkeypatch):
    monkeypatch.setattr(envui, "welcome_done", lambda: False)
    main = _FakeMain(admin=True)
    main._boot()
    assert main.events == [] and len(timer.calls) == 1
    assert timer.calls[0][0] == 120
    timer.calls[0][1]()
    assert main.events == ["wizard"]


def test_welcome_done_means_no_wizard(timer, monkeypatch):
    monkeypatch.setattr(envui, "welcome_done", lambda: True)
    main = _FakeMain(admin=True)
    main._boot()
    assert timer.calls == []
    assert main.events == []


def test_env_switch_disables_admin_prompt(timer, monkeypatch):
    monkeypatch.setattr(envui, "welcome_done", lambda: True)
    monkeypatch.setenv("KM2DS_NO_ADMIN_PROMPT", "1")
    main = _FakeMain(admin=False)
    main._boot()
    assert main.events == [] and timer.calls == []
