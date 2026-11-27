# -*- coding: utf-8 -*-
"""向导点「稍后」就记住（不再每次启动弹），概览页随时能重开。"""

import os
import types

import pytest

pytest.importorskip("PyQt5")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication  # noqa: E402

import envcheck  # noqa: E402
import envui  # noqa: E402
import gui  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(envui.paths, "runtime_dir", lambda: str(tmp_path))
    mark = tmp_path / envui.WELCOME_MARK
    assert not mark.exists()
    return mark


def _wizard(results):
    state = types.SimpleNamespace(actions={}, results=results)
    return envui.Wizard(None, state, refresh_cb=lambda: results, repair_cb=None)


def test_close_remembers_even_when_not_all_green(app, runtime):
    wiz = _wizard([{"id": k, "ok": False, "detail": ""} for k in envcheck.ITEMS])
    assert not envui.welcome_done()
    wiz._close()
    assert runtime.exists(), "点「稍后」也要写标记"
    assert envui.welcome_done()
    wiz._t.stop()


def test_finish_also_marks(app, runtime):
    wiz = _wizard([{"id": k, "ok": True, "detail": ""} for k in envcheck.ITEMS])
    wiz._next()
    assert envui.welcome_done()
    assert not wiz.isVisible()
    wiz._t.stop()


def test_window_close_x_marks(app, runtime):
    wiz = _wizard([{"id": k, "ok": False, "detail": ""} for k in envcheck.ITEMS])
    wiz.close()
    assert envui.welcome_done()
    wiz._t.stop()


def test_overview_has_reopen_button(app, runtime):
    calls = []
    fake = types.SimpleNamespace(
        check_actions=lambda: {},
        open_wizard=lambda: calls.append("wizard"),
        run_selftest=lambda: calls.append("selftest"),
        start_service=lambda: None, stop_service=lambda: None,
        start_pad=lambda: None, stop_pad=lambda: None,
        start_hud=lambda: None, stop_hud=lambda: None,
    )
    page = gui.Overview(fake)
    assert hasattr(page, "btn_wizard")
    page.btn_wizard.click()
    assert calls == ["wizard"]
