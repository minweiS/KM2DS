# -*- coding: utf-8 -*-
"""schema 单一来源校验：默认值 / 范围 / 滑杆 / Runtime / GUI 必须互相对得上。

这条测试的价值在于：以前"配置缺键时 GUI 显示 0、实际跑 5"这类偏差没人能一眼发现。
"""
import pytest

from km2ds_core import config as C
from km2ds_core import runtime as R
from km2ds_core import schema as SC


def test_default_config_is_generated_from_schema():
    for key in SC.SCHEMA:
        assert key in C.DEFAULT_CONFIG, key
    for key, e in SC.SCHEMA.items():
        assert C.DEFAULT_CONFIG[key] == e["default"], key
    # DEFAULT_CONFIG 只由 schema 生成，不允许有多余的手写键
    assert set(C.DEFAULT_CONFIG) == set(SC.SCHEMA)


def test_default_config_is_a_deep_copy():
    """运行时/测试改动 DEFAULT_CONFIG 的字典时不能污染 schema 本身。"""
    C.DEFAULT_CONFIG["bindings"]["R"] = "l1"
    assert SC.SCHEMA["bindings"]["default"]["R"] == "square"
    C.DEFAULT_CONFIG["bindings"]["R"] = "square"


def test_numeric_entries_are_consistent():
    for key in SC.numeric_keys():
        e = SC.SCHEMA[key]
        assert e["min"] <= e["default"] <= e["max"], key
        assert e["max"] > e["min"], key
        assert e["step"] > 0, key
        assert e["attr"], key
        if e.get("slider"):
            assert e["decimals"] in (0, 1, 2), key


def test_slider_specs_cover_every_float_key_except_send_hz():
    sliders = {s[0] for s in SC.slider_specs()}
    floats = {k for k in SC.numeric_keys() if k != "send_hz"}
    assert sliders == floats


def test_runtime_defaults_equal_schema_defaults():
    rt = R.Runtime({})
    for key in SC.numeric_keys():
        e = SC.SCHEMA[key]
        if key == "send_hz":
            assert rt.period == pytest.approx(1.0 / e["default"])
        else:
            assert getattr(rt, e["attr"]) == pytest.approx(e["default"]), key
    assert rt.hide_cursor is SC.SCHEMA["hide_cursor"]["default"]
    assert rt.toggle_name == SC.SCHEMA["toggle_key"]["default"]
    assert rt.mute_name == SC.SCHEMA["mute_key"]["default"]


def test_runtime_clamps_with_schema_range():
    for key in SC.numeric_keys():
        e = SC.SCHEMA[key]
        cfg = {key: e["max"] * 10}
        rt = R.Runtime(cfg)
        if key == "send_hz":
            assert rt.period == pytest.approx(1.0 / e["max"])
        else:
            assert getattr(rt, e["attr"]) == pytest.approx(e["max"])
        cfg = {key: e["min"] - 10}
        rt = R.Runtime(cfg)
        if key == "send_hz":
            assert rt.period == pytest.approx(1.0 / e["min"])
        else:
            assert getattr(rt, e["attr"]) == pytest.approx(e["min"])


def test_gui_slider_specs_and_defaults_match_runtime():
    """核心一致性检查：GUI 设置页缺键时显示的值 == km2ds 运行时实际值。"""
    pytest.importorskip("PyQt5", reason="无 PyQt5 时只校验 schema 侧")
    import gui

    rt = R.Runtime({})
    for (key, _label, lo, hi, step, dec), spec in zip(SC.slider_specs(), gui.SettingsPage.slider_rows()):
        assert spec["key"] == key
        scale = spec["scale"]
        # 界面范围（整数滑杆）换算回配置值后必须等于 schema 范围
        assert spec["lo"] / scale == pytest.approx(lo)
        assert spec["hi"] / scale == pytest.approx(hi)
        # 缺键时显示的值
        shown = gui.SettingsPage._DEFAULTS[key]
        assert shown == pytest.approx(getattr(rt, SC.SCHEMA[key]["attr"])), key
        # 步进不小于 schema 规定（太细的步进会让 2000 档的滑杆拖不动）
        assert spec["step"] / scale >= step - 1e-9, key


def test_gui_hz_and_key_defaults_come_from_schema():
    pytest.importorskip("PyQt5", reason="无 PyQt5 时跳过")
    import gui

    # 缺键时 Overview 的切换键提示 / SettingsPage 的切换键按钮都用 schema 默认值
    assert gui.label_of(SC.SCHEMA["toggle_key"]["default"]) == "ScrLk"   # 界面上的短名
    assert SC.SCHEMA["send_hz"]["default"] == 500       # 出厂值，只有 schema 这一份
