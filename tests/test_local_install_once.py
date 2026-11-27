# -*- coding: utf-8 -*-
""""本地安装"必须只跑一次：函数返回 task，由 JobDialog 跑一次。"""
import os
import threading

import pytest

pytest.importorskip("PyQt5")

import envui
import upstream


def test_install_returns_task_and_runs_exactly_once(monkeypatch, tmp_path):
    zp = tmp_path / "viiper.zip"
    zp.write_bytes(b"fake")
    monkeypatch.setattr(envui, "pick_local_file", lambda *a, **k: str(zp))
    calls = []

    def fake_install(path, bin_dir):
        calls.append(path)
        return True, "ok"

    monkeypatch.setattr(upstream, "install_from_zip", fake_install)

    task = envui.install_viiper_zip_dialog(None)
    assert task is not None
    assert callable(task)
    assert not isinstance(task, envui.Job), "不能再返回 Job（构造即起线程）"
    task(lambda *a: None, threading.Event())
    assert len(calls) == 1


def test_cancel_returns_none(monkeypatch):
    monkeypatch.setattr(envui, "pick_local_file", lambda *a, **k: "")
    assert envui.install_viiper_zip_dialog(None) is None


def test_job_dialog_runs_the_task_once(monkeypatch, tmp_path):
    """端到端：JobDialog(task) 执行完毕时，安装只发生一次。"""
    from PyQt5.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])

    zp = tmp_path / "viiper.zip"
    zp.write_bytes(b"fake")
    monkeypatch.setattr(envui, "pick_local_file", lambda *a, **k: str(zp))
    calls = []

    def fake_install(path, bin_dir):
        calls.append(path)
        return True, "ok"

    monkeypatch.setattr(upstream, "install_from_zip", fake_install)
    task = envui.install_viiper_zip_dialog(None)
    dlg = envui.JobDialog(None, "up.dl.title", task)
    dlg.show()
    for _ in range(200):
        app.processEvents()
        if calls:
            break
        app.thread().msleep(10)
    dlg.close()
    assert len(calls) == 1
