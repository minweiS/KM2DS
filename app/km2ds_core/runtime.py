# -*- coding: utf-8 -*-
"""把 config.json 解析成运行时字段（支持边跑边改）。"""
import json

from .config import BUTTON_BITS, cfg_bool, cfg_int, cfg_num
from .capture import vk_of
from .schema import SCHEMA, numeric_keys


def _choice(cfg, key, warnings=None):
    """枚举型配置（mouse_input / mouse_mode）：大小写/空白容错，非法值回落默认。"""
    e = SCHEMA[key]
    raw = str(cfg.get(key, e["default"]) or e["default"]).strip().lower()
    if raw not in e["choices"]:
        if warnings is not None:
            warnings.append("%s 的值 %r 不认识，已用默认值 %r" % (key, cfg.get(key), e["default"]))
        return e["default"]
    return raw


class Runtime:
    """把 config.json 解析成运行时字段，支持边跑边改。"""

    def __init__(self, cfg):
        self.apply(cfg)

    def apply(self, cfg):
        self.cfg = cfg
        # 校验 + 摘要，避免"改了没反应又不知道为什么"（先建空表，解析过程中就能追加）
        self.warnings = []
        self.toggle_name = cfg.get("toggle_key", SCHEMA["toggle_key"]["default"])
        self.mute_name = cfg.get("mute_key", SCHEMA["mute_key"]["default"])
        # 数值键的默认值/范围全部来自 schema：写成字符串也不会把主循环带崩
        for key in numeric_keys():
            e = SCHEMA[key]
            if key == "send_hz":
                continue          # period 是 1/hz，单独算
            if e["kind"] == "int":
                v = float(cfg_int(cfg, key, e["default"], e["min"], e["max"]))
            else:
                v = cfg_num(cfg, key, e["default"], e["min"], e["max"])
            setattr(self, e["attr"], v)
        self.mouse_input = _choice(cfg, "mouse_input", self.warnings)
        self.mouse_mode = _choice(cfg, "mouse_mode", self.warnings)
        self.invert_y = cfg_bool(cfg.get("invert_y"), SCHEMA["invert_y"]["default"])
        self.hide_cursor = cfg_bool(cfg.get("hide_cursor"), SCHEMA["hide_cursor"]["default"])
        # 旧"独占真实手柄"方案：默认关闭，Pause 现在是真切换（下线/上线虚拟与物理手柄）
        self.exclusive_hold = cfg_bool(cfg.get("exclusive_hold"),
                                       SCHEMA["exclusive_hold"]["default"])
        self.focus_list = [str(x).lower() for x in (cfg.get("focus_processes") or [])]
        hz = SCHEMA["send_hz"]
        self.period = 1.0 / cfg_int(cfg, "send_hz", hz["default"], hz["min"], hz["max"])

        self.bind = [(vk_of(k), BUTTON_BITS.get(v, 0)) for k, v in cfg.get("bindings", {}).items()]
        self.bind = [(v, b) for v, b in self.bind if v and b]
        self.lstick = {k: vk_of(v) for k, v in cfg.get("sticks", {}).items()}
        dpad_map = {"up": 0x01, "down": 0x02, "left": 0x04, "right": 0x08}
        self.dpad_keys = [(vk_of(v), dpad_map.get(k, 0)) for k, v in cfg.get("dpad", {}).items()]
        self.dpad_keys = [(v, b) for v, b in self.dpad_keys if v and b]
        self.trig_r2 = vk_of(cfg.get("triggers", {}).get("r2"))
        self.trig_l2 = vk_of(cfg.get("triggers", {}).get("l2"))
        # 第 4 步：默认空字符串 = 关闭，行为与旧版本一致
        self.touchpad_vk = vk_of(cfg.get("touchpad_key"))
        self.r2_half_vk = vk_of(cfg.get("r2_half_key"))
        self.l2_half_vk = vk_of(cfg.get("l2_half_key"))
        for _key, _vk in (("touchpad_key", self.touchpad_vk),
                          ("r2_half_key", self.r2_half_vk),
                          ("l2_half_key", self.l2_half_vk)):
            _raw = (cfg.get(_key) or "").strip()
            if _raw and _vk is None:
                self.warnings.append("%s 的键名 %r 不认识（该项未生效）" % (_key, _raw))

        # 校验 + 摘要，避免"改了没反应又不知道为什么"
        for _k in numeric_keys():
            _dflt = SCHEMA[_k]["default"]
            _v = cfg.get(_k)
            if _v is None:
                continue
            # "125"/"5.0" 这种字符串数字是可以用的，只有真的转不了才报
            try:
                if isinstance(_v, bool):
                    raise ValueError
                float(_v)
            except (TypeError, ValueError):
                self.warnings.append("%s 的值 %r 不是数字，已沿用默认值 %s" % (_k, _v, _dflt))
        for name, btn in cfg.get("bindings", {}).items():
            if vk_of(name) is None:
                self.warnings.append("bindings 里的键名 %r 不认识" % name)
            elif btn not in BUTTON_BITS:
                self.warnings.append("%r 映射到未知按钮 %r" % (name, btn))
        for label, group in (("triggers", cfg.get("triggers", {})),
                             ("sticks", cfg.get("sticks", {})),
                             ("dpad", cfg.get("dpad", {}))):
            for slot, name in group.items():
                if vk_of(name) is None:
                    self.warnings.append("%s.%s 的键名 %r 不认识" % (label, slot, name))
        self.bind_summary = "  ".join("%s→%s" % (k, v) for k, v in cfg.get("bindings", {}).items())

    def report(self):
        st = self.cfg.get("sticks", {})
        dp = self.cfg.get("dpad", {})
        tg = self.cfg.get("triggers", {})
        print("[i] 当前映射(%d 个)：%s" % (len(self.bind), self.bind_summary or "（空）"))
        print("[i] 摇杆 上%s 下%s 左%s 右%s ｜ 十字键 上%s 下%s 左%s 右%s ｜ 扳机 R2=%s L2=%s"
              % (st.get("left_up"), st.get("left_down"), st.get("left_left"), st.get("left_right"),
                 dp.get("up"), dp.get("down"), dp.get("left"), dp.get("right"),
                 tg.get("r2"), tg.get("l2")))
        for w in self.warnings:
            print("[!] " + w)

    def signature(self):
        return json.dumps(self.cfg, sort_keys=True, ensure_ascii=False)
