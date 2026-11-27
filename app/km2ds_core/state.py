# -*- coding: utf-8 -*-
"""InputState 打包、提示音、给 overlay 的状态文件。"""
import json
import os
import struct
import threading
import time

from .config import STATE_PATH

# ============================ 报文 ============================

TOUCH_MAX_X = 1920           # DualSense 触摸板坐标范围
TOUCH_MAX_Y = 1080


def build_state(lx, ly, rx, ry, buttons, dpad, l2, r2, touch1=None, touch2=None):
    """DualSense InputState = 35 字节，字段顺序取自 VIIPER device/dualsense/state.go。

    touch1/touch2 = (x, y, active, tracking)：x/y 是触摸板坐标（0..1920 / 0..1080），
    active=True 表示触点按下，tracking 每次移动自增。默认 None = 不带触摸（12 字节全 0）。
    """
    b = bytearray(35)
    b[0] = lx & 0xFF
    b[1] = ly & 0xFF
    b[2] = rx & 0xFF
    b[3] = ry & 0xFF
    struct.pack_into("<I", b, 4, buttons)
    b[8] = dpad
    b[9] = l2
    b[10] = r2
    for base, t in ((11, touch1), (17, touch2)):
        if not t:
            continue
        x, y, active, tracking = t
        struct.pack_into("<HH", b, base, int(x) & 0xFFFF, int(y) & 0xFFFF)
        b[base + 4] = 1 if active else 0
        b[base + 5] = int(tracking) & 0xFF
    struct.pack_into("<h", b, 29, 0)       # AccelX
    struct.pack_into("<h", b, 31, 0)       # AccelY
    struct.pack_into("<h", b, 33, -8192)   # AccelZ：平放 1g
    return bytes(b)


def clamp_i8(v):
    return -128 if v < -128 else (127 if v > 127 else int(round(v)))


def trigger_target(full_pressed, half_pressed):
    """扳机目标值：全按 = 1.0；半按键按住 = 至少 0.5（全按优先级更高）。

    半按只给模拟量、不给数字位（run() 里 buttons 的 L2/R2 位仍然只在 >0.5 时置位）。
    """
    v = 1.0 if full_pressed else 0.0
    if half_pressed:
        v = max(v, 0.5)
    return v

# ============================ 提示音 ============================

def _tone(on):
    """手柄模式：上行双音 880->1320；键鼠模式：下行双音 1320->880。"""
    import winsound
    tones = ((880, 70), (1320, 90)) if on else ((1320, 70), (880, 90))
    try:
        for f, d in tones:
            winsound.Beep(f, d)
    except Exception:
        try:
            winsound.MessageBeep(-1)
        except Exception:
            pass


def cue(on):
    threading.Thread(target=_tone, args=(on,), daemon=True).start()


def announce(on):
    cue(on)
    print("[切换] 虚拟手柄：" + ("手柄模式（键鼠被接管）" if on else "键鼠模式（键鼠放行）"))


def on_ds(use_ds):
    print("[切换] " + ("已切到真实 DS 手柄（虚拟手柄暂停）" if use_ds else "切回虚拟手柄"))


def write_state(mode):
    """给 overlay / GUI 用的轻量状态文件。

    必须原子写：overlay 每 0.7 秒读一次，读到半截 JSON 会闪一下"km2ds 未运行"。
    mode: "ds"（真实手柄）/ "gamepad"（虚拟手柄·手柄态）/ "keyboard"（虚拟手柄·键鼠态）；
    另带一个 `ds` 布尔，方便外部只看"现在是不是真实手柄"。默认双分支时都没有这个字段。
    """
    tmp = STATE_PATH + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"mode": mode, "ds": mode == "ds", "ts": time.time(),
                       "pid": os.getpid()}, f)
        os.replace(tmp, STATE_PATH)
    except Exception:
        try:
            os.remove(tmp)
        except Exception:
            pass


def clear_state():
    try:
        if os.path.exists(STATE_PATH):
            os.remove(STATE_PATH)
    except Exception:
        pass
