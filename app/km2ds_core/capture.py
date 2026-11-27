# -*- coding: utf-8 -*-
"""键鼠采集：VK 表 + 低级钩子。"""
import ctypes
import threading
import time
from ctypes import wintypes

from .config import cfg_bool
from .win32 import (user32, kernel32, HOOKPROC, KBDLLHOOKSTRUCT, MSLLHOOKSTRUCT,
                     WH_KEYBOARD_LL, WH_MOUSE_LL,
                     WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP,
                     WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONDOWN, WM_RBUTTONUP,
                     WM_MBUTTONDOWN, WM_MBUTTONUP, WM_XBUTTONDOWN, WM_XBUTTONUP,
                     WM_QUIT)

VK = {
    "Backspace": 0x08, "Tab": 0x09, "Enter": 0x0D, "Shift": 0x10, "Ctrl": 0x11, "Alt": 0x12,
    "CapsLock": 0x14, "Esc": 0x1B, "Space": 0x20, "PageUp": 0x21, "PageDown": 0x22,
    "End": 0x23, "Home": 0x24, "Left": 0x25, "Up": 0x26, "Right": 0x27, "Down": 0x28,
    "Insert": 0x2D, "Delete": 0x2E, "ScrollLock": 0x91, "Pause": 0x13,
    "MouseLeft": 0x01, "MouseRight": 0x02, "MouseMiddle": 0x04, "Mouse4": 0x05, "Mouse5": 0x06,
    ",": 0xBC, ".": 0xBE, "/": 0xBF, ";": 0xBA, "'": 0xDE,
    "[": 0xDB, "]": 0xDD, "\\": 0xDC, "-": 0xBD, "=": 0xBB, "`": 0xC0,
    "Num0": 0x60, "Num1": 0x61, "Num2": 0x62, "Num3": 0x63, "Num4": 0x64,
    "Num5": 0x65, "Num6": 0x66, "Num7": 0x67, "Num8": 0x68, "Num9": 0x69,
    "NumMul": 0x6A, "NumAdd": 0x6B, "NumSub": 0x6D, "NumDot": 0x6E, "NumDiv": 0x6F,
    "PrintScreen": 0x2C, "Win": 0x5B, "Apps": 0x5D,
    "MediaNext": 0xB0, "MediaPrev": 0xB1, "MediaStop": 0xB2, "MediaPlay": 0xB3,
    "VolumeMute": 0xAD, "VolumeDown": 0xAE, "VolumeUp": 0xAF,
}
for _i in range(1, 13):
    VK["F%d" % _i] = 0x6F + _i

# 低级键盘钩子给的是左右分明的修饰键码（LShift=0xA0、RShift=0xA1…），
# GetAsyncKeyState(0x10) 却能合并，两者必须归一化，否则 Ctrl/Shift/Alt 永远匹配不上。
NORMALIZE_VK = {0xA0: 0x10, 0xA1: 0x10, 0xA2: 0x11, 0xA3: 0x11, 0xA4: 0x12, 0xA5: 0x12,
                0x5C: 0x5B}


def vk_of(name):
    if not name:
        return None
    if name in VK:
        return VK[name]
    if len(name) == 1 and name.isalnum():
        return ord(name.upper())
    return None

# ============================ 键鼠采集 ============================

