# -*- coding: utf-8 -*-
"""GUI 侧纯逻辑：find_conflicts / safe_float（不需要真实窗口，offscreen 即可）。"""
import pytest

pytest.importorskip("PyQt5", reason="无 PyQt5 的环境跳过 GUI 逻辑测试")

import gui


def _cfg(**over):
    cfg = {
        "bindings": {"R": "square", "G": "cross"},
        "sticks": {"left_up": "W", "left_down": "S", "left_left": "A", "left_right": "D"},
        "dpad": {"up": "Up", "down": "Down", "left": "Left", "right": "Right"},
        "triggers": {"r2": "MouseLeft", "l2": "MouseRight"},
    }
    cfg.update(over)
    return cfg


def test_default_config_has_no_conflict():
    assert gui.find_conflicts(_cfg(), "ScrollLock", "Pause") == []


def test_binding_vs_stick_slot_conflict():
    cfg = _cfg(bindings={"W": "square"})       # W 同时是左摇杆上
    dup = gui.find_conflicts(cfg, "ScrollLock", "Pause")
    assert len(dup) == 1
    assert "W" in dup[0] and "摇杆" in dup[0]


def test_two_stick_slots_same_key_conflict():
    cfg = _cfg(sticks={"left_up": "W", "left_down": "W", "left_left": "A", "left_right": "D"})
    dup = gui.find_conflicts(cfg, "ScrollLock", "Pause")
    assert len(dup) == 1 and "W" in dup[0]


def test_toggle_key_conflicts_with_binding():
    # 切换键被绑成 ✕：按一下就既切换又按 ✕
    cfg = _cfg(bindings={"ScrollLock": "cross"})
    dup = gui.find_conflicts(cfg, "ScrollLock", "Pause")
    assert len(dup) == 1 and "切换键" in dup[0]


def test_mute_key_conflicts_with_trigger():
    cfg = _cfg(triggers={"r2": "Pause", "l2": "MouseRight"})
    dup = gui.find_conflicts(cfg, "ScrollLock", "Pause")
    assert len(dup) == 1 and "静音键" in dup[0]


def test_case_insensitive_and_empty_names_ignored():
    cfg = _cfg(bindings={"q": "l1"}, sticks={"left_up": "Q", "left_down": "S",
                                             "left_left": "A", "left_right": "D"})
    dup = gui.find_conflicts(cfg, "ScrollLock", "Pause")
    assert len(dup) == 1
    # 空字符串不算冲突
    cfg2 = _cfg(bindings={"": "l1"}, triggers={"r2": "", "l2": ""})
    assert gui.find_conflicts(cfg2, "", "") == []


def test_half_trigger_key_conflicts_with_trigger():
    cfg = _cfg(triggers={"r2": "MouseLeft", "l2": "MouseRight"}, r2_half_key="MouseLeft")
    dup = gui.find_conflicts(cfg, "ScrollLock", "Pause")
    assert len(dup) == 1 and "R2 半按键" in dup[0]


def test_touchpad_key_conflicts_with_binding():
    cfg = _cfg(bindings={"V": "touchpad"}, touchpad_key="V")
    dup = gui.find_conflicts(cfg, "ScrollLock", "Pause")
    assert len(dup) == 1 and "触摸板模式键" in dup[0]


@pytest.mark.parametrize("raw,expected", [(None, 0.0), ("abc", 0.0), ("1.5", 1.5), (2, 2.0), (True, 1.0)])
def test_safe_float(raw, expected):
    assert gui.safe_float(raw) == expected


def test_safe_float_custom_default():
    assert gui.safe_float(None, 9.0) == 9.0
    assert gui.safe_float("abc", 9.0) == 9.0
    assert gui.safe_float("2", 9.0) == 2.0
