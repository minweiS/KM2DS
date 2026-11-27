# -*- coding: utf-8 -*-
"""配置键的单一来源（single source of truth）。

以前同一批默认值/范围散在三处：km2ds 的 Runtime.apply、gui 的 SettingsPage 滑杆
范围、gui 的 _DEFAULTS，改一处忘一处就会"界面显示 0、实际跑 5"。现在：

- config.DEFAULT_CONFIG 由本表生成；
- Runtime.apply 的数字键用本表的 default/min/max；
- GUI 设置页的滑杆行、缺键时显示的值也由本表生成；
- tests/test_schema.py 交叉校验两边一致。

字段：
    default   默认值（缺键时运行时与界面都用它）
    label_key 界面标签的语义 key（`cfg.<键名>`），文字在 app/i18n.py 里，zh/en 各一份
    kind      key / str / bool / list / mapping / int / float
    live      改完保存后是否热重载生效（False = 需要重开 km2ds）
    min/max   数值范围（kind=int/float 才有）
    step      步进（滑杆的单步，也是文档里的推荐粒度）
    decimals  界面显示小数位（= 滑杆 scale 的位数）
    attr      Runtime 里的字段名（kind=int/float 才有）
    slider    是否在设置页出滑杆（False = 有专用控件，如 Hz 下拉框）
    unit      数值单位（拼在标签后面）
    group     设置页分组：feel（原手感）/ exp（实验性鼠标项）
    experimental  实验性功能：界面上带"实验性"标注，默认不改变旧行为
"""

SCHEMA = {
    "_说明": {
        "default": "",          # 写盘时按界面语言生成（见 i18n.config_note），程序不读
        "label_key": "cfg._说明",
        "kind": "str",
        "live": False,
    },
    "toggle_key": {
        "default": "ScrollLock",
        "label_key": "cfg.toggle_key",
        "kind": "key",
        "live": True,
    },
    "mute_key": {
        "default": "Pause",
        "label_key": "cfg.mute_key",
        "kind": "key",
        "live": True,
    },
    "start_active": {
        "default": False,
        "label_key": "cfg.start_active",
        "kind": "bool",
        "live": False,
    },
    "exclusive_hold": {
        "default": False,
        "label_key": "cfg.exclusive_hold",
        "kind": "bool",
        "live": False,
    },
    "device_type": {
        "default": "dualsense",
        "label_key": "cfg.device_type",
        "kind": "str",
        "live": False,
    },
    "send_hz": {
        "default": 500,
        "label_key": "cfg.send_hz",
        "unit": "Hz",
        "kind": "int",
        "min": 30,
        "max": 1000,
        "step": 5,
        "live": True,
        "attr": "period",       # 特例：Runtime 存的是周期 1/hz
        "slider": False,
    },
    "deadzone": {
        "default": 0.0,
        "label_key": "cfg.deadzone",
        "kind": "float",
        "min": 0.0,
        "max": 0.95,
        "step": 0.01,
        "decimals": 2,
        "live": True,
        "attr": "deadzone",
        "slider": True,
        "group": "feel",
    },
    "mouse_sens": {
        # 100 = 1 倍（mouse.SENS_BASE）。默认不放大；想更快就往上调
        "default": 100.0,
        "label_key": "cfg.mouse_sens",
        "kind": "float",
        "min": 0.5,
        "max": 500.0,
        "step": 0.1,
        "decimals": 1,
        "live": True,
        "attr": "sens",
        "slider": True,
        "group": "feel",
    },
    "mouse_smooth": {
        "default": 0.6,
        "label_key": "cfg.mouse_smooth",
        "kind": "float",
        "min": 0.02,
        "max": 1.0,
        "step": 0.01,
        "decimals": 2,
        "live": True,
        "attr": "smooth",
        "slider": True,
        "group": "feel",
    },
    "mouse_curve": {
        "default": 1.0,
        "label_key": "cfg.mouse_curve",
        "kind": "float",
        "min": 0.5,
        "max": 3.0,
        "step": 0.01,
        "decimals": 2,
        "live": True,
        "attr": "curve",
        "slider": True,
        "group": "feel",
    },
    "stick_smooth": {
        "default": 0.45,
        "label_key": "cfg.stick_smooth",
        "kind": "float",
        "min": 0.02,
        "max": 1.0,
        "step": 0.01,
        "decimals": 2,
        "live": True,
        "attr": "stick_smooth",
        "slider": True,
        "group": "feel",
    },
    "trigger_smooth": {
        "default": 0.55,
        "label_key": "cfg.trigger_smooth",
        "kind": "float",
        "min": 0.02,
        "max": 1.0,
        "step": 0.01,
        "decimals": 2,
        "live": True,
        "attr": "trig_smooth",
        "slider": True,
        "group": "feel",
    },
    "mouse_input": {
        "default": "cursor",
        "label_key": "cfg.mouse_input",
        "kind": "str",
        "choices": ("cursor", "raw"),
        "live": True,
        "experimental": True,
    },
    "mouse_mode": {
        "default": "position",
        "label_key": "cfg.mouse_mode",
        "kind": "str",
        "choices": ("position", "velocity"),
        "live": True,
        "experimental": True,
    },
    "mouse_tau_ms": {
        "default": 25,
        "label_key": "cfg.mouse_tau_ms",
        "unit": "ms",
        "kind": "int",
        "min": 1,
        "max": 200,
        "step": 1,
        "decimals": 0,
        "live": True,
        "attr": "tau_ms",
        "slider": True,
        "group": "exp",
        "experimental": True,
    },
    "mouse_full_speed": {
        "default": 2000,
        "label_key": "cfg.mouse_full_speed",
        "unit": "px/s",
        "kind": "int",
        "min": 100,
        "max": 20000,
        "step": 50,
        "decimals": 0,
        "live": True,
        "attr": "full_speed",
        "slider": True,
        "group": "exp",
        "experimental": True,
    },
    "anti_deadzone": {
        "default": 0.0,
        "label_key": "cfg.anti_deadzone",
        "kind": "float",
        "min": 0.0,
        "max": 0.9,
        "step": 0.01,
        "decimals": 2,
        "live": True,
        "attr": "anti_deadzone",
        "slider": True,
        "group": "exp",
        "experimental": True,
    },
    "invert_y": {
        "default": False,
        "label_key": "cfg.invert_y",
        "kind": "bool",
        "live": True,
        "experimental": True,
    },
    "mouse_dz": {
        "default": 0,
        "label_key": "cfg.mouse_dz",
        "unit": "px",
        "kind": "int",
        "min": 0,
        "max": 3,
        "step": 1,
        "decimals": 0,
        "live": True,
        "attr": "mouse_dz",
        "slider": True,
        "group": "exp",
        "experimental": True,
    },
    "hide_cursor": {
        "default": True,
        "label_key": "cfg.hide_cursor",
        "kind": "bool",
        "live": True,
    },
    "focus_processes": {
        "default": [],
        "label_key": "cfg.focus_processes",
        "kind": "list",
        "live": True,
    },
    "touchpad_key": {
        "default": "",
        "label_key": "cfg.touchpad_key",
        "kind": "key",
        "live": True,
        "experimental": True,
    },
    "r2_half_key": {
        "default": "",
        "label_key": "cfg.r2_half_key",
        "kind": "key",
        "live": True,
        "experimental": True,
    },
    "l2_half_key": {
        "default": "",
        "label_key": "cfg.l2_half_key",
        "kind": "key",
        "live": True,
        "experimental": True,
    },
    "bindings": {
        # 出厂键位：右手在鼠标上（左键 R2 / 右键 L2），左手管动作键
        "default": {
            "Q": "l1",
            "E": "r1",
            "Shift": "l3",
            "C": "r3",
            "P": "ps",
            "R": "square",
            "PrintScreen": "create",
            "Space": "cross",
            "1": "options",
            "F": "triangle",
            "Ctrl": "circle",
            "M": "touchpad",
        },
        "label_key": "cfg.bindings",
        "kind": "mapping",
        "live": True,
    },
    "sticks": {
        "default": {"left_up": "W", "left_left": "A", "left_down": "S", "left_right": "D"},
        "label_key": "cfg.sticks",
        "kind": "mapping",
        "live": True,
    },
    "dpad": {
        "default": {"up": "I", "left": "J", "down": "K", "right": "L"},
        "label_key": "cfg.dpad",
        "kind": "mapping",
        "live": True,
    },
    "triggers": {
        "default": {"r2": "MouseLeft", "l2": "MouseRight"},
        "label_key": "cfg.triggers",
        "kind": "mapping",
        "live": True,
    },
}

