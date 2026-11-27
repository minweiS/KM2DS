# -*- coding: utf-8 -*-
"""设置页"鼠标映射（实验性）"控件：默认值 = 旧行为，改动能落进 config.json。"""
import json
import os

import pytest

pytest.importorskip("PyQt5", reason="无 PyQt5 的环境跳过 GUI 测试")

import gui
from PyQt5.QtWidgets import QApplication


from km2ds_core import schema as SC


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    # offscreen 下不要弹真窗口（会 0xC0000005）：把封装过的三个弹窗函数换成空实现
    gui.msg_info = lambda *a, **k: "ok"
    gui.msg_warn = lambda *a, **k: "ok"
    gui.msg_ask = lambda *a, **k: (a[4] if len(a) > 4 else a[3][0])
    return app


@pytest.fixture()
def page(qapp, tmp_path, monkeypatch):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"bindings": {"Q": "l1"}, "sticks": {"left_up": "W"},
                               "dpad": {"up": "I"}, "triggers": {"r2": "MouseLeft"}}),
                   encoding="utf-8")
    # 缺键（mouse_input / mouse_mode / τ ... 都不在文件里）
    monkeypatch.setattr(gui, "CFG_PATH", str(cfg))
    monkeypatch.setattr(gui, "RUNTIME", str(tmp_path))
    monkeypatch.setattr(gui, "HUD_JSON", str(tmp_path / "overlay.json"))
    monkeypatch.setattr(gui, "backup_config", lambda: None)
    w = gui.Main()
    p = w.page_settings
    p.reload()
    yield p, cfg
    w.close()


def test_experimental_defaults_are_old_behavior(page):
    p, _cfg = page
    # 界面显示的是人话（"跟随鼠标光标"），枚举值放在 itemData 里
    assert p.cmb_minput.currentData() == "cursor"
    assert p.cmb_mmode.currentData() == "position"
    assert p.chk_inv_y.isChecked() is False
    # 实验性滑杆的默认值与 schema 一致
    for (key, _label, _lo, _hi, _step, _dec) in SC.slider_specs("exp"):
        sl, lab, scale, _fmt = p.sliders[key]
        assert sl.value() == int(round(SC.SCHEMA[key]["default"] * scale)), key


def test_experimental_sliders_are_in_settings_page(page):
    p, _cfg = page
    for (key, *_rest) in SC.slider_specs("exp"):
        assert key in p.sliders
    for (key, *_rest) in SC.slider_specs("feel"):
        assert key in p.sliders


def test_gui_python_swaps_pythonw_for_console_python(qapp, tmp_path, monkeypatch):
    """bat 用 pythonw 开 GUI 时，--selftest 必须换同目录的 python.exe，否则收不到输出。"""
    fake_dir = tmp_path / "py"
    fake_dir.mkdir()
    (fake_dir / "pythonw.exe").write_bytes(b"")
    (fake_dir / "python.exe").write_bytes(b"")
    monkeypatch.setattr(gui.sys, "executable", str(fake_dir / "pythonw.exe"))
    assert gui.gui_python() == str(fake_dir / "python.exe")
    # 同目录没有 python.exe（例如被改名/精简过的解释器）就原样返回，不瞎猜路径
    (fake_dir / "python.exe").unlink()
    assert gui.gui_python() == str(fake_dir / "pythonw.exe")


def test_tail_log_reads_last_part(qapp, tmp_path, monkeypatch):
    log = tmp_path / "km2ds.log"
    log.write_text("old\n[selftest] PASS ｜ report[5..8]=00 00 1A 28\n", encoding="utf-8")
    assert "[selftest] PASS" in gui.tail_log(str(log))
    assert gui.tail_log(str(tmp_path / "missing.log")) == ""


def test_overview_has_selftest_button(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "CFG_PATH", str(tmp_path / "config.json"))
    monkeypatch.setattr(gui, "RUNTIME", str(tmp_path))
    monkeypatch.setattr(gui, "HUD_JSON", str(tmp_path / "overlay.json"))
    w = gui.Main()
    try:
        assert "检测" in w.page_overview.btn_selftest.text()
        assert hasattr(w, "run_selftest")
    finally:
        w.close()


def test_saving_experimental_values_writes_config(page):
    p, cfg = page
    p.cmb_minput.setCurrentIndex(p.cmb_minput.findData("raw"))
    p.cmb_mmode.setCurrentIndex(p.cmb_mmode.findData("velocity"))
    p.chk_inv_y.setChecked(True)
    p.chk_hold.setChecked(True)
    p.sliders["mouse_tau_ms"][0].setValue(50)
    p.sliders["mouse_full_speed"][0].setValue(4000)
    p.sliders["mouse_dz"][0].setValue(1)
    assert p.save() is True
    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert data["mouse_input"] == "raw"
    assert data["mouse_mode"] == "velocity"
    assert data["invert_y"] is True
    assert data["exclusive_hold"] is True
    assert data["mouse_tau_ms"] == 50 and isinstance(data["mouse_tau_ms"], int)
    assert data["mouse_full_speed"] == 4000
    assert data["mouse_dz"] == 1
    # 没动过的键不被顺手写坏
    assert data["bindings"] == {"Q": "l1"}