class InputCapture:
    """键鼠按键走低级钩子（可吞，不泄漏给游戏）；鼠标移动走光标差分。

    两条硬规矩：
    - 钩子回调里只改内存状态，绝不打印/写文件 —— 回调超时会被 Windows 静默摘钩子；
    - 按键用「计数」而不是集合，左右 Shift 同时按不会被互相顶掉。
    """

    def __init__(self, cfg):
        self.lock = threading.RLock()
        self._raw = set()        # 原始 vkCode，用来识别 auto-repeat
        self._counts = {}        # 归一化 vk → 按下计数
        self.events = []         # 钩子线程投递，主循环消费
        self.toggle_vk = vk_of(cfg.get("toggle_key", "ScrollLock")) or 0x91
        self.mute_vk = vk_of(cfg.get("mute_key", "Pause")) or 0x13   # Pause：切真实手柄
        self.grab = cfg_bool(cfg.get("start_active", True), True)    # 手柄态 / 键鼠态
        self.use_ds = False                                          # True=用真实 DS 手柄
        self.focus_ok = True                                         # 前台白名单是否放行
        self.running = True
        self.cfg = cfg
        self.swallow_vks = set()
        self._kb_hook = None
        self._ms_hook = None
        self._thread = None
        self._tid = 0
        self._last_toggle = 0.0
        self._last_ds = 0.0
        self._kb_cb = HOOKPROC(self._kb_proc)
        self._ms_cb = HOOKPROC(self._ms_proc)
        self._center = (user32.GetSystemMetrics(0) // 2, user32.GetSystemMetrics(1) // 2)
        self.div = 60.0          # 60 虚拟像素 = 摇杆满舵，随屏幕 DPI 缩放
        self._skip_delta = False

    # ---------- 状态 ----------
    @property
    def active(self):
        # 只有「虚拟手柄·手柄态」才抓键鼠并输出：grab 开、前台命中、且没在用真实手柄
        return self.grab and self.focus_ok and not self.use_ds

    @property
    def pressed(self):
        """当前按下的键（调试用）。"""
        with self.lock:
            return set(vk for vk, n in self._counts.items() if n > 0)

    def _key_event(self, key_id, vk, down):
        """登记一次按下/松开；返回 True 表示这是「首个」按下（auto-repeat 返回 False）。"""
        with self.lock:
            if down:
                if key_id in self._raw:
                    return False
                self._raw.add(key_id)
                self._counts[vk] = self._counts.get(vk, 0) + 1
                return True
            self._raw.discard(key_id)
            n = self._counts.get(vk, 0)
            if n > 0:
                self._counts[vk] = n - 1
            return False

    # ---------- 钩子 ----------
    def _kb_proc(self, nCode, wParam, lParam):
        if nCode == 0:
            kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            vk = NORMALIZE_VK.get(kb.vkCode, kb.vkCode)
            down = wParam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            first = self._key_event(kb.vkCode, vk, down)
            # 模式键永远吞掉，且只认「首个按下」—— 按住不放不会来回翻
            if vk == self.toggle_vk:
                if down and first and time.monotonic() - self._last_toggle > 0.4:
                    self._last_toggle = time.monotonic()
                    with self.lock:
                        self.grab = not self.grab
                        self.events.append(("toggle", self.grab))
                return 1
            if vk == self.mute_vk:
                if down and first and time.monotonic() - self._last_ds > 0.4:
                    self._last_ds = time.monotonic()
                    # 只投递"请求切换"，真正的状态由主循环里的切换器改：
                    # 切回键鼠要重建+轮询+禁用设备，可能失败，钩子线程里改 use_ds 会留下假状态
                    self.events.append(("ds", None))
                return 1
            if self.active and vk in self.swallow_vks:
                return 1
        return user32.CallNextHookEx(None, nCode, wParam, lParam)

    _MS_BTN = {WM_LBUTTONDOWN: (0x01, True), WM_LBUTTONUP: (0x01, False),
               WM_RBUTTONDOWN: (0x02, True), WM_RBUTTONUP: (0x02, False),
               WM_MBUTTONDOWN: (0x04, True), WM_MBUTTONUP: (0x04, False)}

    def _ms_proc(self, nCode, wParam, lParam):
        if nCode == 0:
            hit = self._MS_BTN.get(wParam)
            if hit:
                vk, down = hit
                self._key_event(vk, vk, down)
                if self.active and vk in self.swallow_vks:
                    return 1
            elif wParam in (WM_XBUTTONDOWN, WM_XBUTTONUP):
                ms = ctypes.cast(lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                vk = 0x05 if (ms.mouseData >> 16) == 1 else 0x06   # Mouse4 / Mouse5
                self._key_event(vk, vk, wParam == WM_XBUTTONDOWN)
                if self.active and vk in self.swallow_vks:
                    return 1
        return user32.CallNextHookEx(None, nCode, wParam, lParam)

    def drain_events(self):
        """主循环取走钩子线程投递的事件（打印/写文件都在主循环做）。"""
        with self.lock:
            ev, self.events = self.events, []
        return ev

    def start(self):
        self.swallow_vks = _swallow_set(self.cfg)
        self._thread = threading.Thread(target=self._run, daemon=True, name="hooks")
        self._thread.start()
        time.sleep(0.25)
        return self._kb_hook is not None

    def reload(self, cfg):
        """热重载：切换键和要吞掉的键都跟着配置更新。"""
        with self.lock:
            self.cfg = cfg
            self.toggle_vk = vk_of(cfg.get("toggle_key", "ScrollLock")) or 0x91
            self.mute_vk = vk_of(cfg.get("mute_key", "Pause")) or 0x13
        self.swallow_vks = _swallow_set(cfg)

    def _run(self):
        self._tid = kernel32.GetCurrentThreadId()
        hmod = kernel32.GetModuleHandleW(None)
        self._kb_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_cb, hmod, 0)
        self._ms_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._ms_cb, hmod, 0)
        if not self._kb_hook:
            print("[!] 键盘钩子安装失败(错误 %d)，退回轮询模式（按键会同时传给系统）"
                  % ctypes.get_last_error())
        msg = wintypes.MSG()
        while self.running and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def stop(self):
        self.running = False
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        for h in (self._kb_hook, self._ms_hook):
            if h:
                user32.UnhookWindowsHookEx(h)
        self._kb_hook = self._ms_hook = None

    def down(self, vk):
        if not vk:
            return False
        with self.lock:
            # 鼠标键(0x01~0x06)只有鼠标钩子装上了才走计数，否则落到 GetAsyncKeyState
            if self._kb_hook and (vk > 0x06 or self._ms_hook):
                return self._counts.get(vk, 0) > 0
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)

    def reconcile(self):
        """自愈：钩子漏掉 KEYUP 时，按键会一直"按下"。定期用物理状态核对并清掉卡住的键。

        注意：被钩子吞掉的键不进系统按键状态表（GetAsyncKeyState 恒为 0），
        拿它去核对会把"正常按住"误判成"卡住"——按住 W 走路一秒就停就是这么来的。
        所以只核对**当前没有在被吞**的键；被吞的键只信钩子自己的计数。
        """
        stuck = []
        with self.lock:
            swallowing = self.active
            mode_vks = self._mode_vks()
            for vk, n in list(self._counts.items()):
                if n <= 0:
                    continue
                if vk in mode_vks:
                    continue            # 切换键（ScrLk/Pause）永远被吞，系统表里查不到，别误报
                if swallowing and vk in self.swallow_vks:
                    continue            # 被吞 → 系统状态表里查不到，跳过
                if not (user32.GetAsyncKeyState(int(vk)) & 0x8000):
                    stuck.append(vk)
            for vk in stuck:
                self._counts[vk] = 0
            for raw in list(self._raw):
                if NORMALIZE_VK.get(raw, raw) in stuck:
                    self._raw.discard(raw)
        if stuck:
            print("[!] 清理卡住的按键：%s" % ", ".join("0x%02X" % v for v in stuck))

    def _mode_vks(self):
        """切换键与静音键：钩子无条件吞掉，系统按键状态表里查不到，核对时排除。"""
        return {self.toggle_vk, self.mute_vk}

    def clear_held(self):
        """清空所有按下计数（离开手柄态时用：这时不再吞键，计数以系统状态为准）。"""
        with self.lock:
            n = sum(self._counts.values())
            self._counts.clear()
            self._raw.clear()
        return n

    # ---------- 鼠标位移 ----------
    def set_center(self, cx, cy, dpi=96):
        """把旋转中心切到目标屏幕中心；改变时挪一次光标并丢掉这一帧的位移。"""
        div = max(30.0, 60.0 * (float(dpi or 96) / 96.0))
        with self.lock:
            changed = self._center != (cx, cy) or abs(self.div - div) > 0.5
            self._center = (cx, cy)
            self.div = div
        if changed:
            user32.SetCursorPos(int(cx), int(cy))
            self._skip_delta = True
        return changed

    def recenter(self):
        """把光标摆回中心并丢掉这一帧位移（进入手柄态的第一帧不能拿旧位置算差分）。"""
        with self.lock:
            self._skip_delta = True
            cx, cy = self._center
        user32.SetCursorPos(int(cx), int(cy))

    def mouse_delta(self):
        pt = wintypes.POINT()
        if not user32.GetCursorPos(ctypes.byref(pt)):
            return 0, 0
        cx, cy = self._center
        if self._skip_delta:            # 刚换屏：这一帧差值不可信，归零
            self._skip_delta = False
            user32.SetCursorPos(int(cx), int(cy))
            return 0, 0
        dx, dy = pt.x - cx, pt.y - cy
        if dx or dy:
            user32.SetCursorPos(int(cx), int(cy))
        return dx, dy

    def cursor_pos(self):
        """真实光标位置（触摸板模式用；不动光标、不归中）。"""
        pt = wintypes.POINT()
        if not user32.GetCursorPos(ctypes.byref(pt)):
            return None
        return pt.x, pt.y

def _swallow_set(cfg):
    """要被钩子吞掉、不传给系统的物理键。"""
    s = set()
    for name in cfg.get("bindings", {}):
        v = vk_of(name)
        if v:
            s.add(v)
    for group in (cfg.get("triggers", {}), cfg.get("sticks", {}), cfg.get("dpad", {})):
        for name in group.values():
            v = vk_of(name)
            if v:
                s.add(v)
    # 触摸板 / 半按这类"模式键"也要吞：否则按住时还会往游戏里打字
    for name in (cfg.get("touchpad_key"), cfg.get("r2_half_key"), cfg.get("l2_half_key")):
        v = vk_of(name)
        if v:
            s.add(v)
    return s