NUMERIC_KINDS = ("int", "float")
MAPPING_KINDS = ("mapping",)


def cfg_defaults():
    """{键: 默认值}，供 DEFAULT_CONFIG 生成（深拷贝，别让运行时改到表里的字典）。"""
    out = {}
    for key, e in SCHEMA.items():
        out[key] = _clone(e["default"])
    return out


def _clone(v):
    if isinstance(v, dict):
        return {k: _clone(x) for k, x in v.items()}
    if isinstance(v, list):
        return list(v)
    return v


def numeric_keys():
    """所有 kind=int/float 的键，按表内顺序。"""
    return [k for k, e in SCHEMA.items() if e.get("kind") in NUMERIC_KINDS]


def slider_specs(group=None):
    """设置页要出的滑杆行：(key, label_key, min, max, step, decimals)，顺序即界面顺序。

    label_key 是语义 key（`cfg.<键名>`），界面文字由 app/i18n.py 决定——schema 里不再写中文。
    group=None 表示不分组（全部）；"feel" 是原有手感项，"exp" 是实验性鼠标项。
    """
    out = []
    for k, e in SCHEMA.items():
        if not e.get("slider"):
            continue
        if group is not None and e.get("group") != group:
            continue
        out.append((k, e["label_key"], e["min"], e["max"], e["step"], e.get("decimals", 2)))
    return out


def slider_defaults(group=None):
    """设置页缺键时显示的值（= 运行时默认值）。"""
    return {k: e["default"] for k, e in SCHEMA.items()
            if e.get("slider") and (group is None or e.get("group") == group)}


def hot_reload_keys():
    return [k for k, e in SCHEMA.items() if e.get("live")]


def entry(key):
    return SCHEMA[key]
