# -*- coding: utf-8 -*-
"""Runtime 解析：缺键走默认值、脏值不崩、映射表照配置生效。"""
import json

from km2ds_core import config as C
from km2ds_core import runtime as R


def test_defaults_on_empty_config_match_default_config():
    rt = R.Runtime({})
    assert rt.period == 1.0 / C.DEFAULT_CONFIG["send_hz"]
    assert rt.deadzone == C.DEFAULT_CONFIG["deadzone"]
    assert rt.sens == C.DEFAULT_CONFIG["mouse_sens"]
    assert rt.smooth == C.DEFAULT_CONFIG["mouse_smooth"]
    assert rt.curve == C.DEFAULT_CONFIG["mouse_curve"]
    assert rt.stick_smooth == C.DEFAULT_CONFIG["stick_smooth"]
    assert rt.trig_smooth == C.DEFAULT_CONFIG["trigger_smooth"]
    assert rt.hide_cursor is C.DEFAULT_CONFIG["hide_cursor"]
    assert rt.toggle_name == C.DEFAULT_CONFIG["toggle_key"]
    assert rt.mute_name == C.DEFAULT_CONFIG["mute_key"]


def test_dirty_values_are_clamped_not_raised():
    rt = R.Runtime({"send_hz": "abc", "deadzone": "x", "mouse_sens": None,
                    "mouse_smooth": 99, "mouse_curve": 0.1, "stick_smooth": 0,
                    "trigger_smooth": "0.55", "hide_cursor": "false"})
    assert rt.period == 1.0 / 500          # 非数字 -> 默认（出厂 500）
    assert rt.deadzone == 0.0
    assert rt.smooth == 1.0                # 上界截断
    assert rt.curve == 0.5                 # 下界截断
    assert rt.stick_smooth == 0.02
    assert rt.hide_cursor is False         # 字符串布尔
    assert any("send_hz" in w for w in rt.warnings)
    assert any("deadzone" in w for w in rt.warnings)


def test_bindings_and_groups_are_compiled_to_vk_and_bits():
    cfg = {"bindings": {"Q": "l1", "X": "nope", "？": "cross"},
           "sticks": {"left_up": "W", "left_down": "S", "left_left": "A", "left_right": "D"},
           "dpad": {"up": "Up", "down": "Down", "left": "Left", "right": "Right"},
           "triggers": {"r2": "MouseLeft", "l2": "MouseRight"}}
    rt = R.Runtime(cfg)
    assert (0x51, 0x100) in rt.bind                      # Q -> L1
    assert all(bit != 0 for _, bit in rt.bind)           # 未知按钮被剔除
    assert rt.lstick["left_up"] == 0x57                  # W
    assert rt.trig_r2 == 0x01 and rt.trig_l2 == 0x02
    assert any("不认识的按钮" in w or "未知按钮" in w for w in rt.warnings)
    assert any("bindings 里的键名" in w for w in rt.warnings)


def test_touchpad_and_half_keys_are_parsed():
    rt = R.Runtime({"touchpad_key": "V", "r2_half_key": "B", "l2_half_key": "N"})
    assert rt.touchpad_vk == 0x56 and rt.r2_half_vk == 0x42 and rt.l2_half_vk == 0x4E
    assert rt.warnings == []
    # 默认空字符串 = 关闭
    off = R.Runtime({})
    assert off.touchpad_vk is None and off.r2_half_vk is None and off.l2_half_vk is None


def test_unknown_touchpad_key_warns():
    rt = R.Runtime({"touchpad_key": "？"})
    assert rt.touchpad_vk is None
    assert any("touchpad_key" in w for w in rt.warnings)


def test_signature_changes_with_config():
    assert R.Runtime({"send_hz": 125}).signature() != R.Runtime({"send_hz": 500}).signature()
