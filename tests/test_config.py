# -*- coding: utf-8 -*-
"""配置层单测：deep_merge 的映射表整体替换语义 + cfg_* 对脏值的容错 + load_config。"""
import json
import os

import pytest

from km2ds_core import config as C


def test_deep_merge_replaces_mapping_tables_wholesale():
    base = {"bindings": {"R": "square", "G": "cross"}, "sticks": {"left_up": "W"}, "send_hz": 125}
    over = {"bindings": {"Q": "l1"}, "send_hz": 500}
    out = C.deep_merge(base, over)
    # 映射表整体替换：用户删掉的键不能从默认值里补回来
    assert out["bindings"] == {"Q": "l1"}
    assert out["sticks"] == {"left_up": "W"}      # 没改的映射表原样保留
    assert out["send_hz"] == 500


def test_deep_merge_never_mutates_inputs():
    base = {"bindings": {"R": "square"}, "nested": {"a": 1}}
    over = {"bindings": {"G": "cross"}, "nested": {"b": 2}}
    out = C.deep_merge(base, over)
    assert base["bindings"] == {"R": "square"} and base["nested"] == {"a": 1}
    assert out["nested"] == {"a": 1, "b": 2}      # 普通字典仍然是递归合并


def test_deep_merge_tolerates_bad_mapping_value():
    out = C.deep_merge({"bindings": {"R": "square"}}, {"bindings": None})
    assert out["bindings"] == {}                  # 写成 null 也不能让后面的 .items() 崩掉


@pytest.mark.parametrize("raw,expected", [
    (True, True), (False, False), (1, True), (0, False),
    ("true", True), (" TRUE ", True), ("on", True), ("yes", True), ("y", True),
    ("false", False), ("0", False), ("", False), ("随便", False),
    (None, True),                                  # None -> 用 default
])
def test_cfg_bool(raw, expected):
    assert C.cfg_bool(raw, True) is expected


def test_cfg_bool_default_is_respected_for_unknown_types():
    class Weird:
        pass
    assert C.cfg_bool(Weird(), True) is True
    assert C.cfg_bool(Weird(), False) is False


@pytest.mark.parametrize("raw,expected", [
    (125, 125.0), ("125", 125.0), (" 5.5 ", 5.5), (None, 5.0), ("abc", 5.0), (True, 1.0),
])
def test_cfg_num_tolerates_strings_none_bool_and_garbage(raw, expected):
    cfg = {"send_hz": raw}
    assert C.cfg_num(cfg, "send_hz", 5.0) == expected


def test_cfg_num_clamps_to_range():
    assert C.cfg_num({"send_hz": 0}, "send_hz", 125, 30, 1000) == 30
    assert C.cfg_num({"send_hz": 99999}, "send_hz", 125, 30, 1000) == 1000
    assert C.cfg_num({"send_hz": "40"}, "send_hz", 125, 30, 1000) == 40


def test_cfg_int_rounds_and_keeps_garbage_on_default():
    assert C.cfg_int({"send_hz": "499.6"}, "send_hz", 125) == 500
    assert C.cfg_int({"send_hz": None}, "send_hz", 125) == 125
    assert C.cfg_int({"send_hz": "x"}, "send_hz", 125, 30, 1000) == 125


def test_load_config_creates_default_file_in_empty_dir(tmp_path):
    p = tmp_path / "sub" / "config.json"
    cfg, created, err = C.load_config(str(p))
    assert created is True and err is None
    assert p.exists()
    assert cfg["send_hz"] == C.DEFAULT_CONFIG["send_hz"]
    assert cfg["bindings"] == C.DEFAULT_CONFIG["bindings"]


def test_load_config_merges_user_file(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"send_hz": 500, "bindings": {"Q": "l1"}}), encoding="utf-8")
    cfg, created, err = C.load_config(str(p))
    assert created is False and err is None
    assert cfg["send_hz"] == 500
    assert cfg["bindings"] == {"Q": "l1"}
    # 没写的键仍然有默认值
    assert cfg["mouse_sens"] == C.DEFAULT_CONFIG["mouse_sens"]


def test_load_config_keeps_previous_cfg_on_syntax_error(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("{ this is not json", encoding="utf-8")
    keep = {"send_hz": 500}
    cfg, created, err = C.load_config(str(p), keep=keep)
    assert cfg is keep and created is False and err


def test_default_config_has_no_missing_top_level_keys():
    """DEFAULT_CONFIG 必须自带所有键：缺键时 GUI/热重载都会各自编默认值，容易对不上。"""
    for key in ("toggle_key", "mute_key", "start_active", "device_type", "send_hz",
                "deadzone", "mouse_sens", "mouse_smooth", "mouse_curve", "stick_smooth",
                "trigger_smooth", "hide_cursor", "focus_processes",
                "bindings", "sticks", "dpad", "triggers"):
        assert key in C.DEFAULT_CONFIG, key
