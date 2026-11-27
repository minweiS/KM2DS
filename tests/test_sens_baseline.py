# -*- coding: utf-8 -*-
"""灵敏度口径 + 出厂配置：代码基准、schema 默认值、界面标签、首次启动生成的文件，说的都是同一回事。"""

import json
import os
import re

import i18n
from km2ds_core import config as C
from km2ds_core import mouse
from km2ds_core import schema


def test_default_is_100_and_that_means_one_x():
    assert schema.SCHEMA["mouse_sens"]["default"] == 100.0
    assert mouse.SENS_BASE == schema.SCHEMA["mouse_sens"]["default"]
    # 默认值下 60 像素才走满；以前默认值实际是 20 倍（3 像素就打满）
    assert mouse.cursor_stick(30, 0, 60.0, 1.0, schema.SCHEMA["mouse_sens"]["default"], 1.0, 0.0, 0.0) == (0.5, 0.0)
    assert schema.SCHEMA["mouse_sens"]["max"] >= 300      # 作者实测顺手的值在 290 左右，上限不能把它挡住


def test_label_mentions_same_baseline():
    old = i18n.get_lang()
    try:
        for lang in ("zh", "en"):
            i18n.set_lang(lang)
            label = i18n.tr("cfg.mouse_sens")
            nums = re.findall(r"\d+(?:\.\d+)?", label)
            assert "100" in nums, (lang, label)
            assert "5 为基准" not in label and "5 = baseline" not in label
    finally:
        i18n.set_lang(old)


def test_factory_config_comes_from_schema_only(tmp_path):
    """首次启动生成的配置 = schema 默认值（出厂配置只有 schema 这一份）。"""
    p = tmp_path / "config.json"
    assert C.ensure_config(str(p)) is True
    assert C.ensure_config(str(p)) is False          # 已存在就不再动
    cfg = json.loads(p.read_text(encoding="utf-8"))
    for k, v in schema.cfg_defaults().items():
        if k != "_说明":                          # 说明文字按语言现生成，不在默认值表里
            assert cfg[k] == v, k
    # 带上给新手看的说明字段
    assert cfg["_说明"]


def test_existing_config_is_never_overwritten(tmp_path):
    p = tmp_path / "config.json"
    p.write_text('{"mouse_sens": 292.0, "_说明": "我的"}', encoding="utf-8")
    assert C.ensure_config(str(p)) is False
    assert json.loads(p.read_text(encoding="utf-8")) == {"mouse_sens": 292.0, "_说明": "我的"}


def test_factory_keybindings_are_playable():
    """出厂键位：左右扳机在鼠标左右键，四个动作键都在键盘上，不能缺。"""
    b = schema.SCHEMA["bindings"]["default"]
    t = schema.SCHEMA["triggers"]["default"]
    assert t == {"r2": "MouseLeft", "l2": "MouseRight"}
    for action in ("cross", "circle", "square", "triangle", "l1", "r1", "options", "create", "ps", "touchpad"):
        assert action in b.values(), action
    keys = [k for k in list(b) + list(t.values())]
    assert len(keys) == len(set(keys))              # 没有重复占用


def test_gui_creates_config_on_first_launch(tmp_path, monkeypatch):
    """打包版第一次打开：没有 config.json 也要能读、能存，不报"读不到设置文件"。"""
    pytest = __import__("pytest")
    pytest.importorskip("PyQt5", reason="无 PyQt5 时跳过")
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])   # 必须先有 QApplication，否则 Qt 直接 abort
    import gui
    p = tmp_path / "config.json"
    monkeypatch.setattr(gui, "CFG_PATH", str(p))
    w = gui.Main()
    assert p.exists()
    w.page_keys.reload()
    w.page_settings.reload()
    assert not w.page_keys.load_failed and not w.page_settings.load_failed
    # 不能带"读不到/失败"字样
    assert "失败" not in w.page_overview.cfgText.text() and "fail" not in w.page_overview.cfgText.text().lower()
    w.hide()                  # 不走 closeEvent：它会顺带停后端/停图层
    w.deleteLater()
